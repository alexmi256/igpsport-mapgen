"""Tile load parsing and the weighted budget."""

from __future__ import annotations

from igpsport_mapgen.measure import HARD_LIMIT, TileLoad, over_budget, parse_tilecounts, score, summarise

SAMPLE = """tiles=3 records=4200 max=2400 mean=1400.0
4843,5859 records=2400 points=9038
4843,5860 records=1200 points=6000
4843,5861 records=600 points=1500
"""


def test_parse_skips_the_summary_line() -> None:
    loads = parse_tilecounts(SAMPLE)
    assert len(loads) == 3
    assert loads[0] == TileLoad(4843, 5859, 2400, 9038)


def test_parse_ignores_junk() -> None:
    assert parse_tilecounts('not a tile line\n') == []


def test_score_weights_vertices_at_one_fiftieth() -> None:
    assert score(2300, 0) == 2300
    assert score(2300, 5000) == 2400


def test_hard_limit_sits_between_the_measured_pass_and_failure() -> None:
    assert score(2350, 8600) < HARD_LIMIT, 'a tile that draws must be under the limit'
    assert score(2400, 9038) > HARD_LIMIT, 'a tile that loses paths must be over it'


def test_over_budget_matches_the_measured_ceiling() -> None:
    """2 350 records draws on device, 2 400 loses paths: 2 530 splits them."""
    pass_tile = TileLoad(1, 1, 2350, 8600)
    fail_tile = TileLoad(2, 2, 2400, 9038)
    over = over_budget([pass_tile, fail_tile], budget=2530)
    assert (1, 1) not in over
    assert (2, 2) in over


def test_vertex_heavy_tile_can_exceed_on_points_alone() -> None:
    heavy = TileLoad(3, 3, 2350, 17976)
    assert over_budget([heavy], budget=2530)


def test_summarise_reports_the_worst_tile() -> None:
    text = summarise(parse_tilecounts(SAMPLE))
    assert '3 tiles' in text
    assert 'worst 2400 records' in text
    assert '4843,5859' in text


def test_summarise_handles_no_tiles() -> None:
    assert summarise([]) == 'no tiles measured'
