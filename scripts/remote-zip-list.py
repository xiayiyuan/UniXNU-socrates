#!/usr/bin/env python3
"""List a remote ZIP's members without downloading the archive.

The Xiaomi factory package is 7 GB on a link that delivers ~67 KB/s. The central
directory sits in the last few hundred kilobytes, so one range request is enough
to learn what the archive holds, which member carries the device tree, and what
range that member occupies.

Usage:
    python scripts/remote-zip-list.py URL
    python scripts/remote-zip-list.py URL --grep dtb
"""
from __future__ import annotations

import argparse
import struct
import sys
import urllib.request

EOCD = b'PK\x05\x06'
CDIR = b'PK\x01\x02'
LOCAL = b'PK\x03\x04'


def fetch(url: str, start: int, size: int) -> bytes:
    request = urllib.request.Request(url, headers={
        'Range': f'bytes={start}-{start + size - 1}',
        'User-Agent': 'unixnu-socrates/1.0',
    })
    with urllib.request.urlopen(request, timeout=180) as response:
        if response.status != 206:
            raise SystemExit(f'range not honoured: HTTP {response.status}')
        return response.read()


def head_size(url: str) -> int:
    request = urllib.request.Request(url, method='HEAD', headers={'User-Agent': 'unixnu-socrates/1.0'})
    with urllib.request.urlopen(request, timeout=60) as response:
        return int(response.headers['Content-Length'])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('--tail', type=int, default=2 << 20, help='bytes of the tail to read')
    parser.add_argument('--grep', default=None, help='only show members whose name matches')
    args = parser.parse_args()

    total = head_size(args.url)
    print(f'archive: {total:,} bytes ({total / 1e9:.2f} GB)')

    tail = min(args.tail, total)
    blob = fetch(args.url, total - tail, tail)
    base = total - tail

    index = blob.rfind(EOCD)
    if index < 0:
        raise SystemExit('no EOCD found in the tail; the archive may use ZIP64 with a huge comment')
    (_, disk, cd_disk, disk_entries, entry_count,
     cd_size, cd_offset, comment_len) = struct.unpack('<4sHHHHIIH', blob[index:index + 22])

    # ZIP64: the 32-bit fields are 0xFFFFFFFF and the real values live in a
    # separate record pointed at by a locator just before the EOCD.
    if cd_offset == 0xFFFFFFFF or entry_count == 0xFFFF:
        locator_at = blob.rfind(b'PK\x06\x07', max(0, index - 64), index)
        if locator_at < 0:
            raise SystemExit('ZIP64 locator not found near the EOCD')
        (_, z_disk, z_offset, z_disks) = struct.unpack('<4sIQI', blob[locator_at:locator_at + 20])
        print(f'ZIP64: record at {z_offset:,}')
        z = fetch(args.url, z_offset, 56)
        (_, rec_size, _vm, _vn, _disk, _cddisk, _entries_disk,
         entry_count, cd_size, cd_offset) = struct.unpack('<4sQ2H2I4Q', z[:56])
        print(f'ZIP64 resolved: {entry_count} entries, central directory {cd_size:,} B at {cd_offset:,}')
    print(f'entries: {entry_count}  central directory: {cd_size:,} B at {cd_offset:,}')

    if cd_offset < base:
        cd_blob = fetch(args.url, cd_offset, cd_size)
    else:
        cd_blob = blob[cd_offset - base:cd_offset - base + cd_size]

    pos = 0
    matches = 0
    for _ in range(entry_count):
        if cd_blob[pos:pos + 4] != CDIR:
            break
        fields = struct.unpack('<4s6H3I5H2I', cd_blob[pos:pos + 46])
        (_, _ver_made, _ver_need, flags, method, _mtime, _mdate,
         _crc, comp_size, raw_size, name_len, extra_len, comment_len2,
         _disk_start, _int_attr, _ext_attr, local_offset) = fields
        name = cd_blob[pos + 46:pos + 46 + name_len].decode('utf-8', 'replace')
        pos += 46 + name_len + extra_len + comment_len2
        if flags & 0x1:
            note = 'encrypted'
        elif method == 0:
            note = 'stored'
        elif method == 8:
            note = 'deflate'
        else:
            note = f'method {method}'
        if args.grep and args.grep.lower() not in name.lower():
            continue
        matches += 1
        print(f'  {name:<48} {raw_size:>12,} B  {note:<10} @ {local_offset:,}')
    print(f'{matches} member(s) shown of {entry_count}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())