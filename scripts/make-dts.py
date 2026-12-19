#!/usr/bin/env python3
"""Turn a captured device tree into the board-specific parts of dts/socrates.dts.

Usage:
    python scripts/make-dts.py evidence/socrates.fdt
    python scripts/make-dts.py evidence/socrates.fdt --selftest

Produces:
    dts/socrates-reserved.dtsi        reserved-memory block, included by socrates.dts
    evidence/memory-window.json       free runs, the chosen XNU window, and margins

The XNU handoff window must be one contiguous interval of DRAM that touches no
reserved region, at most 8 GiB (DarwinWindowSizeValid), and 16 KiB aligned.
An interval that overlaps firmware reservations resets the device with no panic,
so this script derives the window from the same FDT the bootloader hands over.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE, FDT_END_NODE, FDT_PROP, FDT_NOP, FDT_END = 1, 2, 3, 4, 9

WINDOW_CAP = 8 * 1024 ** 3          # DarwinWindowSizeValid
WINDOW_ALIGN = 0x4000               # 16 KiB, same offset fuxi uses above its bank base
WINDOW_MIN = 4 * 1024 ** 3          # below this the userspace is not worth booting
RESERVE_MARGIN = 0x200000           # keep 2 MiB clear of the next reservation


class Node:
    __slots__ = ('name', 'props', 'children')

    def __init__(self, name: str) -> None:
        self.name = name
        self.props: dict[str, bytes] = {}
        self.children: list[Node] = []

    def child(self, name: str) -> 'Node | None':
        for node in self.children:
            if node.name == name or node.name.split('@')[0] == name:
                return node
        return None

    def u32(self, name: str, default=None):
        raw = self.props.get(name)
        if raw is None or len(raw) < 4:
            return default
        return struct.unpack(f'>{len(raw)//4}I', raw[:len(raw) // 4 * 4])[0]

    def u32s(self, name: str) -> list[int]:
        raw = self.props.get(name) or b''
        return list(struct.unpack(f'>{len(raw)//4}I', raw[:len(raw) // 4 * 4]))

    def string(self, name: str) -> str | None:
        raw = self.props.get(name)
        if raw is None:
            return None
        return raw.rstrip(b'\0').decode('utf-8', 'replace')

    def strings(self, name: str) -> list[str]:
        raw = self.props.get(name) or b''
        return [part.decode('utf-8', 'replace') for part in raw.split(b'\0') if part]

    def walk(self):
        yield self
        for node in self.children:
            yield from node.walk()


def parse_fdt(blob: bytes) -> Node:
    (magic, total, off_struct, off_strings) = struct.unpack('>4I', blob[:16])
    if magic != FDT_MAGIC:
        raise SystemExit('not a flattened device tree (bad magic)')
    if total > len(blob):
        raise SystemExit(f'truncated FDT: header says {total} bytes, file has {len(blob)}')
    strings = blob[off_strings:]
    pos = off_struct
    stack = [Node('')]
    while pos < total:
        (token,) = struct.unpack('>I', blob[pos:pos + 4])
        pos += 4
        if token == FDT_BEGIN_NODE:
            end = blob.index(b'\0', pos)
            name = blob[pos:end].decode('utf-8', 'replace')
            node = Node(name)
            stack[-1].children.append(node)
            stack.append(node)
            pos = (end + 1 + 3) & ~3
        elif token == FDT_END_NODE:
            if len(stack) == 1:
                raise SystemExit('unbalanced FDT_END_NODE')
            stack.pop()
        elif token == FDT_PROP:
            length, nameoff = struct.unpack('>2I', blob[pos:pos + 8])
            pos += 8
            name_end = strings.index(b'\0', nameoff)
            name = strings[nameoff:name_end].decode('utf-8', 'replace')
            stack[-1].props[name] = blob[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == FDT_NOP:
            continue
        elif token == FDT_END:
            break
        else:
            raise SystemExit(f'unknown FDT token 0x{token:x} at 0x{pos - 4:x}')
    return stack[0].children[0]


def read_reg(node: Node, address_cells: int, size_cells: int) -> list[tuple[int, int]]:
    raw = node.props.get('reg') or b''
    words = len(raw) // 4
    stride = address_cells + size_cells
    if stride == 0 or words < stride:
        return []
    values = struct.unpack(f'>{words}I', raw[:words * 4])
    ranges = []
    for index in range(0, words - stride + 1, stride):
        address = 0
        for word in values[index:index + address_cells]:
            address = (address << 32) | word
        size = 0
        for word in values[index + address_cells:index + stride]:
            size = (size << 32) | word
        if size:
            ranges.append((address, size))
    return ranges


def subtract(ranges, holes):
    """ranges minus holes, both lists of (start, size)."""
    result = []
    for start, size in ranges:
        end = start + size
        pieces = [(start, end)]
        for hole_start, hole_size in holes:
            hole_end = hole_start + hole_size
            next_pieces = []
            for piece_start, piece_end in pieces:
                if hole_end <= piece_start or hole_start >= piece_end:
                    next_pieces.append((piece_start, piece_end))
                    continue
                if piece_start < hole_start:
                    next_pieces.append((piece_start, hole_start))
                if hole_end < piece_end:
                    next_pieces.append((hole_end, piece_end))
            pieces = next_pieces
        result.extend((piece_start, piece_end - piece_start) for piece_start, piece_end in pieces)
    return result


def choose_window(free_runs):
    best = None
    for start, size in free_runs:
        aligned = (start + WINDOW_ALIGN - 1) & ~(WINDOW_ALIGN - 1)
        usable = size - (aligned - start) - RESERVE_MARGIN
        window = min(WINDOW_CAP, usable) & ~(WINDOW_ALIGN - 1)
        if window <= 0:
            continue
        candidate = {'base': aligned, 'size': window,
                     'tail_margin': size - (aligned - start) - window}
        if best is None or candidate['size'] > best['size']:
            best = candidate
    return best


def render_reserved(root: Node, address_cells: int, size_cells: int) -> str:
    lines = [
        '// Generated by scripts/make-dts.py. Do not edit: regenerate from the captured FDT.',
        '/ {',
        '    reserved-memory {',
        f'        #address-cells = <{address_cells}>;',
        f'        #size-cells = <{size_cells}>;',
        '        ranges;',
        '',
    ]
    reserved = root.child('reserved-memory')
    if reserved is None:
        lines.append('        // The captured FDT carries no /reserved-memory node.')
    else:
        for node in reserved.children:
            ranges = read_reg(node, address_cells, size_cells)
            props = []
            if 'no-map' in node.props:
                props.append('            no-map;')
            if 'reusable' in node.props:
                props.append('            reusable;')
            if not ranges:
                if props:
                    lines.append(f'        // {node.name}: declared without a usable reg extent')
                continue
            for start, size in ranges:
                lines.append(f'        {node.name} {{')
                lines.extend(props)
                lines.append(f'            reg = <0x{start >> 32:x} 0x{start & 0xffffffff:x} '
                             f'0x{size >> 32:x} 0x{size & 0xffffffff:x}>;')
                lines.append('        };')
    lines += ['    };', '};', '']
    return '\n'.join(lines)


def analyse(path: Path, device_root: Path) -> int:
    blob = path.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    root = parse_fdt(blob)

    address_cells = root.u32('#address-cells', 2)
    size_cells = root.u32('#size-cells', 2)

    memory = []
    for node in root.children:
        if node.name.startswith('memory'):
            memory.extend(read_reg(node, address_cells, size_cells))
    memory = sorted(set(memory))

    reserved_root = root.child('reserved-memory')
    reserved = []
    if reserved_root is not None:
        for node in reserved_root.children:
            reserved.extend(read_reg(node, address_cells, size_cells))
    reserved = sorted(set(reserved))

    free_runs = sorted(subtract(memory, reserved), key=lambda run: run[1], reverse=True)
    window = choose_window(free_runs)

    report = {
        'source': str(path),
        'sha256': digest,
        'model': root.string('model'),
        'compatible': root.strings('compatible'),
        'msm_id': [hex(value) for value in root.u32s('qcom,msm-id')],
        'board_id': [hex(value) for value in root.u32s('qcom,board-id')],
        'address_cells': address_cells,
        'size_cells': size_cells,
        'memory': [{'base': hex(start), 'size': hex(size), 'mib': size // 1024 ** 2}
                   for start, size in memory],
        'reserved_count': len(reserved),
        'free_runs': [{'base': hex(start), 'size': hex(size), 'mib': size // 1024 ** 2}
                      for start, size in free_runs[:8]],
        'window': None if window is None else {
            'base': hex(window['base']), 'size': hex(window['size']),
            'mib': window['size'] // 1024 ** 2, 'tail_margin_mib': window['tail_margin'] // 1024 ** 2},
    }

    out_dir = device_root / 'evidence'
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / 'memory-window.json').write_text(json.dumps(report, indent=2) + '\n')

    reserved_dtsi = device_root / 'dts' / 'socrates-reserved.dtsi'
    reserved_dtsi.write_text(render_reserved(root, address_cells, size_cells))

    print(f'model            {report["model"]}')
    print(f'compatible       {", ".join(report["compatible"])}')
    print(f'msm-id           {" ".join(report["msm_id"])}')
    print(f'board-id         {" ".join(report["board_id"])}')
    print(f'memory banks     {len(memory)}')
    for bank in report['memory']:
        print(f'  {bank["base"]:>12}  {bank["mib"]:>6} MiB')
    print(f'reservations     {len(reserved)}')
    print('free runs (top)  ')
    for run in report['free_runs']:
        print(f'  {run["base"]:>12}  {run["mib"]:>6} MiB')
    if window is None:
        print('window           NONE: no free run is large enough', file=sys.stderr)
        return 1
    print(f'window           base {window["base"]:#x} size {window["size"]:#x} '
          f'({window["size"] // 1024 ** 2} MiB), tail margin {window["tail_margin"] // 1024 ** 2} MiB')
    if window['size'] < WINDOW_MIN:
        print(f'warning: window is smaller than {WINDOW_MIN // 1024 ** 3} GiB', file=sys.stderr)
    print(f'wrote {reserved_dtsi}')
    print(f'wrote {out_dir / "memory-window.json"}')
    print()
    print('Next: set this window in dts/socrates.dts memory@80000000 as')
    print(f'    reg = <0x{window["base"] >> 32:x} 0x{window["base"] & 0xffffffff:x} '
          f'0x{window["size"] >> 32:x} 0x{window["size"] & 0xffffffff:x}>;')
    return 0


def selftest() -> int:
    """Build a synthetic FDT and check the parse, the subtraction and the window choice."""
    def begin(name: str) -> bytes:
        raw = name.encode() + b'\0'
        return struct.pack('>I', FDT_BEGIN_NODE) + raw + b'\0' * (-len(raw) % 4)

    def end() -> bytes:
        return struct.pack('>I', FDT_END_NODE)

    def prop(name: str, value: bytes) -> bytes:
        nameoff = strings.index(name.encode() + b'\0')
        return (struct.pack('>3I', FDT_PROP, len(value), nameoff) + value
                + b'\0' * (-len(value) % 4))

    names = ['#address-cells', '#size-cells', 'model', 'compatible', 'reg', 'no-map',
             'device_type', 'ranges']
    strings = b''.join(name.encode() + b'\0' for name in names)

    structure = b''
    structure += begin('')
    structure += prop('#address-cells', struct.pack('>I', 2))
    structure += prop('#size-cells', struct.pack('>I', 2))
    structure += prop('model', b'Redmi K60 Pro\0')
    structure += prop('compatible', b'xiaomi,socrates\0qcom,sm8550\0')
    structure += begin('memory@80000000')
    structure += prop('device_type', b'memory\0')
    structure += prop('reg', struct.pack('>4I', 0x0, 0x80000000, 0x0, 0x70000000))
    structure += end()
    structure += begin('memory@880000000')
    structure += prop('device_type', b'memory\0')
    structure += prop('reg', struct.pack('>4I', 0x8, 0x80000000, 0x3, 0x80000000))
    structure += end()
    structure += begin('reserved-memory')
    structure += prop('#address-cells', struct.pack('>I', 2))
    structure += prop('#size-cells', struct.pack('>I', 2))
    structure += prop('ranges', b'')
    structure += begin('hyp@80000000')
    structure += prop('no-map', b'')
    structure += prop('reg', struct.pack('>4I', 0x0, 0x80000000, 0x0, 0xa00000))
    structure += end()
    structure += begin('splash@b8000000')
    structure += prop('reg', struct.pack('>4I', 0x0, 0xb8000000, 0x0, 0x2b00000))
    structure += end()
    structure += begin('dump@b800000000')
    structure += prop('no-map', b'')
    structure += prop('reg', struct.pack('>4I', 0xb, 0x80000000, 0x0, 0x8000000))
    structure += end()
    structure += end()
    structure += end()
    structure += struct.pack('>I', FDT_END)

    offset_rsvmap = 0x28
    offset_struct = 0x38
    offset_strings = offset_struct + len(structure)
    total = offset_strings + len(strings)
    header = struct.pack('>10I', FDT_MAGIC, total, offset_struct, offset_strings,
                         offset_rsvmap, 0x11, 0x10, 0, len(strings), len(structure))
    blob = header + b'\0' * 16 + structure + strings

    root = parse_fdt(blob)
    assert root.string('model') == 'Redmi K60 Pro', root.string('model')
    memory = []
    for node in root.children:
        if node.name.startswith('memory'):
            memory.extend(read_reg(node, 2, 2))
    assert memory == [(0x80000000, 0x70000000), (0x880000000, 0x380000000)], memory

    reserved = []
    for node in root.child('reserved-memory').children:
        reserved.extend(read_reg(node, 2, 2))
    free_runs = sorted(subtract(memory, reserved), key=lambda run: run[1], reverse=True)
    window = choose_window(free_runs)
    assert window is not None
    assert window['base'] % WINDOW_ALIGN == 0
    assert window['size'] <= WINDOW_CAP
    # the high bank is 14 GiB; cap at 8 GiB and stay clear of the dump reservation
    assert window['base'] >= 0x880000000, hex(window['base'])
    assert window['base'] + window['size'] <= 0xb80000000, hex(window['base'] + window['size'])
    rendered = render_reserved(root, 2, 2)
    assert 'hyp@80000000' in rendered and 'no-map' in rendered
    print('selftest OK')
    print(f'  window base {window["base"]:#x} size {window["size"]:#x}')
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('fdt', nargs='?', type=Path, help='captured device tree blob')
    parser.add_argument('--device-root', type=Path,
                        default=Path(__file__).resolve().parents[1])
    parser.add_argument('--selftest', action='store_true')
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if args.fdt is None:
        parser.error('pass a captured FDT or --selftest')
    if not args.fdt.exists():
        raise SystemExit(f'no such file: {args.fdt}')
    return analyse(args.fdt, args.device_root)


if __name__ == '__main__':
    raise SystemExit(main())