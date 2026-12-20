import struct
import sys

path = r'D:\gongzuo11111111111\unixnu-socrates\evidence\stock-boot.img'
data = open(path, 'rb').read()
print(f'file: {len(data):,} B')
print(f'magic: {data[:8]!r}')

kernel_size, ramdisk_size, os_version, header_size = struct.unpack('>4I', data[8:24])
print(f'kernel_size={kernel_size:,} ramdisk_size={ramdisk_size:,} os_version={os_version:#x} header_size={header_size}')

if data[:8] == b'ANDROID!':
    version = struct.unpack('>I', data[0x28:0x2C])[0]
    print(f'header_version = {version}')
    if version >= 3:
        page = struct.unpack('>I', data[0x0C:0x10])[0] if header_size < 0x400 else 4096
        # v3/v4: page size is fixed 4096
        page = 4096
        sig_size = struct.unpack('>I', data[0x08 + 0x400:0x08 + 0x404])[0] if version == 4 else 0
        print(f'page=4096 signature_size={sig_size}')
        off = page + ((kernel_size + page - 1) // page) * page
        off += ((ramdisk_size + page - 1) // page) * page
        print(f'data after kernel+ramdisk ends at {off:#x}')
    else:
        page = struct.unpack('>I', data[0x24:0x28])[0]
        dt_size = struct.unpack('>I', data[0x28:0x2C])[0] if version >= 1 else 0
        print(f'page={page} dt_size={dt_size:,}')
        off = ((kernel_size + page - 1) // page) * page
        off += ((ramdisk_size + page - 1) // page) * page
        print(f'dtb should be at {off:#x}')

FDT = b'\xd0\x0d\xfe\xed'
positions = []
start = 0
while True:
    found = data.find(FDT, start)
    if found < 0:
        break
    size = struct.unpack('>I', data[found + 4:found + 8])[0]
    if 256 <= size <= len(data) - found:
        positions.append((found, size))
        start = found + ((size + 3) & ~3)
    else:
        start = found + 4

print(f'\nFDT blobs found: {len(positions)}')
for offset, size in positions[:20]:
    chunk = data[offset:offset + size]
    text = chunk.decode('latin1')
    flags = []
    if 'memory@' in text: flags.append('MEMORY')
    if 'qcom,board-id' in text: flags.append('board-id')
    if 'socrates' in text: flags.append('socrates')
    if 'm11_42' in text: flags.append('m11_42-panel')
    if 'goodix' in text: flags.append('goodix')
    print(f'  @{offset:#09x} {size:>9,} B  {",".join(flags) or "-"}')