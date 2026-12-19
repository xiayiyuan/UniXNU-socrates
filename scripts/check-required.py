#!/usr/bin/env python3
"""List every unresolved board input, in the order the port needs them.

Usage:
    python scripts/check-required.py
    python scripts/check-required.py --quiet   # exit code only

Exit code 0 means no REQUIRED_ marker is left and board.toml has example = false.
Anything else is printed as the remaining work.
"""
from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = re.compile(r'REQUIRED_[A-Z0-9_]+')
SKIP_DIRS = {'refs', '.git', 'build', 'out', 'evidence'}
SKIP_FILES = {'scripts/check-required.py'}   # holds the marker names by definition

# Why each marker exists and what resolves it. Ordered by the phase that needs it.
GUIDANCE = {
    'REQUIRED_SOCRATES_UNIXNU_FIRST_LBA': 'P0  storage  — DTB-derived GPT dump (the shell user cannot read /proc/partitions)',
    'REQUIRED_SOCRATES_UNIXNU_LAST_LBA': 'P0  storage  — DTB-derived GPT dump',
    'REQUIRED_SOCRATES_MEMORY_WINDOW': 'P0  memory   — DTB from boot.img, then python scripts/make-dts.py',
    'REQUIRED_SOCRATES_COMPATIBLE': 'P0  board    — vendor device-tree overlay (resolved)',
    'REQUIRED_SOCRATES_BOARD_IDS': 'P0  board    — vendor device-tree overlay (resolved)',
    'REQUIRED_SOCRATES_WIFI_NODE': 'P5  network  — DTB wcn node (module set shows kiwi_v2)',
    'REQUIRED_SOCRATES_DATA_VOLUME_UUID': 'P1  storage  — any fresh UUID, unique to this board',
    'REQUIRED_SOCRATES_ARTWORK_SUBTYPE': 'P3  display  — 2436 while Phase 1 runs at 1080x2400; re-derive at 1440p',
    'REQUIRED_SOCRATES_TOUCH_SOURCE': 'P3  input    — Goodix GT9916S over qupv3_se4 SPI (measured, source not pinned)',
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args()

    hits: dict[str, list[str]] = {}
    for path in ROOT.rglob('*'):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if str(path.relative_to(ROOT)).replace('\\', '/') in SKIP_FILES:
            continue
        if path.suffix.lower() in {'.png', '.jpg', '.img', '.fd', '.dtb', '.fdt', '.zip', '.gz'}:
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except (UnicodeDecodeError, OSError):
            continue
        for marker in MARKER.findall(text):
            location = str(path.relative_to(ROOT)).replace('\\', '/')
            hits.setdefault(marker, [])
            if location not in hits[marker]:
                hits[marker].append(location)

    board = tomllib.load(open(ROOT / 'board.toml', 'rb'))
    example = board.get('board', {}).get('example', True)

    if not args.quiet:
        print(f'socrates skeleton check — {ROOT}')
        print()
        if not hits and not example:
            print('complete: no REQUIRED_ markers, example = false')
        else:
            if hits:
                print(f'{len(hits)} unresolved board input(s):')
                for marker in sorted(hits, key=lambda name: (GUIDANCE.get(name, 'zzz'), name)):
                    print(f'  {marker}')
                    print(f'      where   {", ".join(hits[marker])}')
                    print(f'      resolve {GUIDANCE.get(marker, "no guidance recorded; add one to this script")}')
            if example:
                print()
                print('board.toml still has example = true — set it to false only when every')
                print('marker above is replaced with measured evidence.')
        print()

    if hits or example:
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())