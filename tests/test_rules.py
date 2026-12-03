"""Tag matching, the bike guard and the rules container."""

from __future__ import annotations

from igpsport_mapgen.rules import Remap, Rules, has_bike_tags, tags_match, value_matches


def test_exact_value_match() -> None:
    assert value_matches('concrete', 'concrete')
    assert not value_matches('concrete:plates', 'concrete')
    assert not value_matches(None, 'concrete')


def test_prefix_match_covers_concrete_subtypes() -> None:
    for surface in ('concrete', 'concrete:plates', 'concrete:lanes'):
        assert value_matches(surface, 'concrete*')
    assert not value_matches('asphalt', 'concrete*')


def test_tags_match_is_and_not_or() -> None:
    tags = {'footway': 'sidewalk', 'surface': 'concrete'}
    assert tags_match(tags, {'footway': 'sidewalk', 'surface': 'concrete'})
    assert not tags_match(tags, {'footway': 'sidewalk', 'surface': 'asphalt'})


def test_bike_guard_recognises_every_route() -> None:
    assert has_bike_tags({'highway': 'cycleway'})
    assert has_bike_tags({'highway': 'footway', 'bicycle': 'designated'})
    assert has_bike_tags({'highway': 'footway', 'cycleway': 'lane'})
    assert has_bike_tags({'highway': 'footway', 'cycleway:left': 'track'})
    assert has_bike_tags({'highway': 'path', 'bicycle_road': 'yes'})
    assert not has_bike_tags({'highway': 'footway', 'surface': 'concrete'})


def test_drop_reason_spares_bike_tagged_ways() -> None:
    rules = Rules(exclude=({'footway': 'sidewalk', 'surface': 'concrete*'},))
    plain = {'highway': 'footway', 'footway': 'sidewalk', 'surface': 'concrete:plates'}
    shared = dict(plain, bicycle='yes')
    assert rules.drop_reason(plain) == {'footway': 'sidewalk', 'surface': 'concrete*'}
    assert rules.drop_reason(shared) is None


def test_drop_reason_keeps_unmatched_ways() -> None:
    rules = Rules(exclude=({'footway': 'sidewalk', 'surface': 'concrete*'},))
    assert rules.drop_reason({'highway': 'footway', 'footway': 'sidewalk', 'surface': 'paving_stones'}) is None


def test_remap_requires_the_when_clause() -> None:
    remap = Remap(key='highway', value='service', new_value='pedestrian', when={'service': 'alley'})
    assert remap.applies({'highway': 'service', 'service': 'alley'})
    assert not remap.applies({'highway': 'service', 'service': 'driveway'})
    assert not remap.applies({'highway': 'residential', 'service': 'alley'})


def test_remap_without_when_matches_the_pair_only() -> None:
    remap = Remap(key='highway', value='service', new_value='pedestrian')
    assert remap.applies({'highway': 'service'})
