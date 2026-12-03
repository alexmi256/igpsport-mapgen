"""Tile maths, bbox alignment and iGPSPORT filename geocodes."""

from __future__ import annotations

import pytest

from igpsport_mapgen.geocode import (
    BBox,
    align_bbox,
    bbox_around,
    decode_base36,
    decode_geocode,
    encode_base36,
    encode_geocode,
    map_filename,
    tile_bounds,
    tile_x,
    tile_y,
)

# A tile-aligned 3x3 z13 block over Montreal. The vendor's own sources name this
# block 1V829C002002 - spans are tiles-1, so 3 tiles encode as 002.
MONTREAL_3X3 = BBox(45.490945692627314, -73.65234375, 45.58328975600631, -73.5205078125)


def test_base36_roundtrip() -> None:
    for value in (0, 8, 35, 36, 1295, 4128):
        assert decode_base36(encode_base36(value)) == value
    assert encode_base36(4128) == '36O'
    assert encode_base36(7) == '007'


def test_base36_rejects_negative() -> None:
    with pytest.raises(ValueError, match='negative'):
        encode_base36(-1)


def test_geocode_matches_vendor_convention() -> None:
    assert encode_geocode(MONTREAL_3X3, zoom=13) == '1V829C002002'


def test_geocode_roundtrip_returns_covering_box() -> None:
    decoded = decode_geocode('1V829C002002', zoom=13)
    assert decoded.min_lat <= MONTREAL_3X3.min_lat
    assert decoded.max_lat >= MONTREAL_3X3.max_lat
    assert decoded.min_lon <= MONTREAL_3X3.min_lon
    assert decoded.max_lon >= MONTREAL_3X3.max_lon


def test_geocode_rejects_wrong_length() -> None:
    with pytest.raises(ValueError, match='12 characters'):
        decode_geocode('short', zoom=13)


def test_bbox_around_is_tile_aligned_and_covers_the_circle() -> None:
    box = bbox_around(45.5019, -73.5674, 150.0)
    assert box.min_lat < 45.5019 - 1.0
    assert box.max_lat > 45.5019 + 1.0
    aligned = align_bbox(box, zoom=13)
    assert aligned.as_tuple() == pytest.approx(box.as_tuple(), abs=1e-9)


def test_tile_bounds_and_index_agree() -> None:
    box = tile_bounds(2420, 2928, 13)
    assert tile_x(box.min_lon, 13) == 2420
    assert tile_y(box.max_lat, 13) == 2928


def test_bbox_strings_use_the_orders_the_tools_want() -> None:
    assert MONTREAL_3X3.as_mapsforge().startswith('45.490946,-73.652344')
    assert MONTREAL_3X3.as_osmium().startswith('-73.652344,45.490946')


def test_map_filename_marks_the_overview_file() -> None:
    assert map_filename('CA', '261107', '1U128402H02I') == 'CA00002611071U128402H02I.map'
    assert map_filename('CA', '261107', '044050006005', overview=True) == 'CA00A0261107044050006005.map'
