"""Create Platforms/Xiaomi/socratesPkg in the fork from the sheng platform package.

sheng targets the Xiaomi Pad 6S Pro, the closest published SM8550 board, so its
platform package is the right starting point: same SoC, same UFS generation, same
Kailua platform support. This copies every file, renames the identifiers, and
commits once through the Git data API.

The memory table is copied unchanged: it describes SM8550 carve-outs that are
shared across boards, and the socrates-specific reservations get applied in a
follow-up so a build break stays attributable.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

TOKEN = os.environ['GITHUB_TOKEN']
SRC = 'Mrioosts/uefi-fuxi'
DST = 'xiayiyuan/uefi-fuxi'
SRC_DIR = 'Platforms/Xiaomi/shengPkg'
DST_DIR = 'Platforms/Xiaomi/socratesPkg'

REPLACEMENTS = [
    ('ShengPkg', 'SocratesPkg'),
    ('shengPkg', 'socratesPkg'),
    ('SHENG_', 'SOCRATES_'),
    ('Sheng', 'Socrates'),
    ('sheng', 'socrates'),
]


def api(path: str, method: str = 'GET', body=None):
    url = path if path.startswith('http') else f'https://api.github.com{path}'
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={
        'Authorization': f'token {TOKEN}',
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'unixnu-socrates',
        'Content-Type': 'application/json',
    })
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            payload = response.read()
            return json.loads(payload) if payload else None
    except urllib.error.HTTPError as error:
        detail = error.read().decode('utf-8', 'replace')[:300]
        raise SystemExit(f'{method} {path} -> HTTP {error.code}: {detail}')


def rename(text: str) -> str:
    for old, new in REPLACEMENTS:
        text = text.replace(old, new)
    return text


def main() -> int:
    # The recursive tree of a 133 MB firmware repository overruns the read buffer on
    # this link, so the file list is pinned instead. Regenerate it with
    # scripts/list-sheng-pkg.py if the upstream package gains a unit.
    RELATIVE = [
        'DeviceBuild.py',
        'Drivers/ShengBootGuardDxe/ShengBootGuardDxe.c',
        'Drivers/ShengBootGuardDxe/ShengBootGuardDxe.inf',
        'Drivers/ShengBootMemoryDxe/ShengBootMemoryDxe.c',
        'Drivers/ShengBootMemoryDxe/ShengBootMemoryDxe.inf',
        'Drivers/ShengDisplayDepexDxe/ShengDisplayDepexDxe.c',
        'Drivers/ShengDisplayDepexDxe/ShengDisplayDepexDxe.inf',
        'Drivers/ShengGopLogDxe/ShengGopLogDxe.c',
        'Drivers/ShengGopLogDxe/ShengGopLogDxe.inf',
        'Drivers/ShengKeyInputDxe/ShengKeyInputDxe.c',
        'Drivers/ShengKeyInputDxe/ShengKeyInputDxe.inf',
        'Drivers/ShengKeyInputDxe/ShengSpmiKeys.h',
        'Drivers/ShengKeyInputDxe/Test/keys_host.c',
        'Include/APRIORI.inc',
        'Include/DXE.inc',
        'Include/RAW.inc',
        'Include/ShengBootGuard.h',
        'Library/ConfigurationMapLib/ConfigurationMapLib.c',
        'Library/ConfigurationMapLib/ConfigurationMapLib.inf',
        'Library/MemoryMapLib/MemoryMapLib.c',
        'Library/MemoryMapLib/MemoryMapLib.inf',
        'Library/MemoryMapLib/ShengMemoryMap.h',
        'Library/PlatformSecLib/AArch64/PlatformHelper.S',
        'Library/PlatformSecLib/PlatformSec.c',
        'Library/PlatformSecLib/PlatformSecLib.inf',
        'Library/ShengPlatformSecLib/PlatformHelper.S',
        'Library/ShengPlatformSecLib/ShengPlatformSecLib.c',
        'Library/ShengPlatformSecLib/ShengPlatformSecLib.inf',
        'PORTING.md',
        'sheng.dec',
        'sheng.dsc',
        'sheng.fdf',
    ]
    print(f'{len(RELATIVE)} source files')

    dst_tree = api(f'/repos/{DST}/git/trees/main')
    existing = {e['path'] for e in dst_tree['tree']}
    base_sha = dst_tree['sha']

    new_entries = []
    for relative in RELATIVE:
        renamed = rename(relative)
        blob = api(f'/repos/{SRC}/contents/{SRC_DIR}/{relative}?ref=main')
        content = base64.b64decode(blob['content'])
        try:
            text = content.decode('utf-8')
            if not relative.endswith(('.png', '.bin', '.efi')):
                content = rename(text).encode('utf-8')
        except UnicodeDecodeError:
            pass
        created = api(f'/repos/{DST}/git/blobs', 'POST', {
            'content': base64.b64encode(content).decode('ascii'),
            'encoding': 'base64',
        })
        new_entries.append({
            'path': f'{DST_DIR}/{renamed}',
            'mode': '100644',
            'type': 'blob',
            'sha': created['sha'],
        })
        print(f'  {renamed}  {len(content):,} B')

    if not new_entries:
        raise SystemExit('nothing to commit')

    added = len([e for e in new_entries if e['path'] not in existing])
    print(f'{added} new paths, {len(new_entries) - added} overwrites')
    for entry in new_entries:
        if entry['path'] in existing:
            print(f'  WARNING overwriting {entry["path"]}')

    new_tree = api(f'/repos/{DST}/git/trees', 'POST', {
        'base_tree': base_sha,
        'tree': new_entries,
    })
    commit = api(f'/repos/{DST}/git/commits', 'POST', {
        'message': 'Platforms/Xiaomi/socratesPkg: derive the Redmi K60 Pro platform from sheng',
        'tree': new_tree['sha'],
        'parents': [api(f'/repos/{DST}/git/ref/heads/main')['object']['sha']],
    })
    api(f'/repos/{DST}/git/refs/heads/main', 'PATCH', {'sha': commit['sha']})
    print(f'committed {commit["sha"][:8]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())