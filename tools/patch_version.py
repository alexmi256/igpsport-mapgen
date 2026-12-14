#!/usr/bin/env python3
"""Patch a probe map's header version to the vendor's 0x80000003 variant.

Only the four bytes at 0x18..0x1C change, which is what makes the H1 probe
conclusive: identical coordinates, different version flag.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from igpsport_mapgen.probe import header_version, patch_version


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('maps', nargs='+', type=Path)
    args = parser.parse_args(argv)
    for path in args.maps:
        data = path.read_bytes()
        before = header_version(data)
        path.write_bytes(patch_version(data))
        print(f'{path}: 0x{before & 0xFFFFFFFF:08x} -> 0x80000003')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
