"""Choosing what to prune from a tile that holds too much.

Two halves: a pure planner that decides which ways to drop (tested), and a
loader that finds those ways in a very large OPL file (not tested — it needs the
whole node table in memory and a real extract to be meaningful).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from .opl import iter_records

Z = 14
NLAT = 111132.0

#: Lower number is dropped first. Sidewalks and driveways pay before streets,
#: cycleways and paths are protected outright.
PRIORITY: dict[str, int] = {
    'footway': 0,
    'steps': 1,
    'pedestrian': 2,
    'service': 3,
    'living_street': 4,
    'alley': 5,
    'residential': 6,
    'unclassified': 6,
    'road': 6,
    'tertiary': 7,
    'tertiary_link': 7,
    'secondary': 8,
    'secondary_link': 8,
    'primary': 9,
    'primary_link': 9,
    'trunk': 10,
    'trunk_link': 10,
    'track': 11,
    'cycleway': 12,
    'path': 12,
}

DEFAULT_PRIORITY = 6


@dataclass(frozen=True)
class Candidate:
    """A way that may be dropped, with what the ranking needs."""

    way_id: int
    cls: str
    length: float

    @property
    def rank(self) -> tuple[int, float]:
        return (PRIORITY.get(self.cls, DEFAULT_PRIORITY), self.length)


def class_of(tags: dict[str, str]) -> str:
    """Class used for ranking. An alley keeps its own class after remapping."""
    if tags.get('service') == 'alley':
        return 'alley'
    return tags.get('highway', '')


def select_drops(
    tiles: dict[tuple[int, int], float],
    candidates: dict[tuple[int, int], list[Candidate]],
    budget: float,
    protected: frozenset[str] = frozenset({'cycleway', 'path'}),
) -> set[int]:
    """Pick ways to remove so every over-budget tile falls under `budget`.

    A tile that is 3 700 against a 2 530 budget needs roughly 1 170 ways out,
    since one way is one record; the +2 margin covers rounding.
    """
    drops: set[int] = set()
    for tile, load in sorted(tiles.items(), key=lambda item: -item[1]):
        excess = int(load - budget) + 2
        if excess <= 0:
            continue
        pool = [candidate for candidate in candidates.get(tile, []) if candidate.cls not in protected]
        pool.sort(key=lambda candidate: candidate.rank)
        for candidate in pool[:excess]:
            drops.add(candidate.way_id)
    return drops


def write_filtered(in_path: Path, out_path: Path, drop_ids: set[int]) -> int:
    """Copy the OPL, omitting the dropped ways. Returns lines written."""
    written = 0
    with out_path.open('w', encoding='utf-8') as handle, in_path.open(encoding='utf-8', errors='replace') as source:
        for line in source:
            if line[:1] == 'w':
                try:
                    way_id = int(line[1:].split(' ', 1)[0])
                except ValueError:
                    way_id = -1
                if way_id in drop_ids:
                    continue
            handle.write(line)
            written += 1
    return written


def _lon_to_x(lon: float) -> int:
    return int((lon + 180.0) / 360.0 * (1 << Z))


def _lat_to_y(lat: float) -> int:
    import math as _math

    r = _math.radians(lat)
    return int((1.0 - _math.log(_math.tan(r) + 1.0 / _math.cos(r)) / _math.pi) / 2.0 * (1 << Z))


def collect_candidates(  # pragma: no cover - needs numpy and a full extract
    opl_path: Path,
    tiles_over: dict[tuple[int, int], float],
) -> dict[tuple[int, int], list[Candidate]]:
    """Find droppable ways that start inside an over-budget tile.

    The node table is kept in flat numpy arrays (ids sorted, so ``searchsorted``)
    because a 150 km extract has ~26 M nodes and a dict of tuples costs 6 GB.
    Only ways whose first node lands in an over-budget tile are measured, which
    keeps the way pass cheap.
    """
    import numpy as np

    ids: list[int] = []
    lats: list[float] = []
    lons: list[float] = []
    with opl_path.open(encoding='utf-8', errors='replace') as handle:
        for line in handle:
            if line[:1] != 'n':
                continue
            parts = line.split(' ')
            lat = lon = None
            for token in parts:
                if token[:1] == 'x':
                    lon = float(token[1:])
                elif token[:1] == 'y':
                    lat = float(token[1:])
            if lat is None or lon is None:
                continue
            ids.append(int(parts[0][1:]))
            lats.append(lat)
            lons.append(lon)

    node_ids = np.array(ids, dtype=np.int64)
    node_lat = np.array(lats, dtype=np.float64)
    node_lon = np.array(lons, dtype=np.float64)
    del ids, lats, lons

    candidates: dict[tuple[int, int], list[Candidate]] = {}
    for record in iter_records(str(opl_path)):
        if record.kind != 'w' or not record.refs:
            continue
        index = int(np.searchsorted(node_ids, record.refs[0]))
        if index >= len(node_ids) or node_ids[index] != record.refs[0]:
            continue
        tile = (_lon_to_x(float(node_lon[index])), _lat_to_y(float(node_lat[index])))
        if tile not in tiles_over:
            continue
        lookup = np.searchsorted(node_ids, np.array(record.refs, dtype=np.int64))
        valid = node_ids[np.clip(lookup, 0, len(node_ids) - 1)] == np.array(record.refs, dtype=np.int64)
        lookup = lookup[valid]
        if len(lookup) < 2:
            continue
        lat = node_lat[lookup]
        lon = node_lon[lookup]
        steps = np.hypot(np.diff(lat) * NLAT, np.diff(lon) * NLAT * np.cos(np.radians(lat[:-1])))
        candidates.setdefault(tile, []).append(
            Candidate(record.object_id, class_of(record.tags), float(steps.sum())),
        )
    return candidates


def tile_of(lat: float, lon: float) -> tuple[int, int]:
    """z14 tile containing a point (exposed for tests and reporting)."""
    return (_lon_to_x(lon), _lat_to_y(lat))


__all__ = [
    'PRIORITY',
    'Candidate',
    'class_of',
    'collect_candidates',
    'math',
    'select_drops',
    'tile_of',
    'write_filtered',
]
