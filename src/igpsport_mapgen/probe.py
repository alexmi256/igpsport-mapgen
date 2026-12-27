"""Synthetic placement probes for the iGPSPORT firmware.

The device is the only oracle for absolute placement, so a probe has to be
small enough that one screenshot can be compared against known coordinates:
one z14 tile, one straight way, vertices every 50 m and POIs every 100 m.

Nothing here builds a map. `tools/make_probe.py` writes the OSM source and the
README with the coordinate table; the build itself is the normal osmium /
osmosis / mapsforge path documented in the generated README.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from xml.sax.saxutils import escape

from .geocode import BBox, encode_geocode, map_filename, tile_bounds, tile_x, tile_y

#: Mean Earth radius used by the great-circle helpers below.
EARTH_RADIUS_M = 6_371_008.8

#: Byte offset of the mapsforge file-version int: 20-byte magic + header size.
VERSION_OFFSET = 24

#: The version the stock reader accepts, and the vendor's high-bit variant.
STOCK_VERSION = b'\x00\x00\x00\x03'
VENDOR_VERSION = b'\x80\x00\x00\x03'


def destination(lat: float, lon: float, bearing_deg: float, distance_m: float) -> tuple[float, float]:
    """Point reached from ``lat, lon`` along ``bearing_deg`` (clockwise from north)."""
    angular = distance_m / EARTH_RADIUS_M
    phi = math.radians(lat)
    theta = math.radians(bearing_deg)
    sin_phi2 = math.sin(phi) * math.cos(angular) + math.cos(phi) * math.sin(angular) * math.cos(theta)
    phi2 = math.asin(min(1.0, max(-1.0, sin_phi2)))
    delta_lon = math.atan2(
        math.sin(theta) * math.sin(angular) * math.cos(phi),
        math.cos(angular) - math.sin(phi) * sin_phi2,
    )
    lon2 = (math.radians(lon) + delta_lon + math.pi) % (2.0 * math.pi) - math.pi
    return math.degrees(phi2), math.degrees(lon2)


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial great-circle bearing from point 1 to point 2, clockwise from north."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)
    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


@dataclass(frozen=True)
class TileRef:
    """A slippy-map tile index, with its exact WGS84 bounds."""

    zoom: int
    x: int
    y: int

    @property
    def bbox(self) -> BBox:
        return tile_bounds(self.x, self.y, self.zoom)

    def contains(self, lat: float, lon: float) -> bool:
        box = self.bbox
        return box.min_lat <= lat <= box.max_lat and box.min_lon <= lon <= box.max_lon


def tile_for(lat: float, lon: float, zoom: int = 14) -> TileRef:
    return TileRef(zoom=zoom, x=tile_x(lon, zoom), y=tile_y(lat, zoom))


@dataclass(frozen=True)
class ProbePoint:
    """A point in the ruler, labelled with its true distance from the origin."""

    distance_m: float
    lat: float
    lon: float

    @property
    def label(self) -> str:
        return f'{self.distance_m:.0f} m'


@dataclass(frozen=True)
class RulerProbe:
    """One straight way and named POIs inside a single map tile."""

    tile: TileRef
    bearing_deg: float
    length_m: float
    origin: ProbePoint
    vertices: tuple[ProbePoint, ...]
    pois: tuple[ProbePoint, ...]

    @property
    def bbox(self) -> BBox:
        return self.tile.bbox

    @property
    def build_bbox(self) -> BBox:
        """The bbox to hand the writer: the probe tile plus one row north and one column west.

        The stock writer does not place tiles where you expect when the bbox is
        not the full data extent, and the rule is **not stable across tiles** -
        this is measured, not inferred. Same probe, same writer, two tiles:

        ==========================  ======================  ======================
        bbox                        tile (4843,5859)        tile (4843,5861)
        ==========================  ======================  ======================
        exactly the probe tile      (4844,5860)  +1/+1       unreadable
        south + west extension      (4843,5860)  +0/+1       (4843,5861)  correct
        north + west extension      (4843,5859)  correct     (4843,5862)  +0/+1
        south + east extension      (4844,5860)  +1/+1       -
        all four sides              (4842,5859)  -1/+0       -
        ==========================  ======================  ======================

        So there is no box shape that is right for every tile, and a single-tile
        box can produce a file the reader cannot address at all. Treat the box as
        a guess and **verify it**: decode the built map (``probe_check``) and
        confirm the ruler is in ``self.tile``; if it is not, shift the box and
        rebuild. North + west is the shape that worked for the tile this doc
        documents.
        """
        box = self.tile.bbox
        north = tile_bounds(self.tile.x, self.tile.y - 1, self.tile.zoom)
        west = tile_bounds(self.tile.x - 1, self.tile.y, self.tile.zoom)
        return BBox(box.min_lat, west.min_lon, north.max_lat, box.max_lon)


def build_street(
    points: list[tuple[float, float]],
    *,
    tile: TileRef,
    vertex_step_m: float = 50.0,
    poi_step_m: float = 100.0,
) -> RulerProbe:
    """Lay the ruler along a real street centreline instead of on a bearing.

    ``points`` are the street's (lat, lon) polyline in order, all inside ``tile``.
    Vertices are placed every ``vertex_step_m`` along the path and POIs every
    ``poi_step_m``; their labels carry the distance walked from the first point,
    so the device measurements still compare against a known value.

    A street is used rather than an arbitrary bearing because the rider has to
    stand on the waypoints, and because the ruler then lies on top of a street
    the map already draws: displacement shows up as the line leaving the road.
    """
    if len(points) < 2:
        msg = 'a street needs at least two points'
        raise ValueError(msg)
    if not all(tile.contains(lat, lon) for lat, lon in points):
        msg = 'street points must all lie inside the probe tile'
        raise ValueError(msg)

    cumulative = [0.0]
    for (lat1, lon1), (lat2, lon2) in itertools.pairwise(points):
        cumulative.append(cumulative[-1] + distance_m(lat1, lon1, lat2, lon2))
    total = cumulative[-1]

    def at(distance: float) -> ProbePoint:
        for index in range(1, len(cumulative)):
            if cumulative[index] >= distance or index == len(cumulative) - 1:
                span = cumulative[index] - cumulative[index - 1]
                ratio = 0.0 if span == 0 else (distance - cumulative[index - 1]) / span
                lat = points[index - 1][0] + (points[index][0] - points[index - 1][0]) * ratio
                lon = points[index - 1][1] + (points[index][1] - points[index - 1][1]) * ratio
                return ProbePoint(distance_m=distance, lat=lat, lon=lon)
        return ProbePoint(distance_m=distance, lat=points[-1][0], lon=points[-1][1])

    vertices = [at(step) for step in _steps(0.0, total, vertex_step_m)]
    if vertices[-1].distance_m < total - 1e-6:
        vertices.append(ProbePoint(distance_m=total, lat=points[-1][0], lon=points[-1][1]))
    pois = [at(step) for step in _steps(0.0, total, poi_step_m)]

    first, last = points[0], points[-1]
    return RulerProbe(
        tile=tile,
        bearing_deg=bearing_deg(first[0], first[1], last[0], last[1]),
        length_m=total,
        origin=ProbePoint(distance_m=0.0, lat=first[0], lon=first[1]),
        vertices=tuple(vertices),
        pois=tuple(pois),
    )


def _steps(start: float, end: float, step: float) -> list[float]:
    """Distances from ``start`` to ``end`` in ``step`` increments, end excluded."""
    if step <= 0:
        msg = 'step must be positive'
        raise ValueError(msg)
    values: list[float] = []
    distance = start
    while distance < end - 1e-6:
        values.append(distance)
        distance += step
    return values


def build_ruler(
    tile: TileRef,
    *,
    bearing: float = 45.0,
    length_m: float = 1_200.0,
    inset_m: float = 300.0,
    vertex_step_m: float = 50.0,
    poi_step_m: float = 100.0,
) -> RulerProbe:
    """Lay a ruler diagonally across ``tile`` from a point inset from its SW corner.

    The line has to stay wholly inside one tile: a way crossing an edge is
    duplicated into the neighbouring tile, which would make the probe ambiguous.
    """
    if length_m <= 0 or vertex_step_m <= 0 or poi_step_m <= 0:
        msg = 'probe length and spacing must be positive'
        raise ValueError(msg)
    if length_m % vertex_step_m or length_m % poi_step_m:
        msg = 'length must be a whole number of vertex and POI steps'
        raise ValueError(msg)

    box = tile.bbox
    start_lat, start_lon = destination(box.min_lat, box.min_lon, bearing, inset_m)
    end_lat, end_lon = destination(start_lat, start_lon, bearing, length_m)
    if not (tile.contains(start_lat, start_lon) and tile.contains(end_lat, end_lon)):
        msg = 'ruler does not fit inside one tile; lower inset/length'
        raise ValueError(msg)

    def point(distance: float) -> ProbePoint:
        lat, lon = destination(start_lat, start_lon, bearing, distance)
        return ProbePoint(distance_m=distance, lat=lat, lon=lon)

    vertices = tuple(point(float(offset)) for offset in range(0, int(length_m) + 1, int(vertex_step_m)))
    pois = tuple(point(float(offset)) for offset in range(0, int(length_m) + 1, int(poi_step_m)))
    return RulerProbe(
        tile=tile,
        bearing_deg=bearing,
        length_m=length_m,
        origin=ProbePoint(distance_m=0.0, lat=start_lat, lon=start_lon),
        vertices=vertices,
        pois=pois,
    )


def probe_filename(date: str, probe: RulerProbe) -> str:
    """The iGPSPORT name for the probe's single-tile geocode."""
    return map_filename('CA', date, encode_geocode(probe.bbox, probe.tile.zoom))


