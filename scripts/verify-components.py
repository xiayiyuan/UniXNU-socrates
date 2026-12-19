#!/usr/bin/env python3
"""Check this board's component selection against the UniXNU catalog.

Usage:
    python scripts/verify-components.py --unixnu ../UniXNU
    python scripts/verify-components.py --unixnu ../UniXNU --os ios-27.0.1-24A446-v57ap

Verifies that every id in board.toml [components] include exists in the catalog,
that the catalog's declared dependencies are either selected or provided by the
SoC layer, and which components do not advertise the selected OS ABI. Exit code
1 means the selection would fail at resolve time.
"""
from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--unixnu', type=Path, default=ROOT.parent / 'UniXNU',
                        help='UniXNU checkout that holds components.toml')
    parser.add_argument('--os', default=None, help='OS profile to check against')
    args = parser.parse_args()

    catalog_path = args.unixnu / 'components.toml'
    if not catalog_path.exists():
        print(f'missing catalog: {catalog_path}', file=sys.stderr)
        return 2

    catalog = {entry['id']: entry for entry in tomllib.load(open(catalog_path, 'rb'))['component']}
    board = tomllib.load(open(ROOT / 'board.toml', 'rb'))
    selected = list(board['components']['include'])
    soc_selected = set()
    soc_toml = args.unixnu / 'drivers' / 'sm8550' / 'soc.toml'
    for candidate in (soc_toml, ROOT / 'refs' / 'UniXNU-sm8550-common' / 'soc.toml'):
        if candidate.exists():
            soc_selected = set(tomllib.load(open(candidate, 'rb'))['components'].get('include', []))
            soc_selected |= set(tomllib.load(open(candidate, 'rb'))['components'].get('optional', []))
            break

    profile = args.os or board['board']['os_profile']
    # The board names its own profile ("ios-27.0.1-24A446-v57ap"), while catalog
    # entries list the OS ABI they were built against ("ipados-27.0.1-24A446").
    # Compare on the version-build token, not on the whole string.
    tokens = [part for part in profile.split('-') if part]
    abi_token = next((t for t in tokens if t[:1].isdigit()), None)

    def abi_matches(entry) -> bool:
        declared = entry.get('os_abi') or []
        if not declared:
            return True
        if profile in declared:
            return True
        if abi_token:
            return any(abi_token in value for value in declared)
        return False

    failures = 0

    print(f'catalog      {catalog_path} ({len(catalog)} components)')
    print(f'os profile   {profile} (abi token {abi_token})')
    print(f'soc layer    {len(soc_selected)} component(s) selected there')
    print()

    for component in selected:
        entry = catalog.get(component)
        if entry is None:
            print(f'  MISSING   {component}: not in the catalog')
            failures += 1
            continue
        needs = [dep for dep in entry.get('dependencies', [])
                 if dep not in selected and dep not in soc_selected]
        notes = []
        if needs:
            # The resolver walks catalog dependencies, so an unlisted dependency is
            # information, not an error; it is an error only if it is not in the
            # catalog either.
            unknown = [dep for dep in needs if dep not in catalog]
            if unknown:
                notes.append(f'deps not in catalog {unknown}')
                failures += 1
            else:
                notes.append(f'deps pulled by resolver {needs}')
        if not abi_matches(entry):
            notes.append(f'os_abi {entry["os_abi"]} does not cover {abi_token}')
        print(f'  {component:22s} {entry["kind"]:9s} {entry["scope"]:9s} '
              f'{"ok" if not notes else "; ".join(notes)}')

    print()
    print('selection resolves' if not failures else f'{failures} problem(s) above')
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())