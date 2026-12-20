import struct

blob = open(r'D:\gongzuo11111111111\unixnu-socrates\evidence\stock-dtbo.img', 'rb').read()
magic, total, hsize, esize, count, eoff, page, ver = struct.unpack('>8I', blob[:32])
print(f'entries: {count}  total: {total:,}')

FDT = b'\xd0\x0d\xfe\xed'
for index in range(count):
    base = eoff + index * esize
    dt_size, dt_offset, dt_id, dt_rev = struct.unpack('>4I', blob[base:base + 16])
    chunk = blob[dt_offset:dt_offset + dt_size]
    if chunk[:4] != FDT:
        print(f'  [{index:2d}] not FDT')
        continue
    text = chunk.decode('latin1')
    has_memory = 'memory@' in text or '\x00memory\x00' in text
    has_board = 'qcom,board-id' in text
    has_socrates = 'socrates' in text
    has_model = 'model' in text
    # board-id value: find the property payload right after the name in the strings block is hard;
    # report what is visible instead
    flags = []
    if has_memory: flags.append('MEMORY')
    if has_board: flags.append('board-id')
    if has_socrates: flags.append('socrates')
    print(f'  [{index:2d}] {dt_size:>8,} B  id={dt_id:#x} rev={dt_rev}  {",".join(flags) or "-"}')