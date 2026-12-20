#!/usr/bin/env python3
"""Read a remote Android OTA payload without downloading the archive.

`payload.bin` is stored uncompressed inside the factory ZIP, so its manifest can be
read with a couple of range requests. That is enough to learn which partition
carries the device tree, how big it is, where its bytes live, and how they are
compressed — before committing to a download the link cannot afford.

Usage:
    python scripts/payload-partitions.py URL --zip-offset 4805
    python scripts/payload-partitions.py URL --zip-offset 4805 --list
    python scripts/payload-partitions.py URL --zip-offset 4805 --extract boot --out boot.img
    python scripts/payload-partitions.py URL --zip-offset 4805 --extract dtbo --out dtbo.img
"""
from __future__ import annotations

import argparse
import struct
import sys
import urllib.request
from pathlib import Path

LOCAL = b'PK\x03\x04'
CRAU = b'CrAU'


def fetch(url: str, start: int, size: int) -> bytes:
    request = urllib.request.Request(url, headers={
        'Range': f'bytes={start}-{start + size - 1}',
        'User-Agent': 'unixnu-socrates/1.0',
    })
    with urllib.request.urlopen(request, timeout=300) as response:
        if response.status != 206:
            raise SystemExit(f'range not honoured: HTTP {response.status}')
        return response.read()


def read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    shift = 0
    value = 0
    while True:
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7


def parse_fields(buf: bytes):
    """Yield (field_number, wire_type, value) for one protobuf message body."""
    pos = 0
    while pos < len(buf):
        key, pos = read_varint(buf, pos)
        field = key >> 3
        wire = key & 7
        if wire == 0:
            value, pos = read_varint(buf, pos)
        elif wire == 1:
            value = buf[pos:pos + 8]
            pos += 8
        elif wire == 2:
            length, pos = read_varint(buf, pos)
            value = buf[pos:pos + length]
            pos += length
        elif wire == 5:
            value = buf[pos:pos + 4]
            pos += 4
        else:
            raise SystemExit(f'unsupported wire type {wire}')
        yield field, wire, value


OP_TYPES = {0: 'REPLACE', 1: 'REPLACE_BZ', 2: 'MOVE', 3: 'BSDIFF',
            4: 'SOURCE_COPY', 5: 'SOURCE_BSDIFF', 6: 'ZERO', 7: 'DISCARD',
            8: 'REPLACE_XZ', 9: 'PUFFDIFF', 10: 'BROTLI_BSDIFF', 11: 'ZUCCHINI',
            12: 'LZ4DIFF_BSDIFF', 13: 'LZ4DIFF_PUFFDIFF'}


def parse_manifest(blob: bytes):
    partitions = []
    for field, wire, value in parse_fields(blob):
        if field == 13 and wire == 2:          # repeated PartitionUpdate partitions
            partitions.append(parse_partition(value))
    return partitions


def parse_partition(blob: bytes):
    name = None
    operations = []
    for field, wire, value in parse_fields(blob):
        if field == 1 and wire == 2:
            name = value.decode('utf-8', 'replace')
        elif field == 8 and wire == 2:
            operations.append(parse_operation(value))
    return {
        'name': name,
        'operations': operations,
        'data_bytes': sum(op.get('data_length', 0) for op in operations),
        'raw_bytes': sum(op.get('dst_length', 0) for op in operations),
    }


def parse_operation(blob: bytes):
    operation = {}
    for field, wire, value in parse_fields(blob):
        if field == 1 and wire == 0:
            operation['type'] = OP_TYPES.get(value, f'type{value}')
        elif field == 2 and wire == 0:
            operation['data_offset'] = value
        elif field == 3 and wire == 0:
            operation['data_length'] = value
        elif field == 6 and wire == 0:
            operation['dst_length'] = value
    return operation


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('--zip-offset', type=int, required=True,
                        help='local header offset of payload.bin inside the ZIP')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--extract', default=None, help='partition name to pull')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()

    header = fetch(args.url, args.zip_offset, 512)
    if header[:4] != LOCAL:
        raise SystemExit('not a ZIP local header at --zip-offset')
    name_len, extra_len = struct.unpack('<2H', header[26:30])
    data_start = args.zip_offset + 30 + name_len + extra_len
    print(f'payload.bin data starts at {data_start:,}')

    payload_header = fetch(args.url, data_start, 256)
    if payload_header[:4] != CRAU:
        raise SystemExit(f'not a CrAU payload: {payload_header[:4]!r}')
    version = struct.unpack('>Q', payload_header[4:12])[0]
    manifest_size = struct.unpack('>Q', payload_header[12:20])[0]
    manifest_start = data_start + 20
    if version >= 2:
        sig_size = struct.unpack('>I', payload_header[20:24])[0]
        manifest_start += 4
    else:
        sig_size = 0
    print(f'payload version {version}  manifest {manifest_size:,} B  metadata signature {sig_size:,} B')

    manifest = fetch(args.url, manifest_start, manifest_size)
    partitions = parse_manifest(manifest)
    blob_start = manifest_start + manifest_size + sig_size

    print(f'{len(partitions)} partitions, data begins at {blob_start:,}')
    for part in partitions:
        kinds = sorted({op.get('type', '?') for op in part['operations']})
        print(f"  {part['name']:<22} data {part['data_bytes']:>12,} B  raw {part['raw_bytes']:>12,} B  {','.join(kinds)}")

    if args.extract:
        target = next((p for p in partitions if p['name'] == args.extract), None)
        if target is None:
            raise SystemExit(f'no partition named {args.extract}')
        payload_offset = min(op.get('data_offset', 0) for op in target['operations'])
        payload_total = target['data_bytes']
        if payload_total == 0:
            raise SystemExit(f'{args.extract} has no data operations')
        print(f"downloading {target['name']}: {payload_total:,} B from {blob_start + payload_offset:,}")
        blob = fetch(args.url, blob_start + payload_offset, payload_total)

        kinds = {op.get('type') for op in target['operations']}
        ordered = sorted(target['operations'], key=lambda o: o.get('data_offset', 0))
        if kinds == {'REPLACE'}:
            data = blob
        else:
            import bz2
            import lzma
            chunks = []
            for op in ordered:
                start = op.get('data_offset', 0) - payload_offset
                length = op.get('data_length', 0)
                piece = blob[start:start + length]
                kind = op.get('type')
                if kind == 'REPLACE':
                    chunks.append(piece)
                elif kind == 'REPLACE_XZ':
                    chunks.append(lzma.decompress(piece))
                elif kind == 'REPLACE_BZ':
                    chunks.append(bz2.decompress(piece))
                elif kind == 'ZERO':
                    chunks.append(b'')
                else:
                    raise SystemExit(f'{target["name"]}: operation {kind} is not handled')
            data = b''.join(chunks)

        if not args.out:
            raise SystemExit('--out is required with --extract')
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(data)
        print(f'wrote {args.out} ({len(data):,} B)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())