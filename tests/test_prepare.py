"""The prepare pass: dropping, naming and remapping, with stats."""

from __future__ import annotations

from pathlib import Path

from igpsport_mapgen.opl import OplRecord, parse_record
from igpsport_mapgen.prepare import PrepareStats, prepare_record, run
from igpsport_mapgen.rules import Remap, Rules

RULES = Rules(
    exclude=(
        {'footway': 'sidewalk', 'surface': 'concrete*'},
        {'footway': 'crossing', 'crossing': 'traffic_signals'},
    ),
    remap=(Remap(key='highway', value='service', new_value='pedestrian', when={'service': 'alley'}),),
    name_pois={('amenity', 'bicycle_parking'): 'bikeparking'},
)


def _record(line: str) -> OplRecord:
    record = parse_record(line)
    assert record is not None
    return record


def test_concrete_sidewalk_is_dropped() -> None:
    stats = PrepareStats()
    line = 'w1 v1 dV c0 t2024-01-01T00:00:00Z i0 u Thighway=footway,footway=sidewalk,surface=concrete:plates Nn1,n2\n'
    assert prepare_record(_record(line), RULES, stats) is None
    assert stats.dropped == 1
    assert stats.dropped_by_rule['footway=sidewalk&surface=concrete*'] == 1


def test_shared_use_sidewalk_survives() -> None:
    stats = PrepareStats()
    line = (
        'w2 v1 dV c0 t2024-01-01T00:00:00Z i0 u '
        'Thighway=footway,footway=sidewalk,surface=concrete,bicycle=designated Nn1,n2\n'
    )
    assert prepare_record(_record(line), RULES, stats) is not None
    assert stats.dropped == 0


def test_paving_stones_sidewalk_survives() -> None:
    stats = PrepareStats()
    line = 'w3 v1 dV c0 t2024-01-01T00:00:00Z i0 u Thighway=footway,footway=sidewalk,surface=paving_stones Nn1,n2\n'
    assert prepare_record(_record(line), RULES, stats) is not None


def test_signalised_crossing_is_dropped() -> None:
    stats = PrepareStats()
    line = 'w4 v1 dV c0 t2024-01-01T00:00:00Z i0 u Thighway=footway,footway=crossing,crossing=traffic_signals Nn1,n2\n'
    assert prepare_record(_record(line), RULES, stats) is None


def test_alley_is_remapped_and_the_service_tag_kept() -> None:
    stats = PrepareStats()
    line = 'w5 v1 dV c0 t2024-01-01T00:00:00Z i0 u Thighway=service,service=alley,surface=asphalt Nn1,n2\n'
    rendered = prepare_record(_record(line), RULES, stats)
    assert rendered is not None
    assert 'highway=pedestrian' in rendered
    assert 'service=alley' in rendered
    assert stats.remapped == 1


def test_driveway_is_not_remapped() -> None:
    stats = PrepareStats()
    line = 'w6 v1 dV c0 t2024-01-01T00:00:00Z i0 u Thighway=service,service=driveway Nn1,n2\n'
    rendered = prepare_record(_record(line), RULES, stats)
    assert rendered is not None
    assert 'highway=service' in rendered
    assert stats.remapped == 0


def test_unnamed_poi_gets_a_name() -> None:
    stats = PrepareStats()
    line = 'n7 v1 dV c0 t2024-01-01T00:00:00Z i0 u Tamenity=bicycle_parking x-73.5 y45.5\n'
    rendered = prepare_record(_record(line), RULES, stats)
    assert rendered is not None
    assert 'name=bikeparking' in rendered
    assert stats.named == 1


def test_named_poi_is_left_alone() -> None:
    stats = PrepareStats()
    line = 'n8 v1 dV c0 t2024-01-01T00:00:00Z i0 u Tamenity=bicycle_parking,name=Real x-73.5 y45.5\n'
    rendered = prepare_record(_record(line), RULES, stats)
    assert rendered is not None
    assert rendered.count('name=') == 1
    assert stats.named == 0


def test_untouched_line_is_written_verbatim() -> None:
    stats = PrepareStats()
    line = 'n9 v1 dV c0 t2024-01-01T00:00:00Z i0 u Thighway=crossing x-73.5 y45.5\n'
    rendered = prepare_record(_record(line), RULES, stats)
    assert rendered == line


def test_run_writes_a_filtered_file(tmp_path: Path) -> None:
    source = tmp_path / 'in.opl'
    source.write_text(
        'n1 v1 dV c0 t2024-01-01T00:00:00Z i0 u Tamenity=bicycle_parking x-73.5 y45.5\n'
        'w2 v1 dV c0 t2024-01-01T00:00:00Z i0 u Thighway=footway,footway=sidewalk,surface=concrete Nn1,n2\n'
        'w3 v1 dV c0 t2024-01-01T00:00:00Z i0 u Thighway=cycleway Nn1,n2\n',
        encoding='utf-8',
    )
    target = tmp_path / 'out.opl'
    stats = run(source, target, RULES)
    lines = target.read_text(encoding='utf-8').splitlines()
    assert len(lines) == 2
    assert stats.dropped == 1
    assert stats.named == 1
