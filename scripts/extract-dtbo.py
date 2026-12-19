#!/usr/bin/env python3
"""Unpack a Qualcomm dtbo.img and report which DTB belongs to which board.

dtbo.img is a DT table: a header, one fixed-size entry per DTB, then the DTBs in
page-aligned chunks. On Qualcomm devices the packed blobs are the full per-variant
device trees, not just overlays, which is why this is the place the socrates base
tree can be recovered from when boot.img carries none.

Usage:
    python scripts/extract-dtbo.py evidence/dtbo.img --list
    python scripts/extract-dtbo.py evidence/dtbo.img --extract evidence/dtbos --board-id 0x10008

Only the datablob source and the entry metadata are read; nothing is written
outside the directory given to --extract.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

DT_TABLE_MAGIC = 0xD7B7AB1E
FDT_MAGIC = b'\xd0\x0d\xfe\xed'

FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9


def parse_fdt_header(blob: bytes) -> dict:
    """Return model / compatible / msm-id / board-id without building a tree."""
    (magic, total, off_struct, off_strings) = struct.unpack('>4I', blob[:16])
    if magic != 0xD00DFEED:
        return {}
    strings = blob[off_strings:]
    wanted = {b'model', b'compatible', b'qcom,msm-id', b'qcom,board-id', b'qcom,pmic-id'}
    found: dict[str, bytes] = {}
    pos = off_struct
    depth_path: list[str] = []
    while pos < total:
        (token,) = struct.unpack('>I', blob[pos:pos + 4])
        pos += 4
        if token == FDT_BEGIN_NODE:
            end = blob.index(b'\0', pos)
            depth_path.append(blob[pos:end].decode('utf-8', 'replace'))
            pos = (end + 1 + 3) & ~3
        elif token == FDT_END_NODE:
            if depth_path:
                depth_path.pop()
        elif token == FDT_PROP:
            length, nameoff = struct.unpack('>2I', blob[pos:pos + 8])
            pos += 8
            name_end = strings.index(b'\0', nameoff)
            name = strings[nameoff:name_end]
            value = blob[pos:pos + length]
            pos = (pos + length + 3) & ~3
            if len(depth_path) == 1 and name in wanted:
                found[name] = value
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            break
        else:
            break

    def u32s(name: str) -> list[int]:
        raw = found.get(name) or b''
        return list(struct.unpack(f'>{len(raw)//4}I', raw[:len(raw) // 4 * 4]))

    result = {
        'model': (found.get('model') or b'').rstrip(b'\0').decode('utf-8', 'replace'),
        'compatible': [part.decode('utf-8', 'replace')
                       for part in (found.get('compatible') or b'').split(b'\0') if part],
        'msm_id': [f'0x{v:x}' for v in u32s('qcom,msm-id')],
        'board_id': [f'0x{v:x}' for v in u32s('qcom,board-id')],
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dtbo', type=Path)
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--extract', type=Path)
    parser.add_argument('--board-id', default=None,
                        help='only extract the DTB whose qcom,board-id contains this value')
    parser.add_argument('--json', type=Path)
    args = parser.parse_args()

    blob = args.dtbo.read_bytes()
    (magic, total_size, header_size, entry_size, entry_count,
     entries_offset, page_size, version) = struct.unpack('>8I', blob[:32])
    if magic != DT_TABLE_MAGIC:
        raise SystemExit(f'not a dtbo image: magic {magic:#x}')
    print(f'total {total_size:,} B  header {header_size}  entry {entry_size}  '
          f'count {entry_count}  offset {entries_offset}  page {page_size}  version {version}')

    report = []
    for index in range(entry_count):
        base = entries_offset + index * entry_size
        dt_size, dt_offset, dt_id, dt_rev = struct.unpack('>4I', blob[base:base + 16])
        custom = struct.unpack('>4I', blob[base + 16:base + 32])
        if dt_offset + dt_size > len(blob):
            print(f'  [{index}] entry points outside the image, skipped')
            continue
        chunk = blob[dt_offset:dt_offset + dt_size]
        info = parse_fdt_header(chunk) if chunk[:4] == FDT_MAGIC else {}
        record = {
            'index': index, 'id': dt_id, 'rev': dt_rev, 'size': dt_size,
            'offset': dt_offset, 'custom': list(custom), **info,
        }
        report.append(record)
        print(f"  [{index:2d}] id={dt_id:#x} off={dt_offset:#08x} size={dt_size:>9,}  "
              f"{info.get('model', '?')[:44]:44s} board-id={' '.join(info.get('board_id', []))}")

        if args.extract and chunk[:4] == FDT_MAGIC:
            if args.board_id:
                wanted = int(args.board_id, 0)
                ids = [int(v, 16) for v in info.get('board_id', [])]
                if wanted not in ids:
                    continue
            args.extract.mkdir(parents=True, exist_ok=True)
            target = args.extract / f'dtb-{index:02d}-id{dt_id:x}.fdt'
            target.write_bytes(chunk)
            print(f'        -> {target}')

    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + '\n')
        print(f'wrote {args.json}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())