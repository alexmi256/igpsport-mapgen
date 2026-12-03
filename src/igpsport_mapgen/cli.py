"""Command line entry point: ``igpsport-mapgen``."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from .areas import ConfigError, discover_areas, find_area
from .build import ToolError, compile_dumper, download, java_classpath, source_last_modified
from .pipeline import BudgetError, build_area
from .release import parse_last_modified, release_tag

DEFAULT_AREAS = Path('areas')
DEFAULT_TOOLS = Path('tools')


def _date_from_last_modified(value: str | None) -> str:
    """Turn an HTTP Last-Modified header into the YYMMDD the filename wants."""
    if value:
        for fmt in ('%a, %d %b %Y %H:%M:%S %Z', '%a, %d %b %Y %H:%M:%S GMT'):
            try:
                return dt.datetime.strptime(value, fmt).strftime('%y%m%d')
            except ValueError:
                continue
    return dt.datetime.now(tz=dt.UTC).strftime('%y%m%d')


def cmd_areas(args: argparse.Namespace) -> int:
    for area in discover_areas(Path(args.areas)):
        print(f'{area.name:20s} {area.country}  {area.bbox.as_mapsforge()}')
        print(f'{"":20s} -> {area.filename("YYMMDD")} (overview {area.filename("YYMMDD", overview=True)})')
        if area.description:
            print(f'{"":20s} {area.description}')
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    """Emit the JSON list the CI matrix needs, plus the release tag per area."""
    names = [area.name for area in discover_areas(Path(args.areas))]
    if args.area and args.area != 'all':
        names = [name for name in names if name == args.area]
        if not names:
            print(f'no area named {args.area!r}', file=sys.stderr)
            return 2
    print(json.dumps(names))
    return 0


def cmd_source_url(args: argparse.Namespace) -> int:
    """Print one area's source extract URL (used by the workflow)."""
    print(find_area(Path(args.areas), args.area).source_url)
    return 0


def cmd_release_date(args: argparse.Namespace) -> int:
    """Print YYMMDD for a source extract, and the release tag for an area."""
    date = parse_last_modified(source_last_modified(args.url))
    if args.tag_for:
        print(f'{date} {release_tag(args.tag_for, date)}')
    else:
        print(date)
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    areas_dir = Path(args.areas)
    area = find_area(areas_dir, args.area) if args.area else discover_areas(areas_dir)[0]

    source = Path(args.source) if args.source else None
    if source is None or not source.exists():
        target = Path(args.workdir) / 'source.osm.pbf'
        if not target.exists():
            print(f'downloading {area.source_url}', file=sys.stderr)
            download(area.source_url, target)
        source = target

    date = args.date or _date_from_last_modified(source_last_modified(area.source_url))

    tool_dir = Path(args.tool_dir)
    classpath = java_classpath(
        Path(args.writer_jar),
        [Path(jar) for jar in args.reader_jar],
        tool_dir,
        extra=args.osmosis_lib,
    )
    if args.compile_dumper:
        compile_dumper(tool_dir, classpath)

    result = build_area(
        area,
        source_pbf=source,
        workdir=Path(args.workdir),
        outdir=Path(args.outdir),
        date=date,
        classpath=classpath,
        tool_dir=tool_dir,
        threads=args.threads,
        heap=args.heap,
        budget=args.budget,
        thin_enabled=not args.no_thin,
        allow_over_budget=args.allow_over_budget,
    )
    print(result.summary())
    if args.report:
        Path(args.report).write_text(
            json.dumps(
                {
                    'area': area.name,
                    'date': date,
                    'map': str(result.map_path),
                    'overview': str(result.overview_path) if result.overview_path else None,
                    'tiles': len(result.tiles),
                    'worst_score': round(result.worst_score, 1),
                    'tiles_over_target': result.tiles_over_budget,
                    'tiles_over_device_limit': result.tiles_over_limit,
                    'dropped_ways': result.dropped_ways,
                    'bytes': result.map_path.stat().st_size,
                },
                indent=2,
            ),
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='igpsport-mapgen', description=__doc__)
    parser.add_argument('--areas', default=str(DEFAULT_AREAS), help='directory of area TOML files')
    sub = parser.add_subparsers(dest='command', required=True)

    areas_cmd = sub.add_parser('areas', help='list the areas this project can build')
    areas_cmd.set_defaults(func=cmd_areas)

    plan_cmd = sub.add_parser('plan', help='JSON area list for a CI matrix')
    plan_cmd.add_argument('--area', default='all')
    plan_cmd.set_defaults(func=cmd_plan)

    url_cmd = sub.add_parser('source-url', help='print an area source extract URL')
    url_cmd.add_argument('--area', required=True)
    url_cmd.set_defaults(func=cmd_source_url)

    date_cmd = sub.add_parser('release-date', help='source date, and the release tag to use')
    date_cmd.add_argument('--url', required=True)
    date_cmd.add_argument('--tag-for', help='area name, to also print its release tag')
    date_cmd.set_defaults(func=cmd_release_date)

    build_cmd = sub.add_parser('build', help='build one area')
    build_cmd.add_argument('--area', help='area name (default: the first file)')
    build_cmd.add_argument('--source', help='local .osm.pbf (downloaded when absent)')
    build_cmd.add_argument('--workdir', default='work')
    build_cmd.add_argument('--outdir', default='dist')
    build_cmd.add_argument('--date', help='YYMMDD for the filename (default: source date)')
    build_cmd.add_argument('--threads', type=int, default=4)
    build_cmd.add_argument('--heap', default='4g')
    build_cmd.add_argument('--budget', type=float, help='per-tile weighted score limit')
    build_cmd.add_argument('--no-thin', action='store_true', help='skip the per-tile budget pass')
    build_cmd.add_argument(
        '--allow-over-budget',
        action='store_true',
        help='publish even when a tile is past the measured device limit',
    )
    build_cmd.add_argument('--writer-jar', required=True)
    build_cmd.add_argument('--reader-jar', action='append', required=True)
    build_cmd.add_argument('--tool-dir', default=str(DEFAULT_TOOLS))
    build_cmd.add_argument(
        '--osmosis-lib',
        action='append',
        default=[],
        help='osmosis lib directory or jar; repeatable (the writer is an osmosis task)',
    )
    build_cmd.add_argument('--compile-dumper', action='store_true')
    build_cmd.add_argument('--report', help='write a JSON summary here')
    build_cmd.set_defaults(func=cmd_build)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ConfigError, ToolError, BudgetError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
