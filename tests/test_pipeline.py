"""Pipeline orchestration with every external tool replaced by a stub."""

from __future__ import annotations

from pathlib import Path

import pytest

from igpsport_mapgen import pipeline
from igpsport_mapgen.areas import Area
from igpsport_mapgen.geocode import BBox
from igpsport_mapgen.measure import TileLoad
from igpsport_mapgen.rules import Rules

AREA = Area(
    name='test',
    description='',
    country='CA',
    bbox=BBox(45.0, -74.0, 46.0, -73.0),
    source_url='https://example.invalid/x.pbf',
    region='r',
    budget_records=2300,
    rules=Rules(exclude=({'footway': 'sidewalk', 'surface': 'concrete*'},), protect=('cycleway', 'path')),
)


@pytest.fixture
def stubbed(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """Replace the tool calls and count them."""
    calls = {'extract': 0, 'build': 0, 'prepare': 0, 'thin': 0}

    def fake_extract(source: Path, bbox: BBox, out: Path) -> None:
        calls['extract'] += 1
        out.write_text('pbf', encoding='utf-8')

    def fake_to_opl(pbf: Path, opl: Path) -> None:
        opl.write_text(
            'w1 v1 dV Thighway=footway,footway=sidewalk,surface=concrete Nn1,n2\n',
            encoding='utf-8',
        )

    def fake_to_pbf(opl: Path, pbf: Path) -> None:
        pbf.write_text('pbf', encoding='utf-8')

    def fake_write_map(**kwargs: object) -> None:
        calls['build'] += 1
        Path(str(kwargs['out_map'])).write_text('map', encoding='utf-8')

    def fake_dump_tiles(map_path: Path, zoom: int, classpath: str, tool_dir: Path) -> list[TileLoad]:
        # Unthinned pass is over the 2 300 target but still under the device
        # limit, so thinning runs and a disabled thin pass still ships.
        if calls['thin'] == 0:
            return [TileLoad(1, 1, 2350, 8000)]
        return [TileLoad(1, 1, 2200, 8000)]

    monkeypatch.setattr(pipeline.build, 'extract', fake_extract)
    monkeypatch.setattr(pipeline.build, 'pbf_to_opl', fake_to_opl)
    monkeypatch.setattr(pipeline.build, 'opl_to_pbf', fake_to_pbf)
    monkeypatch.setattr(pipeline.build, 'write_map', fake_write_map)
    monkeypatch.setattr(pipeline.build, 'dump_tiles', fake_dump_tiles)

    def fake_select_drops(*args: object, **kwargs: object) -> set[int]:
        calls['thin'] += 1
        return {1}

    monkeypatch.setattr(pipeline.thin, 'collect_candidates', lambda *a, **k: {(1, 1): []})
    monkeypatch.setattr(pipeline.thin, 'select_drops', fake_select_drops)
    return calls


def test_build_produces_both_files(stubbed: dict[str, int], tmp_path: Path) -> None:
    source = tmp_path / 'source.pbf'
    source.write_text('pbf', encoding='utf-8')
    result = pipeline.build_area(
        AREA,
        source_pbf=source,
        workdir=tmp_path / 'work',
        outdir=tmp_path / 'dist',
        date='261107',
        classpath='cp',
        tool_dir=tmp_path,
    )
    assert result.map_path.exists()
    assert result.overview_path is not None and result.overview_path.exists()
    assert result.map_path.name.startswith('CA0000261107')
    assert result.overview_path.name.startswith('CA00A0261107')
    assert stubbed['thin'] == 1
    assert result.dropped_ways == 1


def test_overview_can_be_switched_off(stubbed: dict[str, int], tmp_path: Path) -> None:
    area = Area(**{**AREA.__dict__, 'overview': False})
    source = tmp_path / 'source.pbf'
    source.write_text('pbf', encoding='utf-8')
    result = pipeline.build_area(
        area,
        source_pbf=source,
        workdir=tmp_path / 'work',
        outdir=tmp_path / 'dist',
        date='261107',
        classpath='cp',
        tool_dir=tmp_path,
    )
    assert result.overview_path is None


def test_compliant_map_is_not_thinned(stubbed: dict[str, int], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline.build, 'dump_tiles', lambda *a, **k: [TileLoad(1, 1, 1200, 3000)])
    source = tmp_path / 'source.pbf'
    source.write_text('pbf', encoding='utf-8')
    result = pipeline.build_area(
        AREA,
        source_pbf=source,
        workdir=tmp_path / 'work',
        outdir=tmp_path / 'dist',
        date='261107',
        classpath='cp',
        tool_dir=tmp_path,
    )
    assert stubbed['thin'] == 0
    assert result.dropped_ways == 0


def test_thin_can_be_disabled(stubbed: dict[str, int], tmp_path: Path) -> None:
    source = tmp_path / 'source.pbf'
    source.write_text('pbf', encoding='utf-8')
    result = pipeline.build_area(
        AREA,
        source_pbf=source,
        workdir=tmp_path / 'work',
        outdir=tmp_path / 'dist',
        date='261107',
        classpath='cp',
        tool_dir=tmp_path,
        thin_enabled=False,
    )
    assert stubbed['thin'] == 0
    assert result.dropped_ways == 0


def test_a_map_past_the_device_limit_is_refused(
    stubbed: dict[str, int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Shipping an over-limit map is the failure this project exists to prevent."""
    monkeypatch.setattr(pipeline.build, 'dump_tiles', lambda *a, **k: [TileLoad(1, 1, 2600, 9000)])
    source = tmp_path / 'source.pbf'
    source.write_text('pbf', encoding='utf-8')
    with pytest.raises(pipeline.BudgetError, match='device limit'):
        pipeline.build_area(
            AREA,
            source_pbf=source,
            workdir=tmp_path / 'work',
            outdir=tmp_path / 'dist',
            date='261107',
            classpath='cp',
            tool_dir=tmp_path,
            thin_enabled=False,
        )


def test_allowing_it_explicitly_ships_anyway(
    stubbed: dict[str, int],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pipeline.build, 'dump_tiles', lambda *a, **k: [TileLoad(1, 1, 2600, 9000)])
    source = tmp_path / 'source.pbf'
    source.write_text('pbf', encoding='utf-8')
    result = pipeline.build_area(
        AREA,
        source_pbf=source,
        workdir=tmp_path / 'work',
        outdir=tmp_path / 'dist',
        date='261107',
        classpath='cp',
        tool_dir=tmp_path,
        thin_enabled=False,
        allow_over_budget=True,
    )
    assert result.tiles_over_limit == 1


def test_summary_mentions_budget_and_tiles(stubbed: dict[str, int], tmp_path: Path) -> None:
    source = tmp_path / 'source.pbf'
    source.write_text('pbf', encoding='utf-8')
    result = pipeline.build_area(
        AREA,
        source_pbf=source,
        workdir=tmp_path / 'work',
        outdir=tmp_path / 'dist',
        date='261107',
        classpath='cp',
        tool_dir=tmp_path,
    )
    summary = result.summary()
    assert 'worst weighted score' in summary
    assert 'target 2300' in summary
    assert 'device limit 2530' in summary
    assert result.worst_score > 0
