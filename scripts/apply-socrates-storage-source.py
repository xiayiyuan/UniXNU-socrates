#!/usr/bin/env python3
"""Apply the device root-partition policy to the resolved official ShengUfs source.

Socrates keeps Android's userdata partition and stores the root image in its own
GPT partition, so the same vermeer-root-partition selection that fuxi uses is
required. The patch content is board-agnostic; only the file name differs.
"""
from pathlib import Path
import os
import subprocess

root = Path.cwd()
device = Path(os.environ.get('UNIXNU_DEVICE', Path(__file__).resolve().parents[1]))
source = root / 'drivers/ShengUfs'
patches = [
    device / 'patches/components/ShengUfs-socrates-root.patch',
    device / 'patches/components/ShengUfs-socrates-smmu-dump.patch',
    device / 'patches/components/ShengUfs-socrates-smmu-takeover.patch',
]


def apply(patch, *flags, check=True):
    return subprocess.run(
        ['git', '-C', str(source.resolve()), 'apply', *flags, str(patch.resolve())],
        check=check, capture_output=not check)


if not source.exists():
    raise SystemExit(f'Missing ShengUfs checkout at {source}; run "unixnu fetch" first')

for patch in patches:
    if not patch.exists():
        raise SystemExit(f'Missing patch {patch}')
    if apply(patch, '--reverse', '--check', check=False).returncode:
        apply(patch, '--check')
        apply(patch)
    apply(patch, '--reverse', '--check')

checks = {
    'NativeUfs.cpp': ('int native_ufs_root_diagnostics (', 'NATIVE_UFS smmu: %s stream='),
    'SmmuTakeover.h': ('smmuBankSolelyMapped',),
}
for name, markers in checks.items():
    text = (source / name).read_text()
    for marker in markers:
        if marker not in text:
            raise SystemExit(f'Missing {marker} in {name} after patching ShengUfs')
print('Verified ShengUfs socrates root partition policy and SMMU diagnostics')