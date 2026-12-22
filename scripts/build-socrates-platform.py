#!/usr/bin/env python3
"""Build libSocratesPlatform.a for Redmi K60 Pro (socrates, SM8550).

The fuxi USB/display archives call SM8550 platform helpers that fuxi's
libFuxiTouchHid.a happens to compile in alongside the touch stack:

  QcomRpmh.c   qcom_rsc_layout, qcom_rpmh_finish   (QcomDwc3, CpuFreqProbe)
  Sm8550Gcc.c  sm8550_gcc_update32                 (QcomDwc3)

socrates does not build fuxi's touch archive, so the kernel link failed on
those four symbols.  Both sources are plain platform code shared by the SoC
layer (kits/Sm8550Platform) and the board package, so this archive compiles
them against XNU's own compile record and force-loads them like the other
socrates late archives.

Sm8550Gcc.o also defines sm8550_apps_smmu_lock/unlock strongly, while the
display support object (LegacyDisplaySupport27.o, part of
libNativeLegacyDisplay.late.a) already owns the strong versions.  The GCC
copies are weakened here, the same split fuxi's QcaBluetooth build uses.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path.cwd().resolve()
DEVICE = Path(os.environ.get('UNIXNU_DEVICE') or Path(__file__).resolve().parents[1]).resolve()
OUT = ROOT / 'build/socrates-platform'
COMPILE_RECORD = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/osfmk/DEVELOPMENT/startup.o.json'

# Draw flags from an osfmk compile record. fuxi's touch archive compiles these
# same SM8550 sources with startup.o.json; the pexpert record adds PEX headers
# that redeclare printf() and conflict with IOKit/libkern's int printf(...).
SOURCES = (
    (DEVICE / 'package/QcomRpmh.c', (DEVICE / 'package',)),
    (ROOT / 'kits/Sm8550Platform/Sm8550Gcc.c',
     (ROOT / 'kits/Sm8550Platform', ROOT / 'kits/ArmSmmu4K')),
)

# Symbols the two objects below must export for the USB/display archives.
REQUIRED_EXPORTS = {
    '_qcom_rpmh_finish',
    '_qcom_rsc_layout',
    '_sm8550_gcc_update32',
}

WEAKEN = (
    '_sm8550_apps_smmu_lock',
    '_sm8550_apps_smmu_unlock',
)

# XNU kernel imports these two sources legitimately need.
ALLOWED_IMPORTS = {
    # IOLockLock/Unlock inline to these with the osfmk startup flags.
    '_lck_mtx_lock',
    '_lck_mtx_unlock',
    '___stack_chk_guard',
    '___stack_chk_fail',
    '_IOLockAlloc',
    '_IOLockFree',
    '_IOLockLock',
    '_IOLockUnlock',
    '_bzero',
    '_memcpy',
    '_memset',
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def first_match(pattern: str, default: Path) -> Path:
    """The XNU object tree carries the configuration name; accept any of them."""
    if default.is_file():
        return default
    for candidate in sorted(ROOT.glob(pattern)):
        if candidate.is_file():
            return candidate
    return default


def compile_flags(record: dict):
    args = record['arguments']
    if not isinstance(args, list) or not args or not all(isinstance(a, str) for a in args):
        raise ValueError('compile record must contain a string arguments array')
    cwd = Path(record['directory']).resolve()
    source = Path(record['file'])
    source = (source if source.is_absolute() else cwd / source).resolve()
    if not cwd.is_dir() or not source.is_file():
        raise ValueError('compile record paths no longer exist')
    flags = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in ('-c', '-MD'):
            index += 1
            continue
        if arg in ('-o', '-MF', '-MT'):
            index += 2
            continue
        if arg == str(source) or (arg.endswith('.o') and index and args[index - 1] == '-o'):
            index += 1
            continue
        flags.append(arg)
        index += 1
    return flags, cwd


def find_tool(name: str, compiler: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for prefix in ('/opt/homebrew/opt/llvm/bin', '/usr/local/opt/llvm/bin'):
        candidate = Path(prefix) / name
        if candidate.is_file():
            return str(candidate)
    sibling = Path(compiler).with_name(name)
    if sibling.is_file():
        return str(sibling)
    raise SystemExit(f'{name} not found in PATH or LLVM toolchain')


def main() -> None:
    record_path = first_match('build/xnu/ios-obj/*/osfmk/DEVELOPMENT/startup.o.json', COMPILE_RECORD)
    if not record_path.is_file():
        raise SystemExit(f'XNU compile record missing: {record_path}')
    for source, _ in SOURCES:
        if not source.is_file():
            raise SystemExit(f'socrates platform source missing: {source}')

    record_bytes = record_path.read_bytes()
    record = json.loads(record_bytes.decode().rstrip().rstrip(','))
    flags, cwd = compile_flags(record)
    if not any('arm64' in f or 'aarch64' in f for f in flags):
        raise SystemExit('socrates platform archive requires ARM64 XNU compile record flags')

    ar = find_tool('llvm-ar', flags[0])
    nm = find_tool('llvm-nm', flags[0])
    objcopy = find_tool('llvm-objcopy', flags[0])

    OUT.mkdir(parents=True, exist_ok=True)
    defines = [
        '-Wno-reserved-identifier',
        '-Wno-pre-c11-compat',
        '-Wno-missing-designated-field-initializers',
        '-Wno-unknown-warning-option',
    ]
    objects = []
    for source, includes in SOURCES:
        obj = OUT / (source.stem + '.o')
        log_path = OUT / (source.stem + '.log')
        extra = [item for directory in includes for item in ('-I', str(directory))]
        cmd = [*flags, *defines, *extra, '-c', str(source), '-o', str(obj)]
        proc = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log_path.write_bytes(proc.stdout)
        if proc.returncode != 0:
            raise SystemExit(f'Failed compiling {source} (exit {proc.returncode}):\n'
                             f'{proc.stdout.decode(errors="replace")}')
        if source.stem == 'Sm8550Gcc':
            weaken = subprocess.run([objcopy, *[f'--weaken-symbol={name}' for name in WEAKEN], str(obj)],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            if weaken.returncode != 0:
                raise SystemExit(f'Failed weakening SMMU lock symbols in {obj}:\n'
                                 f'{weaken.stdout.decode(errors="replace")}')
        objects.append(obj)

    archive = OUT / 'libSocratesPlatform.a'
    archive.unlink(missing_ok=True)
    subprocess.run([ar, 'rcs', str(archive), *[str(o) for o in objects]], check=True)

    def symbols(mode: str) -> set:
        lines = subprocess.check_output([nm, mode, '--extern-only', str(archive)],
                                        text=True).splitlines()
        return {line.split()[-1] for line in lines if line.strip() and not line.endswith(':')}

    defined = symbols('--defined-only')
    external = symbols('--undefined-only') - defined
    unexpected = external - ALLOWED_IMPORTS
    if unexpected:
        raise SystemExit(f'Unexpected external XNU imports in libSocratesPlatform.a: {sorted(unexpected)}')
    missing = REQUIRED_EXPORTS - defined
    if missing:
        raise SystemExit(f'Missing socrates platform exports: {sorted(missing)}')

    (OUT / 'build-report.json').write_text(json.dumps({
        'compile_record_sha256': hashlib.sha256(record_bytes).hexdigest(),
        'archive_sha256': sha256_file(archive),
        'sources': [str(source.relative_to(ROOT)) if source.is_relative_to(ROOT) else str(source)
                    for source, _ in SOURCES],
        'exports': sorted(REQUIRED_EXPORTS),
        'weakened': sorted(WEAKEN),
        'external_imports': sorted(external),
    }, indent=2) + '\n')
    print(f'Built socrates platform archive: {archive} ({len(objects)} objects, {len(REQUIRED_EXPORTS)} required exports)')


if __name__ == '__main__':
    main()
