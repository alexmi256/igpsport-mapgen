"""Per-tile load measurement and the budget that keeps the device rendering.

The device truncates a tile it cannot hold: paths vanish, then roads and area
fills. Measured on a BiNavi Air, a z14 tile draws completely at 2 350 records
with 8 600 points and starts losing features at 2 400 records with 9 038, while
a 1 972-record tile is fine even with 22 902 points. So the dominant term is the
feature count and vertices are worth roughly one fiftieth of a record.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

TILE_LINE = re.compile(r'^(\d+),(\d+) records=(\d+) points=(\d+)$')

#: The measured device ceiling on the weighted score: 2 350 records + 8 600 points
#: (2 522) draws; 2 400 records + 9 038 points (2 580) loses paths. The area's
#: ``budget_records`` is the target we thin towards, this is the line a build must
#: never cross, because past it the map silently loses detail on hardware.
HARD_LIMIT = 2530


@dataclass(frozen=True)
class TileLoad:
    x: int
    y: int
    records: int
    points: int

    @property
    def key(self) -> tuple[int, int]:
        return (self.x, self.y)


def score(records: int, points: int, points_per_record: int = 50) -> float:
    """Weighted load. Above ~2 530 the device starts dropping features."""
    return records + points / points_per_record


def parse_tilecounts(text: str) -> list[TileLoad]:
    """Parse the output of ``DumpMap tilecounts <map> <zoom>``.

    The first line is a summary (``tiles=… records=… max=…``) and is ignored.
    """
    loads: list[TileLoad] = []
    for line in text.splitlines():
        match = TILE_LINE.match(line.strip())
        if match:
            loads.append(TileLoad(int(match[1]), int(match[2]), int(match[3]), int(match[4])))
    return loads


def over_budget(loads: list[TileLoad], budget: float, points_per_record: int = 50) -> dict[tuple[int, int], float]:
    """Tiles whose weighted load exceeds the budget, mapped to their score."""
    return {
        load.key: score(load.records, load.points, points_per_record)
        for load in loads
        if score(load.records, load.points, points_per_record) > budget
    }


def summarise(loads: list[TileLoad], points_per_record: int = 50) -> str:
    if not loads:
        return 'no tiles measured'
    worst = max(loads, key=lambda load: score(load.records, load.points, points_per_record))
    total = sum(load.records for load in loads)
    return (
        f'{len(loads)} tiles, {total} records, '
        f'mean {total / len(loads):.1f}, worst {worst.records} records / '
        f'score {score(worst.records, worst.points, points_per_record):.0f} at {worst.x},{worst.y}'
    )
