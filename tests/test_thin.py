"""Choosing what to prune from an over-budget tile."""

from __future__ import annotations

from pathlib import Path

from igpsport_mapgen.thin import (
    PRIORITY,
    Candidate,
    class_of,
    select_drops,
    tile_of,
    write_filtered,
)


def test_class_of_gives_alleys_their_own_rank() -> None:
    assert class_of({'highway': 'service', 'service': 'alley'}) == 'alley'
    assert class_of({'highway': 'service', 'service': 'driveway'}) == 'service'
    assert class_of({'highway': 'cycleway'}) == 'cycleway'


def test_footways_are_dropped_before_cycleways() -> None:
    assert PRIORITY['footway'] < PRIORITY['residential'] < PRIORITY['cycleway']


def test_select_drops_removes_enough_and_cheapest_first() -> None:
    tile: tuple[int, int] = (1, 1)
    candidates = {
        tile: [
            Candidate(10, 'cycleway', 500.0),
            Candidate(11, 'footway', 900.0),
            Candidate(12, 'footway', 100.0),
            Candidate(13, 'residential', 800.0),
        ],
    }
    drops = select_drops({tile: 2600.0}, candidates, budget=2530)
    # 70 over budget, plus the +2 margin -> 72 wanted, only 3 eligible ways exist
    assert 12 in drops
    assert 11 in drops
    assert 13 in drops
    assert 10 not in drops, 'cycleways are protected'


def test_select_drops_respects_a_custom_protect_set() -> None:
    tile: tuple[int, int] = (2, 2)
    candidates = {tile: [Candidate(20, 'cycleway', 100.0), Candidate(21, 'footway', 100.0)]}
    drops = select_drops({tile: 3000.0}, candidates, budget=2530, protected=frozenset({'path'}))
    assert 20 in drops
    assert 21 in drops


def test_tiles_under_budget_contribute_nothing() -> None:
    assert select_drops({(3, 3): 2000.0}, {(3, 3): [Candidate(1, 'footway', 5.0)]}, budget=2530) == set()


def test_write_filtered_keeps_everything_but_the_dropped_ways(tmp_path: Path) -> None:
    source = tmp_path / 'in.opl'
    source.write_text(
        'n1 v1 dV\nw10 v1 dV Thighway=footway Nn1,n2\nw11 v1 dV Thighway=cycleway Nn1,n2\n',
        encoding='utf-8',
    )
    target = tmp_path / 'out.opl'
    written = write_filtered(source, target, {10})
    assert written == 2
    body = target.read_text(encoding='utf-8')
    assert 'w10' not in body
    assert 'w11' in body


def test_write_filtered_ignores_lines_without_a_numeric_id(tmp_path: Path) -> None:
    source = tmp_path / 'in.opl'
    source.write_text('wBAD v1\n', encoding='utf-8')
    target = tmp_path / 'out.opl'
    assert write_filtered(source, target, {1}) == 1


def test_tile_of_places_montreal_in_the_expected_tile() -> None:
    assert tile_of(45.5019, -73.5674) == (4843, 5861)
