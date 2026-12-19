#!/usr/bin/env python3
"""Pull just the device-tree blob out of a boot / vendor_boot image over HTTP ranges.

A full image is 100-200 MB; the DTB inside it is a couple of MB. On a slow link
the difference matters, so this reads the header first, computes where the DTB
lives, and downloads only that range.

Usage:
    python scripts/fetch-boot-dtb.py URL --out evidence/socrates.fdt
    python scripts/fetch-boot-dtb.py URL --out evidence/socrates.fdt --header-only

Handles:
  * boot image v0/v1/v2 — DTB appended after kernel+ramdisk+second, page aligned
  * vendor_boot v3/v4    — DTB after the vendor ramdisk, size in the v4 header
  * boot image v3/v4     — reports that the DTB is not here and names vendor_boot
"""
from __future__ import annotations

import argparse
import struct
import sys
import urllib.request
from pathlib import Path

BOOT_MAGIC = b'ANDROID!'
VENDOR_MAGIC = b'VNDRBOOT'
FDT_MAGIC = b'\xd0\x0d\xfe\xed'


def fetch_range(url: str, start: int, size: int) -> bytes:
    request = urllib.request.Request(url, headers={
        'Range': f'bytes={start}-{start + size - 1}',
        'User-Agent': 'unixnu-socrates/1.0',
    })
    with urllib.request.urlopen(request, timeout=180) as response:
        if response.status != 206:
            raise SystemExit(f'server ignored the range request (HTTP {response.status})')
        data = response.read()
    if len(data) != size:
        raise SystemExit(f'short read: asked {size} bytes, got {len(data)}')
    return data


def align(value: int, page: int) -> int:
    return (value + page - 1) // page * page


def parse_boot_v2(header: bytes) -> tuple[int, int, str]:
    (kernel_size, kernel_addr, ramdisk_size, ramdisk_addr,
     second_size, second_addr, tags_addr, page_size) = struct.unpack('>8I', header[8:40])
    dt_size = struct.unpack('>I', header[40:44])[0]
    info = (f'boot v0/v1/v2  kernel {kernel_size:,} B  ramdisk {ramdisk_size:,} B  '
            f'second {second_size:,} B  page {page_size}  dt_size {dt_size:,} B')
    if dt_size == 0 or dt_size > 64 * 1024 * 1024:
        raise SystemExit(info + '\nno DTB in this boot image; try vendor_boot.img')
    offset = align(kernel_size, page_size) + align(ramdisk_size, page_size) + align(second_size, page_size)
    return offset, dt_size, info


def parse_boot_v4(header: bytes) -> tuple[int, int, str]:
    (kernel_size, ramdisk_size, os_version, header_size,
     r0, r1, r2, r3, header_version) = struct.unpack('>9I', header[8:44])
    info = (f'boot v{header_version}  kernel {kernel_size:,} B  ramdisk {ramdisk_size:,} B  '
            f'header {header_size} B  os_version {os_version:#x}')
    raise SystemExit(info + '\nboot v3/v4 carries no DTB — the blob lives in vendor_boot.img')


def parse_vendor_boot(header: bytes) -> tuple[int, int, str]:
    header_version, page_size = struct.unpack('>2I', header[8:16])
    vendor_ramdisk_size = struct.unpack('>I', header[0x18:0x1C])[0]
    dtb_size = struct.unpack('>I', header[0x820:0x824])[0]
    dtb_addr = struct.unpack('>Q', header[0x824:0x82C])[0]
    ramdisk_table_size = struct.unpack('>I', header[0x82C:0x830])[0]
    table_entries = struct.unpack('>I', header[0x830:0x834])[0]
    bootconfig_size = struct.unpack('>I', header[0x838:0x83C])[0]
    info = (f'vendor_boot v{header_version}  page {page_size}  '
            f'vendor_ramdisk {vendor_ramdisk_size:,} B  dtb {dtb_size:,} B @ {dtb_addr:#x}  '
            f'table {ramdisk_table_size:,} B / {table_entries} entries  '
            f'bootconfig {bootconfig_size:,} B')
    if dtb_size == 0 or dtb_size > 64 * 1024 * 1024:
        raise SystemExit(info + '\nno DTB in this vendor_boot image')
    offset = align(0x800 + 0x3C, page_size) + align(vendor_ramdisk_size, page_size)
    # The header occupies the first page(s); every section starts page aligned.
    offset = align(page_size, page_size) + align(vendor_ramdisk_size, page_size)
    return offset, dtb_size, info


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--header-only', action='store_true')
    args = parser.parse_args()

    header = fetch_range(args.url, 0, 4096)
    magic = header[:8]
    if magic == BOOT_MAGIC:
        version = struct.unpack('>I', header[0x28:0x2C])[0]
        parser_fn = parse_boot_v4 if version >= 3 else parse_boot_v2
        offset, size, info = parser_fn(header)
    elif magic == VENDOR_MAGIC:
        offset, size, info = parse_vendor_boot(header)
    else:
        raise SystemExit(f'unrecognised image magic {magic!r}')

    print(info)
    print(f'dtb range: {offset:#x} + {size:,} B')
    if args.header_only:
        return 0

    blob = fetch_range(args.url, offset, size)
    if blob[:4] != FDT_MAGIC:
        # Some Qualcomm layouts put the DTB table (dt_table) here instead of a raw FDT.
        raise SystemExit(f'blob at {offset:#x} does not start with an FDT magic: {blob[:8]!r}')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(blob)
    print(f'wrote {args.out} ({len(blob):,} B)')

    count = blob.count(FDT_MAGIC)
    print(f'FDT magic occurrences: {count}')
    if count != 1:
        print('  note: several DTBs are packed here; make-dts.py takes the first. '
              'Confirm it is the socrates variant (qcom,board-id 0x10008).', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())