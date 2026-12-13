"""Command construction for the external tools.

Nothing here runs a real tool: `build.run` is replaced with a recorder so the
tests assert on the argument vector, which is where the mistakes live (a swapped
bbox order produces a valid but empty map).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from igpsport_mapgen import build
from igpsport_mapgen.geocode import BBox

BBOX = BBox(45.490945, -73.652344, 45.583290, -73.520508)


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kwargs: object) -> str:
        calls.append(cmd)
        return ''

    monkeypatch.setattr(build, 'run', fake_run)
    return calls


def test_zoom_conf_expands_to_three_pairs() -> None:
    assert build.zoom_conf((13, 13, 13, 14)) == '13,13,13,14,14,14'
    assert build.zoom_conf((9, 9, 10, 11)) == '9,9,10,11,11,11'


def test_zoom_conf_collapses_an_identical_second_interval() -> None:
    """The z14-only probe would otherwise pass 14,14,14,14,14,14 to the writer."""
    assert build.zoom_conf((14, 14, 14, 14)) == '14,14,14'


def test_extract_uses_osmium_bbox_order(recorder: list[list[str]]) -> None:
    build.extract(Path('src.pbf'), BBOX, Path('clip.pbf'))
    cmd = recorder[0]
    assert cmd[0] == 'osmium'
    assert cmd[1] == 'extract'
    assert cmd[3] == '-73.652344,45.490945,-73.520508,45.583290'
    assert 'complete_ways' in cmd


def test_write_map_passes_mapsforge_bbox_order(recorder: list[list[str]]) -> None:
    build.write_map(
        pbf=Path('in.pbf'),
        out_map=Path('out.map'),
        bbox=BBOX,
        profile=Path('tag.xml'),
        band=(13, 13, 13, 14),
        classpath='writer.jar:tools',
        threads=2,
    )
    cmd = recorder[0]
    assert 'bbox=45.490945,-73.652344,45.583290,-73.520508' in cmd
    assert 'zoom-interval-conf=13,13,13,14,14,14' in cmd
    assert 'tag-conf-file=tag.xml' in cmd
    assert 'threads=2' in cmd


def test_java_classpath_is_absolute() -> None:
    """Relative parts break the moment a tool runs with a different cwd."""
    classpath = build.java_classpath(Path('writer.jar'), [Path('reader.jar')], Path('tools'))
    parts = classpath.split(':')
    assert all(Path(part).is_absolute() for part in parts)
    assert parts[0].endswith('writer.jar')
    assert parts[1].endswith('reader.jar')
    assert parts[2].endswith('tools')


def test_java_classpath_carries_osmosis() -> None:
    """Without osmosis the writer task has no main class to run."""
    classpath = build.java_classpath(
        Path('writer.jar'),
        [Path('reader.jar')],
        Path('tools'),
        extra=['osmosis/lib/*'],
    )
    # The glob is left alone: only the JVM expands it.
    assert classpath.endswith('tools:osmosis/lib/*')


def test_dump_tiles_passes_an_absolute_map_path(recorder: list[list[str]], tmp_path: Path) -> None:
    """The dumper runs with cwd=tool_dir, so a relative map path is not found."""
    build.dump_tiles(Path('work/main.map'), 14, 'cp', tmp_path)
    cmd = recorder[0]
    map_arg = cmd[cmd.index('tilecounts') + 1]
    assert Path(map_arg).is_absolute()
    assert map_arg.endswith('work/main.map')


def test_source_last_modified_returns_none_when_unreachable(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise OSError('offline')

    monkeypatch.setattr(build.urllib.request, 'urlopen', boom)
    assert build.source_last_modified('https://example.invalid/x.pbf') is None


def test_run_reports_a_missing_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess

    def missing(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, 'run', missing)
    with pytest.raises(build.ToolError, match='not found'):
        build.run(['definitely-not-a-tool'])


def test_run_surfaces_stderr(monkeypatch: pytest.MonkeyPatch) -> None:
    import subprocess

    def failing(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args=['x'], returncode=1, stdout='', stderr='boom: bad input')

    monkeypatch.setattr(subprocess, 'run', failing)
    with pytest.raises(build.ToolError, match='boom: bad input'):
        build.run(['x'])
