#!/usr/bin/env python3
"""Build libSocratesLinkStubs.a for Redmi K60 Pro (socrates, SM8550).

The XNU patches and the board probes carried over from the fuxi port call
symbols that only fuxi's late touch, battery, backlight, camera and haptics
archives define. This archive supplies strong fallbacks from
package/SocratesLinkStubs.c using XNU's own compile record, so the kernel links
and the memory window plus the UEFI hand-off can be validated on hardware.

Every export here is a placeholder: the module that owns it replaces it as its
subsystem lands (ArmCpu telemetry, display latch, ADSP probe, Adreno addon,
ShengUfs root diagnostics). The definitions are strong because a single
non-hidden weak definition referenced through an authenticated pointer makes ld
emit a DYLD_CHAINED_IMPORT entry on an arm64e -fixup_chains kernel link, which
XnuPrelink rejects. native_ufs_root_diagnostics is the one intentional weak
export: ShengUfs supplies its strong definition and this copy is only the
fallback when that archive is absent.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path.cwd().resolve()
DEVICE = Path(os.environ.get('UNIXNU_DEVICE') or Path(__file__).resolve().parents[1]).resolve()
OUT = ROOT / 'build/socrates-link-stubs'
COMPILE_RECORD = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/pexpert/DEVELOPMENT/pe_kprintf.o.json'
SOURCE = DEVICE / 'package/SocratesLinkStubs.c'


def first_match(pattern: str, default: Path) -> Path:
    """The XNU object tree carries the configuration name; accept any of them."""
    if default.is_file():
        return default
    for candidate in sorted(ROOT.glob(pattern)):
        if candidate.is_file():
            return candidate
    return default

REQUIRED_EXPORTS = {
    '_armcpu_blackbox',
    '_armcpu_sample',
    '_fuxi_backlight_display_power',
    '_fuxi_cam_sensor_probe',
    '_fuxi_haptics_probe',
    '_fuxi_latch_count',
    '_fuxi_touch_hold_ms',
    '_native_adsp_stats',
    '_native_battery_stats',
    '_native_gpu_addon_stage',
    '_native_hid_input_events',
    '_native_hid_input_probe',
    '_native_legacy_panel_off',
    '_native_touch_probe',
    '_native_ufs_root_diagnostics',
}

ALLOWED_IMPORTS = {
    '___stack_chk_guard',
    '___stack_chk_fail',
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
    record_path = first_match('build/xnu/ios-obj/*/pexpert/DEVELOPMENT/pe_kprintf.o.json', COMPILE_RECORD)
    kernel_unstripped = first_match('build/xnu/ios-obj/*/mach.*.unstripped', ROOT / 'build/xnu/none')
    if not record_path.is_file():
        raise SystemExit(f'XNU compile record missing: {record_path}')
    if not SOURCE.is_file():
        raise SystemExit(f'socrates link stub source missing: {SOURCE}')

    record_bytes = record_path.read_bytes()
    record = json.loads(record_bytes.decode().rstrip().rstrip(','))
    flags, cwd = compile_flags(record)
    if not any('arm64' in f or 'aarch64' in f for f in flags):
        raise SystemExit('socrates link stubs require ARM64 XNU compile record flags')

    ar = find_tool('llvm-ar', flags[0])
    nm = find_tool('llvm-nm', flags[0])

    OUT.mkdir(parents=True, exist_ok=True)
    report_path = OUT / 'build-report.json'
    previous = None
    if report_path.is_file():
        try:
            previous = json.loads(report_path.read_text()).get('archive_sha256')
        except (OSError, ValueError):
            previous = None

    defines = [
        '-Wno-reserved-identifier',
        '-Wno-pre-c11-compat',
        '-Wno-missing-designated-field-initializers',
        '-Wno-unknown-warning-option',
    ]
    obj = OUT / 'SocratesLinkStubs.o'
    log_path = OUT / 'SocratesLinkStubs.log'
    cmd = [*flags, *defines, '-c', str(SOURCE), '-o', str(obj)]
    proc = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log_path.write_bytes(proc.stdout)
    if proc.returncode != 0:
        raise SystemExit(f'Failed compiling {SOURCE} (exit {proc.returncode}):\n'
                         f'{proc.stdout.decode(errors="replace")}')

    archive = OUT / 'libSocratesLinkStubs.a'
    archive.unlink(missing_ok=True)
    subprocess.run([ar, 'rcs', str(archive), str(obj)], check=True)

    def symbols(mode: str) -> set:
        lines = subprocess.check_output([nm, mode, '--extern-only', str(archive)],
                                        text=True).splitlines()
        return {line.split()[-1] for line in lines if line.strip() and not line.endswith(':')}

    defined = symbols('--defined-only')
    external = symbols('--undefined-only') - defined
    unexpected = external - ALLOWED_IMPORTS
    if unexpected:
        raise SystemExit(f'Unexpected external XNU imports in libSocratesLinkStubs.a: {sorted(unexpected)}')
    missing = REQUIRED_EXPORTS - defined
    if missing:
        raise SystemExit(f'Missing socrates link stubs: {sorted(missing)}')

    # A weak definition in this archive is exactly what turns into a chained
    # import at the kernel link. Only native_ufs_root_diagnostics is allowed to
    # stay weak because ShengUfs provides its strong definition.
    nm_lines = subprocess.check_output([nm, '--extern-only', '--defined-only', str(archive)],
                                       text=True).splitlines()
    weak = {line.split()[-1] for line in nm_lines
            if len(line.split()) >= 2 and line.split()[-2] in ('W', 'w', 'V', 'v')}
    unexpected_weak = (weak & REQUIRED_EXPORTS) - {'_native_ufs_root_diagnostics'}
    if unexpected_weak:
        raise SystemExit('Weak socrates link stubs would become chained imports: '
                         + ', '.join(sorted(unexpected_weak)))

    archive_sha = sha256_file(archive)
    report_path.write_text(json.dumps({
        'compile_record_sha256': hashlib.sha256(record_bytes).hexdigest(),
        'archive_sha256': archive_sha,
        'external_imports': sorted(external),
        'public_exports': sorted(REQUIRED_EXPORTS),
        'source_sha256': {'package/SocratesLinkStubs.c': sha256_file(SOURCE)},
    }, indent=2) + '\n')

    # A changed archive has to relink the kernel; the prelink step reuses the
    # stripped image when it is newer than every input.
    if archive_sha != previous:
        kernel_unstripped.unlink(missing_ok=True)

    print(f'Built socrates link stubs ({len(external)} XNU imports, sha256 {archive_sha[:16]}...)')


if __name__ == '__main__':
    main()