def osm_xml(probe: RulerProbe, *, origin_osm_id: int = 1, way_osm_id: int = 1000) -> str:
    """Serialise the probe as OSM XML, the input the normal toolchain accepts."""
    box = probe.bbox
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<osm version="0.6" generator="igpsport-mapgen probe">',
        f'  <bounds minlat="{box.min_lat:.7f}" minlon="{box.min_lon:.7f}" '
        f'maxlat="{box.max_lat:.7f}" maxlon="{box.max_lon:.7f}"/>',
    ]
    for index, vertex in enumerate(probe.vertices):
        lines.append(f'  <node id="{origin_osm_id + index}" lat="{vertex.lat:.7f}" lon="{vertex.lon:.7f}"/>')
    poi_base = origin_osm_id + len(probe.vertices) + 500
    for index, poi in enumerate(probe.pois):
        lines.append(f'  <node id="{poi_base + index}" lat="{poi.lat:.7f}" lon="{poi.lon:.7f}">')
        lines.append('    <tag k="tourism" v="attraction"/>')
        lines.append(f'    <tag k="name" v="{escape(poi.label)}"/>')
        lines.append('  </node>')
    lines.append(f'  <way id="{way_osm_id}">')
    for index in range(len(probe.vertices)):
        lines.append(f'    <nd ref="{origin_osm_id + index}"/>')
    lines.append('    <tag k="highway" v="primary"/>')
    lines.append(f'    <tag k="name" v="RULER {probe.bearing_deg:03.0f}"/>')
    lines.append('  </way>')
    lines.append('</osm>')
    return '\n'.join(lines) + '\n'


