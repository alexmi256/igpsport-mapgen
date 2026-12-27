#!/usr/bin/env python3
"""Print the mapsforge header fields a placement probe depends on.

    python tools/map_header.py work/probe/plain/CA....map work/probe/z14only/CA....map

Shows the version int (0x00000003 stock, 0x80000003 vendor) and the zoom
subfiles, without needing a JVM.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from igpsport_mapgen.probe_check import parse_map_header


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('maps', nargs='+', type=Path)
    args = parser.parse_args(argv)
    for path in args.maps:
        header = parse_map_header(path.read_bytes())
        subfiles = ', '.join(f'{item.label()} ({item.size} B)' for item in header.subfiles)
        print(
            f'{path}: version={header.version_label} tile={header.tile_size} '
            f'projection={header.projection} bbox={header.bbox.as_mapsforge()} subfiles=[{subfiles}]'
        )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
