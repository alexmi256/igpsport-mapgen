#!/usr/bin/env python3
"""Compare a built probe map's decoded POIs with its truth table.

    java -cp "$READER_CLASSPATH" CoordDump plain/CA....map 14 4843 5859 > dump.txt
    python tools/check_probe.py --expected work/probe/expected.json --dump dump.txt

This is the offline regression check: it proves the file stores the coordinates
we intended. It does not prove where the firmware draws them; only the device
can answer that.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from igpsport_mapgen.probe_check import compare_pois, parse_coord_dump, parse_expected, summarize


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected', type=Path, required=True)
    parser.add_argument('--dump', type=Path, required=True)
    parser.add_argument('--tile-x', type=int, required=True)
    parser.add_argument('--tile-y', type=int, required=True)
    parser.add_argument('--tolerance-m', type=float, default=1.0)
    args = parser.parse_args(argv)

    payload = json.loads(args.expected.read_text(encoding='utf-8'))
    expected = parse_expected(payload)
    tiles = parse_coord_dump(args.dump.read_text(encoding='utf-8'))
    tile = next((item for item in tiles if item.x == args.tile_x and item.y == args.tile_y), None)
    if tile is None:
        print(f'tile {args.tile_x},{args.tile_y} not present in dump')
        return 1

    offsets = compare_pois(tile, expected)
    stats = summarize(offsets)
    for offset in offsets:
        print(
            f'{offset.label:>7}: east {offset.east_m:+.3f} m  north {offset.north_m:+.3f} m  '
            f'error {offset.distance_m:.3f} m'
        )
    print(f'POIs {int(stats["count"])}  mean {stats["mean_m"]:.3f} m  worst {stats["worst_m"]:.3f} m')
    return 0 if stats['worst_m'] <= args.tolerance_m else 1


if __name__ == '__main__':
    raise SystemExit(main())
