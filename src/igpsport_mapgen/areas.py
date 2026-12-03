"""Area configuration: one TOML file per map a project builds."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .geocode import BBox, bbox_around, encode_geocode, map_filename
from .rules import Remap, Rules


class ConfigError(ValueError):
    """Raised when an area file is missing required keys or is nonsensical."""


@dataclass(frozen=True)
class Area:
    """A map to build: where, how big, and which rules apply."""

    name: str
    description: str
    country: str
    bbox: BBox
    source_url: str
    region: str
    budget_records: int = 2300
    points_per_record: int = 50
    zoom_main: tuple[int, int, int, int] = (13, 13, 13, 14)
    zoom_overview: tuple[int, int, int, int] = (9, 9, 10, 11)
    overview: bool = True
    rules: Rules = field(default_factory=Rules)

    @property
    def geocode(self) -> str:
        return encode_geocode(self.bbox, self.zoom_main[0])

    @property
    def overview_geocode(self) -> str:
        return encode_geocode(self.bbox, self.zoom_overview[0])

    def filename(self, date: str, overview: bool = False) -> str:
        geocode = self.overview_geocode if overview else self.geocode
        return map_filename(self.country, date, geocode, overview=overview)

    @property
    def bbox_key(self) -> str:
        """Stable id of the covered tiles, used to deduplicate scheduled builds."""
        return f'{self.zoom_main[0]}-{self.geocode}'


def _require(data: dict[str, Any], key: str, where: Path) -> Any:
    if key not in data:
        msg = f'{where}: missing required key {key!r}'
        raise ConfigError(msg)
    return data[key]


def _parse_bbox(data: dict[str, Any], where: Path) -> BBox:
    if 'bbox' in data:
        values = data['bbox']
        if not isinstance(values, list) or len(values) != 4:
            msg = f'{where}: bbox must be a list of four numbers'
            raise ConfigError(msg)
        return BBox(*(float(v) for v in values))
    if 'centre' in data:
        lat, lon = (float(v) for v in data['centre'])
        radius = float(_require(data, 'radius_km', where))
        return bbox_around(lat, lon, radius)
    msg = f'{where}: needs either bbox or centre + radius_km'
    raise ConfigError(msg)


def load_area(path: Path) -> Area:
    """Read and validate one area TOML file."""
    with path.open('rb') as handle:
        data = tomllib.load(handle)

    rules_data = data.get('rules', {})
    remaps = tuple(
        Remap(
            key=str(item['key']),
            value=str(item['value']),
            new_value=str(item['new_value']),
            when={str(k): str(v) for k, v in item.get('when', {}).items()},
        )
        for item in rules_data.get('remap', [])
    )
    names = {(str(item['key']), str(item['value'])): str(item['name']) for item in rules_data.get('name_pois', [])}
    rules = Rules(
        exclude=tuple({str(k): str(v) for k, v in rule.items()} for rule in rules_data.get('exclude', [])),
        remap=remaps,
        name_pois=names,
        protect=tuple(str(v) for v in rules_data.get('protect', ['cycleway', 'path'])),
    )

    zoom_main = tuple(int(v) for v in data.get('zoom_main', [13, 13, 13, 14]))
    zoom_overview = tuple(int(v) for v in data.get('zoom_overview', [9, 9, 10, 11]))

    return Area(
        name=str(_require(data, 'name', path)),
        description=str(data.get('description', '')),
        country=str(_require(data, 'country', path)).upper()[:2],
        bbox=_parse_bbox(data, path),
        source_url=str(_require(data, 'source_url', path)),
        region=str(_require(data, 'region', path)),
        budget_records=int(data.get('budget_records', 2300)),
        points_per_record=int(data.get('points_per_record', 50)),
        zoom_main=(zoom_main[0], zoom_main[1], zoom_main[2], zoom_main[3]),
        zoom_overview=(zoom_overview[0], zoom_overview[1], zoom_overview[2], zoom_overview[3]),
        overview=bool(data.get('overview', True)),
        rules=rules,
    )


def discover_areas(directory: Path) -> list[Area]:
    """Load every ``*.toml`` in a directory, sorted by name."""
    if not directory.is_dir():
        msg = f'{directory}: not a directory'
        raise ConfigError(msg)
    areas = [load_area(path) for path in sorted(directory.glob('*.toml'))]
    if not areas:
        msg = f'{directory}: no area files found'
        raise ConfigError(msg)
    names = [area.name for area in areas]
    duplicates = {name for name in names if names.count(name) > 1}
    if duplicates:
        msg = f'duplicate area names: {sorted(duplicates)}'
        raise ConfigError(msg)
    return areas


def find_area(directory: Path, name: str) -> Area:
    for area in discover_areas(directory):
        if area.name == name:
            return area
    msg = f'area {name!r} not found in {directory}'
    raise ConfigError(msg)
