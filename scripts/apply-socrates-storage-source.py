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
patch = device / 'patches/components/ShengUfs-socrates-root.patch'


def apply(*flags, check=True):
    return subprocess.run(
        ['git', '-C', str(source.resolve()), 'apply', *flags, str(patch.resolve())],
        check=check, capture_output=not check)


if not source.exists():
    raise SystemExit(f'Missing ShengUfs checkout at {source}; run "unixnu fetch" first')

if apply('--reverse', '--check', check=False).returncode:
    apply('--check')
    apply()
apply('--reverse', '--check')

if 'int native_ufs_root_diagnostics (' not in (source / 'NativeUfs.cpp').read_text():
    raise SystemExit('Missing socrates UFS root diagnostics after patch')
print('Verified ShengUfs socrates root partition policy')