def header_version(data: bytes) -> int:
    """The signed big-endian version int at the mapsforge header offset."""
    if len(data) < VERSION_OFFSET + 4:
        msg = 'file is too short to be a mapsforge map'
        raise ValueError(msg)
    return int.from_bytes(data[VERSION_OFFSET : VERSION_OFFSET + 4], 'big', signed=False)


def patch_version(data: bytes, version: bytes = VENDOR_VERSION) -> bytes:
    """Return a copy whose header version is ``version`` and nothing else changes.

    Used for the H1 variant: the vendor's maps carry ``0x80000003``. Patching
    only these four bytes proves that any on-device difference comes from the
    firmware reading the flag, not from different coordinates.
    """
    if len(version) != 4:
        msg = 'version must be four bytes'
        raise ValueError(msg)
    if data[VERSION_OFFSET : VERSION_OFFSET + 4] != STOCK_VERSION:
        msg = 'input does not carry the stock version 0x00000003 at offset 0x18'
        raise ValueError(msg)
    return data[:VERSION_OFFSET] + version + data[VERSION_OFFSET + 4 :]


def readme(probe: RulerProbe, date: str) -> str:
    """The installation and observation sheet shipped next to the probe maps."""
    filename = probe_filename(date, probe)
    rows = '\n'.join(
        f'| {index} | {point.distance_m:.0f} | {point.lat:.7f} | {point.lon:.7f} |'
        for index, point in enumerate(probe.pois)
    )
    vertex_rows = '\n'.join(
        f'| {index} | {point.distance_m:.0f} | {point.lat:.7f} | {point.lon:.7f} |'
        for index, point in enumerate(probe.vertices)
    )
    return f"""# Placement probe — one z14 tile, one ruler

Generated by `tools/make_probe.py`; do not edit by hand.

The device is the only oracle for absolute placement. This probe puts a single
straight way and named POIs at known distances inside one tile, so a screenshot
can be compared against the table below without trusting a renderer.

## Area

| field | value |
|---|---|
| tile | z{probe.tile.zoom} x={probe.tile.x} y={probe.tile.y} |
| bounds | {probe.bbox.min_lat:.7f}, {probe.bbox.min_lon:.7f} → {probe.bbox.max_lat:.7f}, {probe.bbox.max_lon:.7f} |
| origin (distance 0) | {probe.origin.lat:.7f}, {probe.origin.lon:.7f} |
| bearing | {probe.bearing_deg:.0f}° true (clockwise from north; not magnetic) |
| length | {probe.length_m:.0f} m |
| filename | `{filename}` |

All coordinates are WGS84. Distances are great-circle metres from the origin.
The way is `highway=primary`, so it is in both the z13 and z14 subfiles; the
POIs are `tourism=attraction`.

## Vertices (every 50 m)

| # | distance (m) | latitude | longitude |
|---|---|---|---|
{vertex_rows}

## POIs (every 100 m)

Each POI is named with its true distance from the origin. The firmware does not
display POI names (see `docs/device-limits.md`), so use the icon positions, not
labels on the screen.

| # | distance (m) | latitude | longitude |
|---|---|---|---|
{rows}

## Files to install, one at a time

Build all three from `probe.osm` (see the commands below). Put the result in
`Maps/`, removing the previous probe first.

| variant | directory | what it tests |
|---|---|---|
| plain v3 | `plain/` | baseline; stock version `0x00000003` |
| vendor flag | `vendorflag/` | H1: same bytes except version `0x80000003` |
| z14 only | `z14only/` | H3: one subfile, no z13 |

The `vendorflag` copy is byte-identical to `plain` except offsets `0x18..0x1C`.
The `z14only` map is built with `zoom-interval-conf=14,14,14`; it contains no
z13 subfile.

## Ride and observe

1. Install `plain`. Stand at the origin coordinate and record the position. Ride
   or walk along the line to 500 m and 1 200 m, taking a screenshot at each.
2. Note whether the line points 45° east of north and whether the 1 200 m POI
   sits at 1 200 m from the origin as measured by GPS.
3. Repeat the same three screenshots at 200 m, 500 m and 1 km zoom.
4. Repeat all of the above with `vendorflag`, then with `z14only`.
5. Report the expected-vs-observed offset per distance and zoom in
   `docs/placement.md` (or an issue comment); do not report a renderer preview.

## Build recipe

The bbox below is deliberately one tile larger than the probe tile in each direction: a map whose
bbox covers exactly one tile comes out of the writer with invalid block pointers and the reader then
finds nothing in it. Keep the wider bbox even though the probe itself stays inside one tile.

```bash
osmium cat probe.osm -o probe.pbf --overwrite
java -cp "$WRITER:$OSMOSIS_LIB/*" org.openstreetmap.osmosis.core.Osmosis \\
  --read-pbf file=probe.pbf \\
  --mapfile-writer file=plain/{filename} type=ram \\
  bbox={probe.build_bbox.as_mapsforge()} zoom-interval-conf=13,13,13,14,14,14 \\
  tag-conf-file=src/igpsport_mapgen/profiles/tag-binavi-bike.xml
java -cp "$WRITER:$OSMOSIS_LIB/*" org.openstreetmap.osmosis.core.Osmosis \\
  --read-pbf file=probe.pbf \\
  --mapfile-writer file=z14only/{filename} type=ram \\
  bbox={probe.build_bbox.as_mapsforge()} zoom-interval-conf=14,14,14 \\
  tag-conf-file=src/igpsport_mapgen/profiles/tag-binavi-bike.xml
cp plain/{filename} vendorflag/{filename}
python tools/patch_version.py vendorflag/{filename}
```
"""


def expected_rows(probe: RulerProbe) -> list[dict[str, float | str]]:
    """Structured truth table for the offline checker and its fixture test."""
    return [
        {'label': point.label, 'distance_m': point.distance_m, 'lat': point.lat, 'lon': point.lon}
        for point in probe.pois
    ]
