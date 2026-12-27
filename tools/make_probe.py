#!/usr/bin/env python3
"""Write the placement probe's OSM source, README and truth table.

Run it from the repository root with the package installed (``just setup``):

    python tools/make_probe.py --outdir work/probe

The output is deliberately not a map. Building the three variants is the normal
osmium + osmosis + mapsforge path printed in the generated README, so the probe
cannot drift away from the pipeline it is testing.
"""

from __future__ import annotations

import argparse
import datetime
import json
from collections.abc import Sequence
from pathlib import Path

from igpsport_mapgen.probe import (
    build_ruler,
    build_street,
    expected_rows,
    osm_xml,
    probe_filename,
    readme,
    tile_for,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--outdir', type=Path, default=Path('work/probe'))
    parser.add_argument('--date', default=datetime.datetime.now(tz=datetime.UTC).strftime('%y%m%d'))
    parser.add_argument(
        '--lat', type=float, default=45.5019, help='a point inside the probe tile; generic downtown Montreal'
    )
    parser.add_argument(
        '--lon', type=float, default=-73.5674, help='a point inside the probe tile; generic downtown Montreal'
    )
    parser.add_argument('--zoom', type=int, default=14)
    parser.add_argument('--bearing', type=float, default=45.0)
    parser.add_argument('--length-m', type=float, default=1_200.0)
    parser.add_argument(
        '--street-file',
        type=Path,
        help='JSON list of [lat, lon] points: run the ruler along this street instead of a bearing',
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.street_file:
        points = [(float(lat), float(lon)) for lat, lon in json.loads(args.street_file.read_text(encoding='utf-8'))]
        tile = tile_for(points[0][0], points[0][1], args.zoom)
        probe = build_street(points, tile=tile)
    else:
        tile = tile_for(args.lat, args.lon, args.zoom)
        probe = build_ruler(tile, bearing=args.bearing, length_m=args.length_m)
    filename = probe_filename(args.date, probe)

    outdir: Path = args.outdir
    outdir.mkdir(parents=True, exist_ok=True)
    for variant in ('plain', 'vendorflag', 'z14only'):
        (outdir / variant).mkdir(exist_ok=True)

    (outdir / 'probe.osm').write_text(osm_xml(probe), encoding='utf-8')
    (outdir / 'README.md').write_text(readme(probe, args.date), encoding='utf-8')
    payload = {
        'filename': filename,
        'tile': {'zoom': tile.zoom, 'x': tile.x, 'y': tile.y},
        'bearing_deg': probe.bearing_deg,
        'length_m': probe.length_m,
        'origin': {'lat': probe.origin.lat, 'lon': probe.origin.lon},
        'vertices': [{'distance_m': point.distance_m, 'lat': point.lat, 'lon': point.lon} for point in probe.vertices],
        'pois': expected_rows(probe),
    }
    (outdir / 'expected.json').write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    print(f'wrote {outdir}/probe.osm, README.md and expected.json')
    print(f'device filename: {filename}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
