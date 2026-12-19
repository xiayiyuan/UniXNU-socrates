#!/usr/bin/env python3
"""Fetch the pinned upstream SM8550 DTS include closure and compile a reference DTB.

The fuxi port fetches the Xiaomi 13 board DTS. A socrates port has no upstream
board DTS, so this fetches the SM8550 MTP device tree instead: it supplies the
SoC-level nodes (GIC, PSCI, UFS, DPU, GPU) that the Adreno and DPU work needs,
while all board wiring stays in dts/socrates.dts.
"""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import urllib.request

COMMIT = '42f3b40c702abbc37c3a04c95af008cd283aeaf3'
REPOSITORY = 'https://github.com/ianchb/sm8550-mainline'
BASE = f'https://raw.githubusercontent.com/ianchb/sm8550-mainline/{COMMIT}/'
ROOT = Path('.cache/linux-dts')
BOARD = 'arch/arm64/boot/dts/qcom/sm8550-mtp.dts'
INCLUDE = re.compile(r'^\s*#\s*include\s*([<"])([^>"\n]+)[>"]', re.M)


def fetch(name):
    destination = ROOT / name
    if not destination.exists() and not destination.is_symlink():
        data = urllib.request.urlopen(BASE + name, timeout=30).read()
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    data = (os.readlink(destination).encode() if destination.is_symlink()
            else destination.read_bytes())
    dependencies = set()
    text = data.decode()
    if re.fullmatch(r'(\.\./)+[\w/.,+-]+\s*', text):
        target = posixpath.normpath(str(PurePosixPath(name).parent / text.strip()))
        if target.startswith('../'):
            raise ValueError('Source symlink escapes the source tree')
        if not destination.is_symlink():
            destination.unlink()
            destination.symlink_to(text.strip())
        return name, hashlib.sha256(data).hexdigest(), {target}
    for opening, include in INCLUDE.findall(text):
        if opening == '<':
            dependencies.add('include/' + include)
        else:
            dependencies.add(str(PurePosixPath(name).parent / include))
    return name, hashlib.sha256(data).hexdigest(), dependencies


if __name__ == '__main__':
    pending = {BOARD}
    hashes = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        while pending:
            results = list(executor.map(fetch, sorted(pending)))
            pending = set()
            for name, digest, dependencies in results:
                hashes[name] = digest
                pending |= dependencies
            pending -= hashes.keys()
    (ROOT / 'sources.json').write_text(json.dumps({
        'repository': REPOSITORY, 'commit': COMMIT, 'sha256': hashes,
    }, indent=2) + '\n')

    output = Path('build/sm8550-mtp')
    output.mkdir(parents=True, exist_ok=True)
    preprocessed = output / 'sm8550-mtp.preprocessed.dts'
    with preprocessed.open('w') as stream:
        subprocess.run(['clang', '-E', '-P', '-nostdinc', '-undef', '-D__DTS__',
                        '-x', 'assembler-with-cpp', '-I', str(ROOT / 'include'),
                        str(ROOT / BOARD)], stdout=stream, check=True)
    with (output / 'dtc.log').open('w') as log:
        subprocess.run(['dtc', '-I', 'dts', '-O', 'dtb', '-o',
                        str(output / 'sm8550-mtp.dtb'), str(preprocessed)],
                       stderr=log, check=True)
    adreno = Path('build/adreno-firmware')
    adreno.mkdir(parents=True, exist_ok=True)
    for name in ('sm8550-mtp.dtb',):
        source = output / name
        if source.exists():
            (adreno / name).write_bytes(source.read_bytes())
    print(f'Compiled sm8550-mtp.dtb from {len(hashes)} source files at {COMMIT}')