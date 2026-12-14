"""Parsing CoordDump output and measuring decoded-coordinate error."""

from __future__ import annotations

from pathlib import Path

import pytest

from igpsport_mapgen.probe import ProbePoint, build_ruler, tile_for
from igpsport_mapgen.probe_check import (
    compare_pois,
    parse_coord_dump,
    parse_expected,
    parse_map_header,
    summarize,
)

FIXTURE = Path(__file__).parent / 'fixtures' / 'probe-coord-dump.txt'


def _header(version: int, subfiles: list[tuple[int, int, int]]) -> bytes:
    import struct

    magic = b'mapsforge binary OSM'
    head = magic + struct.pack('>i', 0) + struct.pack('>I', version)
    head += struct.pack('>q', 0) + struct.pack('>q', 0)
    head += struct.pack('>4i', 45_521_744, -73_586_426, 45_537_137, -73_564_453)
    head += struct.pack('>h', 256)
    head += bytes([len('Mercator')]) + b'Mercator'
    head += b'\x00' + struct.pack('>h', 0) + struct.pack('>h', 0) + bytes([len(subfiles)])
    for index, (base, low, high) in enumerate(subfiles):
        head += bytes([base, low, high]) + struct.pack('>qq', index, 100 * (index + 1))
    return head


DUMP = """\
# work/probe/plain/CA00002612133QJ4IR000000.map
# bbox BoundingBox{minLatitude=45.5217439, minLongitude=-73.5864258, maxLatitude=45.5371367, maxLongitude=-73.5644531}
## tile 4843,5861 ways=1 pois=2
  way hw=primary name="RULER 045" pts=25
      0 45.5244627 -73.5830778
      1 45.5247814 -73.5827602
  poi 45.5244627 -73.5830778 name="0 m"
  poi 45.5250999 -73.5824429 name="100 m"
"""


def test_parse_coord_dump_reads_tiles_ways_and_pois() -> None:
    tiles = parse_coord_dump(DUMP)
    assert len(tiles) == 1
    tile = tiles[0]
    assert (tile.x, tile.y) == (4843, 5861)
    assert len(tile.ways) == 1
    assert tile.ways[0].highway == 'primary'
    assert tile.ways[0].name == 'RULER 045'
    assert tile.ways[0].points == 25
    assert len(tile.ways[0].coordinates) == 2
    assert [poi.name for poi in tile.pois] == ['0 m', '100 m']


def test_compare_pois_reports_east_and_north_error() -> None:
    expected = [
        ProbePoint(distance_m=0.0, lat=45.5244627, lon=-73.5830778),
        ProbePoint(distance_m=100.0, lat=45.5250999, lon=-73.5824429),
    ]
    offsets = compare_pois(parse_coord_dump(DUMP)[0], expected)
    assert [offset.label for offset in offsets] == ['0 m', '100 m']
    assert offsets[0].distance_m == pytest.approx(0.0, abs=1e-3)
    assert summarize(offsets)['worst_m'] == pytest.approx(0.0, abs=1e-3)


def test_compare_pois_refuses_to_skip_a_missing_feature() -> None:
    with pytest.raises(ValueError, match='missing'):
        compare_pois(
            parse_coord_dump(DUMP)[0],
            [ProbePoint(distance_m=200.0, lat=45.0, lon=-73.0)],
        )


def test_compare_pois_refuses_duplicate_names() -> None:
    duplicate = DUMP + '  poi 45.5250999 -73.5824429 name="0 m"\n'
    with pytest.raises(ValueError, match='duplicate'):
        compare_pois(parse_coord_dump(duplicate)[0], [ProbePoint(0.0, 45.5244627, -73.5830778)])


def test_parse_expected_reads_the_generated_truth_table() -> None:
    payload = {'pois': [{'label': '0 m', 'distance_m': 0.0, 'lat': 45.5, 'lon': -73.5}]}
    assert parse_expected(payload) == [ProbePoint(distance_m=0.0, lat=45.5, lon=-73.5)]


def test_summarize_handles_an_empty_list() -> None:
    assert summarize([])['count'] == 0.0


def test_built_probe_fixture_decodes_within_ten_centimetres() -> None:
    """The fixture is CoordDump output from a real build of the current probe.

    The map itself is not committed (``*.map`` is ignored on purpose); its text
    dump is. This pins the writer round-trip, not feature counts: every named
    POI has to decode within 0.2 m of the coordinate the README states. The
    bound is 0.2 m rather than 0.1 m because the file stores coordinates in
    units of about 1e-6 degrees, i.e. roughly 0.11 m, so a tighter assertion
    would be measuring the encoder's grid rather than its correctness.
    """
    ruler = build_ruler(tile_for(45.5019, -73.5674, 14))
    tiles = parse_coord_dump(FIXTURE.read_text(encoding='utf-8'))
    assert len(tiles) == 1
    assert (tiles[0].x, tiles[0].y) == (ruler.tile.x, ruler.tile.y)
    stats = summarize(compare_pois(tiles[0], ruler.pois))
    assert stats['count'] == 13.0
    assert stats['worst_m'] <= 0.2


def test_map_header_reads_the_vendor_version_and_zoom_bands() -> None:
    header = parse_map_header(_header(0x80000003, [(13, 13, 13), (14, 14, 14)]))
    assert header.version_label == '0x80000003'
    assert header.tile_size == 256
    assert header.projection == 'Mercator'
    assert header.bbox.min_lat == pytest.approx(45.521744)
    assert [subfile.label() for subfile in header.subfiles] == ['13:13-13', '14:14-14']


def test_map_header_reads_a_single_zoom_subfile() -> None:
    header = parse_map_header(_header(3, [(14, 14, 14)]))
    assert header.version_label == '0x00000003'
    assert len(header.subfiles) == 1
    assert header.subfiles[0].size == 100


def test_map_header_rejects_a_non_map() -> None:
    with pytest.raises(ValueError, match='not a mapsforge'):
        parse_map_header(b'not a map at all')
