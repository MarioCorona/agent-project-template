#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Offline quality gate for the source checkout and its filtered public tree."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from export_public import CHECKS, excluded, forbidden, policy, test_count

ROOT = Path(__file__).resolve().parents[1]


def check(root):
    with tempfile.TemporaryDirectory(prefix='agents-monitor-verification-data-') as data:
        environment = dict(os.environ, AGENTS_MONITOR_DATA_DIR=data, PYTHONDONTWRITEBYTECODE='1',
                           GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        for arguments in CHECKS:
            result = subprocess.run([sys.executable, *arguments], cwd=root, env=environment,
                                    capture_output=arguments == CHECKS[0], text=arguments == CHECKS[0])
            if arguments == CHECKS[0]:
                print(result.stdout, end='', flush=True)
                print(result.stderr, end='', file=sys.stderr, flush=True)
                if not result.returncode and test_count(result.stderr) == 0:
                    print('FAIL: the quality gate must execute tests', file=sys.stderr)
                    return 1
            if result.returncode:
                return result.returncode
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--filtered', action='store_true', help='Also check a temporary privacy-filtered copy of tracked files')
    args = parser.parse_args()
    result = check(ROOT)
    if result or not args.filtered:
        return result
    config = policy(ROOT)[0] if (ROOT / '.gitea/public-export.json').is_file() else dict(
        exclude_paths=['.gitea', '.agent-runtime'], replacements=[], forbidden_markers=[])
    tracked = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=True).stdout.split(b'\0')
    if not config['replacements'] and not any(excluded(name, config) for name in tracked if name):
        print('PASS: tracked checkout is already public; its identical filtered tree needs no duplicate test run')
        return 0
    with tempfile.TemporaryDirectory(prefix='agents-monitor-filtered-check-') as temporary:
        target = Path(temporary)
        for name in tracked:
            if not name or excluded(name, config):
                continue
            relative = os.fsdecode(name)
            source = ROOT / relative
            if source.is_symlink():
                raise ValueError('Filtered verification cannot copy symlinks')
            body = source.read_bytes()
            for old, new in sorted(config['replacements'], key=lambda pair: len(pair[0]), reverse=True):
                body = re.sub(re.escape(old.encode()), lambda match: new.encode(), body, flags=re.I)
            if forbidden(body, config) or forbidden(name, config):
                raise ValueError('Unmapped private marker in filtered tree')
            output = target / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(body)
            output.chmod(source.stat().st_mode & 0o777)
        return check(target)


if __name__ == '__main__':
    sys.exit(main())
