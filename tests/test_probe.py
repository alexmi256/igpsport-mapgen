"""The placement probe's geometry and header variant.

The ruler is only useful if the coordinates in the README are the coordinates
in the file, so these tests pin the geometry rather than just its shape.
"""

from __future__ import annotations

import math

import pytest

from igpsport_mapgen import probe


def test_reported_position_lands_in_the_expected_z14_tile() -> None:
    tile = probe.tile_for(45.5019, -73.5674, 14)
    assert (tile.zoom, tile.x, tile.y) == (14, 4843, 5861)


def test_destination_matches_great_circle_distance_and_bearing() -> None:
    lat, lon = probe.destination(45.52, -73.58, 45.0, 1_000.0)
    assert probe.distance_m(45.52, -73.58, lat, lon) == pytest.approx(1_000.0, abs=0.01)
    assert probe.bearing_deg(45.52, -73.58, lat, lon) == pytest.approx(45.0, abs=0.05)


def test_ruler_stays_inside_one_tile_and_has_the_stated_spacing() -> None:
    tile = probe.tile_for(45.5019, -73.5674, 14)
    ruler = probe.build_ruler(tile)
    assert len(ruler.vertices) == 25
    assert len(ruler.pois) == 13
    assert all(tile.contains(point.lat, point.lon) for point in (*ruler.vertices, *ruler.pois))
    for distance, point in enumerate(ruler.vertices):
        assert probe.distance_m(ruler.origin.lat, ruler.origin.lon, point.lat, point.lon) == pytest.approx(
            distance * 50.0, abs=0.05
        )
    for distance, point in enumerate(ruler.pois):
        assert point.label == f'{distance * 100} m'


def test_ruler_refuses_to_cross_a_tile_edge() -> None:
    tile = probe.tile_for(45.5019, -73.5674, 14)
    with pytest.raises(ValueError, match='does not fit'):
        probe.build_ruler(tile, length_m=4_000.0)


def test_ruler_refuses_a_partial_step() -> None:
    tile = probe.tile_for(45.5019, -73.5674, 14)
    with pytest.raises(ValueError, match='whole number'):
        probe.build_ruler(tile, length_m=1_225.0)


def test_osm_xml_has_one_way_and_named_pois() -> None:
    ruler = probe.build_ruler(probe.tile_for(45.5019, -73.5674, 14))
    xml = probe.osm_xml(ruler)
    assert xml.count('<node ') == len(ruler.vertices) + len(ruler.pois)
    assert xml.count('<nd ref=') == len(ruler.vertices)
    assert '<tag k="highway" v="primary"/>' in xml
    assert '<tag k="name" v="1200 m"/>' in xml


def test_build_bbox_reaches_north_and_west_only() -> None:
    """The writer shifts its tile grid if the box is extended east or south."""
    ruler = probe.build_ruler(probe.tile_for(45.5019, -73.5674, 14))
    box = ruler.build_bbox
    assert box.min_lat == ruler.bbox.min_lat
    assert box.max_lon == ruler.bbox.max_lon
    assert box.max_lat > ruler.bbox.max_lat
    assert box.min_lon < ruler.bbox.min_lon
    # the probe itself still lies inside the box
    assert all(box.min_lat <= point.lat <= box.max_lat for point in ruler.vertices)
    assert all(box.min_lon <= point.lon <= box.max_lon for point in ruler.vertices)


def test_build_street_follows_a_polyline() -> None:
    tile = probe.tile_for(45.5019, -73.5674, 14)
    points = [(45.5019, -73.5674), (45.5050, -73.5720)]
    ruler = probe.build_street(points, tile=tile)
    assert ruler.origin.lat == pytest.approx(45.5019)
    assert ruler.origin.lon == pytest.approx(-73.5674)
    assert ruler.length_m == pytest.approx(probe.distance_m(*points[0], *points[1]), abs=0.5)
    # every 100 m up to just before the end, never past it
    assert [round(p.distance_m) for p in ruler.pois] == [0, 100, 200, 300, 400]
    assert ruler.vertices[-1].distance_m == pytest.approx(ruler.length_m, abs=0.01)
    assert all(tile.contains(p.lat, p.lon) for p in ruler.vertices)
    assert all(tile.contains(p.lat, p.lon) for p in ruler.pois)


def test_build_street_rejects_points_outside_the_tile() -> None:
    tile = probe.tile_for(45.5019, -73.5674, 14)
    with pytest.raises(ValueError, match='inside the probe tile'):
        probe.build_street([(45.5019, -73.5674), (45.6, -73.5674)], tile=tile)


def test_build_street_needs_two_points() -> None:
    tile = probe.tile_for(45.5019, -73.5674, 14)
    with pytest.raises(ValueError, match='two points'):
        probe.build_street([(45.5019, -73.5674)], tile=tile)


def test_probe_filename_is_a_device_filename_with_a_zero_span() -> None:
    ruler = probe.build_ruler(probe.tile_for(45.5019, -73.5674, 14))
    assert probe.probe_filename('261213', ruler) == 'CA00002612133QJ4IT000000.map'


def test_version_patch_changes_only_the_four_version_bytes() -> None:
    original = b'\x00' * 24 + probe.STOCK_VERSION + b'\x00' * 4 + b'payload'
    patched = probe.patch_version(original)
    assert probe.header_version(patched) == 0x80000003
    assert patched[: probe.VERSION_OFFSET] == original[: probe.VERSION_OFFSET]
    assert patched[probe.VERSION_OFFSET + 4 :] == original[probe.VERSION_OFFSET + 4 :]
    assert sum(1 for left, right in zip(original, patched, strict=True) if left != right) == 1


def test_version_patch_refuses_a_file_it_does_not_understand() -> None:
    with pytest.raises(ValueError, match='stock version'):
        probe.patch_version(b'\x00' * 32)
    with pytest.raises(ValueError, match='four bytes'):
        probe.patch_version(b'\x00' * 24 + probe.STOCK_VERSION + b'\x00' * 4, version=b'\x00')


def test_readme_states_the_true_bearing_and_the_install_order() -> None:
    ruler = probe.build_ruler(probe.tile_for(45.5019, -73.5674, 14))
    text = probe.readme(ruler, '261213')
    assert '45° true' in text
    assert 'not magnetic' in text
    assert 'CA00002612133QJ4IT000000.map' in text
    assert 'z14 only' in text
    assert text.count('| 1200 |') == 2


def test_expected_rows_are_the_poi_truth_table() -> None:
    ruler = probe.build_ruler(probe.tile_for(45.5019, -73.5674, 14))
    rows = probe.expected_rows(ruler)
    assert [row['label'] for row in rows[:2]] == ['0 m', '100 m']
    assert math.isclose(float(rows[-1]['distance_m']), 1_200.0)
