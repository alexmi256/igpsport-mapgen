"""Thin wrappers around the external tools: osmium, osmosis + mapsforge writer, java.

Nothing here is clever; the point is that a failing tool raises with its stderr
attached instead of silently producing an empty map.
"""

from __future__ import annotations

import subprocess
import urllib.request
from pathlib import Path

from .geocode import BBox
from .measure import TileLoad, parse_tilecounts

OSMOSIS_MAIN = 'org.openstreetmap.osmosis.core.Osmosis'


class ToolError(RuntimeError):
    """Raised when an external tool exits non-zero."""


def run(cmd: list[str], *, cwd: Path | None = None, timeout: int | None = None) -> str:
    """Run a command, returning stdout, raising ToolError with stderr on failure."""
    try:
        result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise ToolError(f'{cmd[0]}: not found on PATH') from exc
    if result.returncode != 0:
        tail = (result.stderr or result.stdout).strip()[-1200:]
        raise ToolError(f'{" ".join(cmd[:4])} failed ({result.returncode}):\n{tail}')
    return result.stdout


def zoom_conf(band: tuple[int, int, int, int]) -> str:
    """``13,13,13,14`` means: subfile 1 covers z13, subfile 2 covers z14.

    When both halves are the same interval, emit one interval rather than two
    identical ones. The placement probe needs a z14-only map, and a duplicate
    interval is rejected by the writer.
    """
    first, second, third, fourth = band
    if (first, second, third) == (fourth, fourth, fourth):
        return f'{first},{second},{third}'
    return f'{first},{second},{third},{fourth},{fourth},{fourth}'


def extract(source_pbf: Path, bbox: BBox, out_pbf: Path) -> None:
    """Clip a Geofabrik extract to the area, keeping complete ways and relations."""
    run(
        [
            'osmium',
            'extract',
            '-b',
            bbox.as_osmium(),
            '--strategy',
            'complete_ways',
            str(source_pbf),
            '-o',
            str(out_pbf),
            '--overwrite',
        ],
    )


def pbf_to_opl(pbf: Path, opl: Path) -> None:
    run(['osmium', 'cat', str(pbf), '-f', 'opl', '-o', str(opl), '--overwrite'])


def opl_to_pbf(opl: Path, pbf: Path) -> None:
    """Convert back; this is also the validation step for any OPL we wrote."""
    run(['osmium', 'cat', str(opl), '-f', 'pbf', '-o', str(pbf), '--overwrite'])


def write_map(
    *,
    pbf: Path,
    out_map: Path,
    bbox: BBox,
    profile: Path,
    band: tuple[int, int, int, int],
    classpath: str,
    threads: int = 4,
    heap: str = '4g',
) -> None:
    """Run the mapsforge writer through osmosis."""
    run(
        [
            'java',
            f'-Xmx{heap}',
            '-cp',
            classpath,
            OSMOSIS_MAIN,
            '--read-pbf',
            f'file={pbf}',
            '--mapfile-writer',
            f'file={out_map}',
            'type=ram',
            f'bbox={bbox.as_mapsforge()}',
            f'zoom-interval-conf={zoom_conf(band)}',
            f'threads={threads}',
            f'tag-conf-file={profile}',
        ],
        timeout=7200,
    )


def dump_tiles(map_path: Path, zoom: int, classpath: str, tool_dir: Path) -> list[TileLoad]:
    """Measure records and points per tile using the bundled DumpMap dumper.

    Both the classpath and the map path must be absolute: this runs with
    ``cwd=tool_dir``, so a relative ``tools/main.map`` would be looked up inside
    the tool directory and Java would report a missing class or a missing file.
    ``java_classpath`` resolves its parts, and the map is resolved here.
    """
    output = run(
        ['java', '-cp', classpath, 'DumpMap', 'tilecounts', str(map_path.resolve()), str(zoom), '1'],
        cwd=tool_dir,
    )
    return parse_tilecounts(output)


def java_classpath(
    writer_jar: Path,
    reader_jars: list[Path],
    tool_dir: Path,
    extra: list[str] | None = None,
) -> str:
    """Classpath for the writer, the reader and the locally compiled dumper.

    ``extra`` carries the osmosis ``lib/*`` entry: the mapsforge writer jar is an
    osmosis task, not a standalone program, so without osmosis on the classpath the
    run dies with "Could not find or load main class ...Osmosis" *after* the
    extract has been downloaded and prepared.
    """
    parts = [str(writer_jar.resolve()), *(str(jar.resolve()) for jar in reader_jars), str(tool_dir.resolve())]
    # ``extra`` entries may be globs (``lib/*``), which only the JVM expands, so they
    # are passed through as given.
    parts.extend(extra or [])
    return ':'.join(parts)


def compile_dumper(tool_dir: Path, classpath: str) -> None:
    """Compile DumpMap.java against the reader jars (CI does this once)."""
    run(['javac', '-cp', classpath, 'DumpMap.java'], cwd=tool_dir)


def download(url: str, dest: Path) -> Path:
    """Fetch a source extract, streaming to disk."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=120) as response, dest.open('wb') as handle:
        while chunk := response.read(1 << 20):
            handle.write(chunk)
    return dest


def source_last_modified(url: str) -> str | None:
    """Publication date of a ``-latest`` extract, or None when unavailable.

    Geofabrik rebuilds daily but not always with new data, so the workflow uses
    this to avoid publishing an identical map twice.
    """
    request = urllib.request.Request(url, method='HEAD')
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            value = response.headers.get('Last-Modified')
            return str(value) if value is not None else None
    except OSError:
        return None
