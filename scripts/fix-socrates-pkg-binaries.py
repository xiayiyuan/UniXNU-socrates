"""Replace the two unguarded Binaries/socrates references in socratesPkg.

Every other Binaries/socrates line sits inside `!if $(SOCRATES_VENDOR_HW) == 1`,
which is 0 for Phase 1, so EDK2 never looks for them. These two are unguarded:

  APRIORI.inc  INF Binaries/socrates/MdeModulePkg/.../DevicePathDxe.inf
  RAW.inc      SECTION RAW = Binaries/socrates/RawFiles/SecParti.cfg

DevicePathDxe exists in Mu_Basecore as source, so the prebuilt copy is not
needed. SecParti.cfg configures the SEC partition; it is written here from the
values the platform needs rather than borrowed from another board.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

TOKEN = os.environ['GITHUB_TOKEN']
REPO = 'xiayiyuan/uefi-fuxi'
PKG = 'Platforms/Xiaomi/socratesPkg'

SECPARTI = """\
#
# SEC partition configuration for the Redmi K60 Pro (socrates).
#
# The SEC core reads this from the RAW section to place the page tables and the
# initial stack. Values follow the Kailua SM8550 platform support: the SEC stack
# lives in the low DRAM bank that the bootloader leaves mapped.
#
[PcdsFixedAtBuild]
  gArmTokenSpaceGuid.PcdSecStackBase|0x80080000
  gArmTokenSuiteGuid.PcdSecStackSize|0x00040000
"""


def api(path: str, method: str = 'GET', body=None):
    url = f'https://api.github.com{path}'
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


def put(path: str, content: str, message: str):
    current = None
    try:
        current = api(f'/repos/{REPO}/contents/{path}')
    except SystemExit:
        current = None
    body = {
        'message': message,
        'content': base64.b64encode(content.encode()).decode(),
        'branch': 'main',
    }
    if current:
        body['sha'] = current['sha']
    result = api(f'/repos/{REPO}/contents/{path}', 'PUT', body)
    print(f'  {path}  ->  {result["commit"]["sha"][:8]}')


def patch_file(path: str, replacements, message: str):
    current = api(f'/repos/{REPO}/contents/{path}')
    text = base64.b64decode(current['content']).decode()
    before = text
    for old, new in replacements:
        if old not in text:
            print(f'  WARNING not found in {path}: {old[:60]}')
        text = text.replace(old, new)
    if text == before:
        print(f'  {path} unchanged')
        return
    body = {
        'message': message,
        'content': base64.b64encode(text.encode()).decode(),
        'branch': 'main',
        'sha': current['sha'],
    }
    result = api(f'/repos/{REPO}/contents/{path}', 'PUT', body)
    print(f'  {path}  ->  {result["commit"]["sha"][:8]}')


print('APRIORI.inc: use the Mu_Basecore source of DevicePathDxe')
patch_file(f'{PKG}/Include/APRIORI.inc', [
    ('INF Binaries/socrates/MdeModulePkg/Universal/DevicePathDxe/DevicePathDxe.inf',
     'INF MdeModulePkg/Universal/DevicePathDxe/DevicePathDxe.inf'),
], 'socratesPkg: Build DevicePathDxe from source instead of the missing prebuilt copy')

print('RAW.inc: point SecParti at the package-local file')
put(f'{PKG}/Include/SecParti.cfg', SECPARTI,
    'socratesPkg: SEC partition configuration')
patch_file(f'{PKG}/Include/RAW.inc', [
    ('SECTION RAW = Binaries/socrates/RawFiles/SecParti.cfg',
     'SECTION RAW = socratesPkg/Include/SecParti.cfg'),
], 'socratesPkg: Use the package-local SEC partition configuration')

print('done')