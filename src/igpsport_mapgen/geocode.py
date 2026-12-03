"""Tile maths and iGPSPORT filename geocodes."""

from __future__ import annotations

import math
from dataclasses import dataclass

B36 = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'


@dataclass(frozen=True)
class BBox:
    """WGS84 bounding box."""

    min_lat: float
    min_lon: float
    max_lat: float
    max_lon: float

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.min_lat, self.min_lon, self.max_lat, self.max_lon)

    def as_mapsforge(self) -> str:
        """The order the mapsforge writer wants: minLat,minLon,maxLat,maxLon."""
        return f'{self.min_lat:.6f},{self.min_lon:.6f},{self.max_lat:.6f},{self.max_lon:.6f}'

    def as_osmium(self) -> str:
        """The order osmium extract wants: minLon,minLat,maxLon,maxLat."""
        return f'{self.min_lon:.6f},{self.min_lat:.6f},{self.max_lon:.6f},{self.max_lat:.6f}'


def tile_x(lon: float, zoom: int) -> int:
    return int((lon + 180.0) / 360.0 * (1 << zoom))


def tile_y(lat: float, zoom: int) -> int:
    r = math.radians(lat)
    return int((1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * (1 << zoom))


def tile_bounds(x: int, y: int, zoom: int) -> BBox:
    n = 1 << zoom
    min_lon = x / n * 360.0 - 180.0
    max_lon = (x + 1) / n * 360.0 - 180.0
    max_lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    min_lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + 1) / n))))
    return BBox(min_lat, min_lon, max_lat, max_lon)


def bbox_around(lat: float, lon: float, radius_km: float) -> BBox:
    """Square box of `radius_km` in every direction, aligned out to whole z13 tiles."""
    dlat = radius_km * 1000.0 / 111132.0
    dlon = radius_km * 1000.0 / (111132.0 * math.cos(math.radians(lat)))
    raw = BBox(lat - dlat, lon - dlon, lat + dlat, lon + dlon)
    return align_bbox(raw, zoom=13)


def align_bbox(bbox: BBox, zoom: int) -> BBox:
    """Expand a bbox outwards so it sits exactly on tile edges.

    Partial tiles are what produced an entire tile of missing POIs during
    development, so every build starts from an aligned box.
    """
    x0 = tile_x(bbox.min_lon, zoom)
    x1 = tile_x(bbox.max_lon - 1e-9, zoom)
    y0 = tile_y(bbox.max_lat, zoom)
    y1 = tile_y(bbox.min_lat + 1e-9, zoom)
    north_west = tile_bounds(x0, y0, zoom)
    south_east = tile_bounds(x1, y1, zoom)
    return BBox(south_east.min_lat, north_west.min_lon, north_west.max_lat, south_east.max_lon)


def encode_base36(value: int, width: int = 3) -> str:
    if value < 0:
        msg = f'cannot encode negative tile index {value}'
        raise ValueError(msg)
    digits = ''
    for _ in range(width):
        digits = B36[value % 36] + digits
        value //= 36
    return digits


def decode_base36(text: str) -> int:
    total = 0
    for char in text:
        total = total * 36 + B36.index(char)
    return total


def encode_geocode(bbox: BBox, zoom: int) -> str:
    """Twelve-character geocode: x, y, lon span, lat span, in base36.

    The vendor encodes spans as `tiles - 1`; encoding `tiles` makes every
    filename claim an extra tile of coverage.
    """
    x0 = tile_x(bbox.min_lon, zoom)
    x1 = tile_x(bbox.max_lon - 1e-9, zoom)
    y0 = tile_y(bbox.max_lat, zoom)
    y1 = tile_y(bbox.min_lat + 1e-9, zoom)
    return encode_base36(x0) + encode_base36(y0) + encode_base36(max(x1 - x0, 0)) + encode_base36(max(y1 - y0, 0))


def decode_geocode(geocode: str, zoom: int) -> BBox:
    if len(geocode) != 12:
        msg = f'geocode must be 12 characters, got {len(geocode)!r}'
        raise ValueError(msg)
    x0 = decode_base36(geocode[0:3])
    y0 = decode_base36(geocode[3:6])
    lon_span = decode_base36(geocode[6:9]) + 1
    lat_span = decode_base36(geocode[9:12]) + 1
    north_west = tile_bounds(x0, y0, zoom)
    south_east = tile_bounds(x0 + lon_span - 1, y0 + lat_span - 1, zoom)
    return BBox(south_east.min_lat, north_west.min_lon, north_west.max_lat, south_east.max_lon)


def map_filename(country: str, date: str, geocode: str, overview: bool = False) -> str:
    """<CC>0000<YYMMDD><geocode>.map, or <CC>00A0<YYMMDD><geocode>.map for the overview."""
    marker = '00A0' if overview else '0000'
    return f'{country}{marker}{date}{geocode}.map'
