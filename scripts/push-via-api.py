#!/usr/bin/env python3
"""Push this repository through the GitHub REST API, binary files included.

Direct git-over-https to github.com is not reachable from this host (port 443
times out) while api.github.com is reachable, so the tree goes up through the Git
Data API: one blob per file (base64, so binary survives), one tree, one commit.

Usage:
    GITHUB_TOKEN=... python scripts/push-via-api.py --repo owner/name --message "..."
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

API = 'https://api.github.com'
ROOT = Path(__file__).resolve().parents[1]
GIT = shutil.which('git') or shutil.which('git.exe') or 'git'


def call(method: str, path: str, token: str, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(API + path, data=data, method=method, headers={
        'Authorization': f'token {token}',
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'unixnu-socrates',
        'Content-Type': 'application/json',
    })
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        detail = error.read().decode('utf-8', 'replace')[:600]
        raise RuntimeError(f'{method} {path} -> HTTP {error.code}: {detail}')


def tracked_files() -> list[str]:
    result = subprocess.run([GIT, 'ls-files'], cwd=ROOT, capture_output=True, text=True, check=True)
    return [line for line in result.stdout.splitlines() if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--message', default='UniXNU socrates device repository')
    parser.add_argument('--branch', default='main')
    args = parser.parse_args()

    token = os.environ.get('GITHUB_TOKEN')
    if not token:
        raise SystemExit('GITHUB_TOKEN is not set')

    paths = tracked_files()
    print(f'{len(paths)} tracked files')

    # 1. bootstrap so the repository is no longer empty
    try:
        call('GET', f'/repos/{args.repo}/git/ref/heads/{args.branch}', token)
    except RuntimeError:
        seed = 'README.md' if 'README.md' in paths else paths[0]
        call('PUT', f'/repos/{args.repo}/contents/{seed}', token, {
            'message': 'init',
            'content': base64.b64encode((ROOT / seed).read_bytes()).decode(),
        })
        print(f'bootstrap commit with {seed}')

    ref = call('GET', f'/repos/{args.repo}/git/ref/heads/{args.branch}', token)
    head = ref['object']['sha']
    parent_tree = call('GET', f'/repos/{args.repo}/git/commits/{head}', token)['tree']['sha']
    print(f'head {head[:8]} tree {parent_tree[:8]}')

    # 2. one blob per file; base64 keeps binaries intact
    entries = []
    binary = 0
    for index, relative in enumerate(paths, 1):
        raw = (ROOT / relative).read_bytes()
        blob = call('POST', f'/repos/{args.repo}/git/blobs', token, {
            'content': base64.b64encode(raw).decode(),
            'encoding': 'base64',
        })
        entries.append({'path': relative, 'mode': '100644', 'type': 'blob', 'sha': blob['sha']})
        if b'\0' in raw[:8000]:
            binary += 1
        if index % 20 == 0:
            print(f'  {index}/{len(paths)} blobs')
    print(f'{len(entries)} blobs uploaded ({binary} look binary)')

    tree = call('POST', f'/repos/{args.repo}/git/trees', token,
                {'base_tree': parent_tree, 'tree': entries})
    commit = call('POST', f'/repos/{args.repo}/git/commits', token,
                  {'message': args.message, 'tree': tree['sha'], 'parents': [head]})
    call('PATCH', f'/repos/{args.repo}/git/refs/heads/{args.branch}', token,
         {'sha': commit['sha'], 'force': True})
    print(f'commit {commit["sha"][:8]} -> refs/heads/{args.branch}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())