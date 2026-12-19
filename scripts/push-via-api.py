#!/usr/bin/env python3
"""Push this repository through the GitHub REST API.

Direct git-over-https to github.com is not reachable from this host (port 443
times out) while api.github.com is reachable, so the tree goes up through the Git
Data API.

A brand-new empty repository rejects a bare tree creation, so the first file is
committed with the Contents API, then the remaining files land in one tree on top
of that commit.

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

    files = []
    skipped = []
    for relative in tracked_files():
        try:
            text = (ROOT / relative).read_bytes().decode('utf-8').replace('\r\n', '\n')
        except UnicodeDecodeError:
            skipped.append(relative)
            continue
        files.append((relative, text))
    print(f'{len(files)} text files, {len(skipped)} binary skipped')

    # 1. bootstrap: one file through the Contents API so the repository is not empty
    seed_path, seed_text = files[0]
    try:
        call('PUT', f'/repos/{args.repo}/contents/{seed_path}', token, {
            'message': 'init', 'content': base64.b64encode(seed_text.encode()).decode(),
        })
        print(f'bootstrap commit with {seed_path}')
    except RuntimeError as error:
        if '422' not in str(error) and '409' not in str(error):
            raise
        print(f'{seed_path} already present, continuing')

    # 2. the rest in a single tree on top of the bootstrap commit
    ref = call('GET', f'/repos/{args.repo}/git/ref/heads/{args.branch}', token)
    head = ref['object']['sha']
    parent_tree = call('GET', f'/repos/{args.repo}/git/commits/{head}', token)['tree']['sha']
    print(f'head {head[:8]} tree {parent_tree[:8]}')

    entries = [{'path': path, 'mode': '100644', 'type': 'blob', 'content': text}
               for path, text in files[1:]]
    tree = call('POST', f'/repos/{args.repo}/git/trees', token,
                {'base_tree': parent_tree, 'tree': entries})
    print(f'tree {tree["sha"][:8]} with {len(entries)} entries')

    commit = call('POST', f'/repos/{args.repo}/git/commits', token,
                  {'message': args.message, 'tree': tree['sha'], 'parents': [head]})
    print(f'commit {commit["sha"][:8]}')

    call('PATCH', f'/repos/{args.repo}/git/refs/heads/{args.branch}', token,
         {'sha': commit['sha'], 'force': True})
    print(f'ref refs/heads/{args.branch} -> {commit["sha"][:8]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())