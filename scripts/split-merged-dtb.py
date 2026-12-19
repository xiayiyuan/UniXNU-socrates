#!/usr/bin/env python3
"""Split a Qualcomm merged DTB blob into its per-variant device trees.

A Qualcomm boot chain packs one FDT image per board variant back to back in a
single blob (this is what "merge DTBs" means in the device BoardConfig). Picking
the wrong one boots with another phone's memory map, so this lists every FDT with
its model and qcom,board-id and can copy out one of them.

Usage:
    python scripts/split-merged-dtb.py evidence/merged.fdt --list
    python scripts/split-merged-dtb.py evidence/merged.fdt --board-id 0x10008 --out evidence/socrates.fdt
"""
from __future__ import annotations

import argparse
import struct
from pathlib import Path

FDT_MAGIC = b'\xd0\x0d\xfe\xed'
FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9


def root_props(blob: bytes) -> dict[str, bytes]:
    (magic, total, off_struct, off_strings) = struct.unpack('>4I', blob[:16])
    if magic != 0xD00DFEED:
        return {}
    strings = blob[off_strings:]
    out: dict[str, bytes] = {}
    pos = off_struct
    depth = 0
    while pos < total:
        (token,) = struct.unpack('>I', blob[pos:pos + 4])
        pos += 4
        if token == FDT_BEGIN_NODE:
            end = blob.index(b'\0', pos)
            pos = (end + 1 + 3) & ~3
            depth += 1
        elif token == FDT_END_NODE:
            depth -= 1
        elif token == FDT_PROP:
            length, nameoff = struct.unpack('>2I', blob[pos:pos + 8])
            pos += 8
            name_end = strings.index(b'\0', nameoff)
            name = strings[nameoff:name_end].decode('utf-8', 'replace')
            if depth == 1:
                out[name] = blob[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            break
        else:
            break
    return out


def describe(blob: bytes) -> dict:
    props = root_props(blob)

    def text(name: str) -> str:
        return (props.get(name) or b'').rstrip(b'\0').decode('utf-8', 'replace')

    def words(name: str) -> list[int]:
        raw = props.get(name) or b''
        return list(struct.unpack(f'>{len(raw)//4}I', raw[:len(raw) // 4 * 4]))

    return {
        'model': text('model'),
        'compatible': [p.decode('utf-8', 'replace') for p in (props.get('compatible') or b'').split(b'\0') if p],
        'msm_id': words('qcom,msm-id'),
        'board_id': words('qcom,board-id'),
        'pmic_id': words('qcom,pmic-id'),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blob', type=Path)
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--board-id', default=None, help='e.g. 0x10008')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()

    data = args.blob.read_bytes()
    offsets = []
    start = 0
    while True:
        found = data.find(FDT_MAGIC, start)
        if found < 0:
            break
        size = struct.unpack('>I', data[found + 4:found + 8])[0]
        if 256 <= size <= len(data) - found:
            offsets.append((found, size))
            start = found + ((size + 3) & ~3)
        else:
            start = found + 4

    print(f'{len(offsets)} device tree(s) in {args.blob.name} ({len(data):,} B)')
    chosen = None
    wanted = int(args.board_id, 0) if args.board_id else None
    for index, (offset, size) in enumerate(offsets):
        info = describe(data[offset:offset + size])
        ids = ' '.join(f'0x{v:x}' for v in info['board_id']) or '-'
        msm = ' '.join(f'0x{v:x}' for v in info['msm_id']) or '-'
        mark = ''
        if wanted is not None and wanted in info['board_id']:
            mark = '   <-- selected'
            chosen = (offset, size, info)
        print(f'  [{index:2d}] @{offset:#09x} {size:>9,} B  board-id {ids:<28} msm-id {msm:<34} '
              f'{info["model"][:40]}{mark}')

    if args.out:
        if chosen is None:
            raise SystemExit('no device tree matched --board-id')
        args.out.parent.mkdir(parents=True, exist_ok=True)
        offset, size, info = chosen
        args.out.write_bytes(data[offset:offset + size])
        print(f'wrote {args.out} ({size:,} B, {info["model"]})')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())