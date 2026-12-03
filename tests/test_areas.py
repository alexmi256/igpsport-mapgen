"""Area configuration loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from igpsport_mapgen.areas import ConfigError, discover_areas, find_area, load_area

REPO_ROOT = Path(__file__).resolve().parents[1]
AREAS = REPO_ROOT / 'areas'


def test_shipped_montreal_area_loads() -> None:
    area = find_area(AREAS, 'montreal')
    assert area.country == 'CA'
    assert area.budget_records == 2300
    assert area.rules.protect == ('cycleway', 'path')
    assert len(area.rules.exclude) == 3
    assert area.rules.remap[0].new_value == 'pedestrian'
    assert ('amenity', 'bicycle_parking') in area.rules.name_pois


def test_shipped_area_is_tile_aligned_and_named_correctly() -> None:
    area = find_area(AREAS, 'montreal')
    assert len(area.geocode) == 12
    assert area.filename('261107') == f'CA0000261107{area.geocode}.map'
    assert area.filename('261107', overview=True) == f'CA00A0261107{area.overview_geocode}.map'
    assert len(area.overview_geocode) == 12


def test_default_centre_is_not_a_home_address() -> None:
    """The shipped area must carry a generic city centre, not someone's house."""
    area = find_area(AREAS, 'montreal')
    assert area.bbox.min_lat < 45.5019 < area.bbox.max_lat
    assert area.bbox.min_lon < -73.5674 < area.bbox.max_lon


def test_bbox_file_wins_over_centre(tmp_path: Path) -> None:
    path = tmp_path / 'area.toml'
    path.write_text(
        'name = "t"\ncountry = "CA"\nsource_url = "https://example.invalid/x.pbf"\nregion = "r"\n'
        'bbox = [45.0, -74.0, 46.0, -73.0]\n',
        encoding='utf-8',
    )
    area = load_area(path)
    assert area.bbox.as_tuple() == pytest.approx((45.0, -74.0, 46.0, -73.0))


def test_centre_without_radius_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / 'area.toml'
    path.write_text(
        'name = "t"\ncountry = "CA"\nsource_url = "https://example.invalid/x.pbf"\n'
        'region = "r"\ncentre = [45.0, -73.0]\n',
        encoding='utf-8',
    )
    with pytest.raises(ConfigError, match='radius_km'):
        load_area(path)


def test_neither_bbox_nor_centre_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / 'area.toml'
    path.write_text('name = "t"\ncountry = "CA"\nsource_url = "u"\nregion = "r"\n', encoding='utf-8')
    with pytest.raises(ConfigError, match='bbox or centre'):
        load_area(path)


def test_missing_required_key_names_the_file(tmp_path: Path) -> None:
    path = tmp_path / 'area.toml'
    path.write_text('name = "t"\n', encoding='utf-8')
    with pytest.raises(ConfigError, match='country'):
        load_area(path)


def test_duplicate_names_are_rejected(tmp_path: Path) -> None:
    body = 'name = "same"\ncountry = "CA"\nsource_url = "u"\nregion = "r"\nbbox = [45.0, -74.0, 46.0, -73.0]\n'
    (tmp_path / 'a.toml').write_text(body, encoding='utf-8')
    (tmp_path / 'b.toml').write_text(body, encoding='utf-8')
    with pytest.raises(ConfigError, match='duplicate'):
        discover_areas(tmp_path)


def test_empty_directory_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match='no area files'):
        discover_areas(tmp_path)
