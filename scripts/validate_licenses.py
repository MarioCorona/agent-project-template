#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Check MIT notices on authored toolkit files, without changing consuming projects."""

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
COPYRIGHT = 'SPDX-FileCopyrightText: 2026 Mario Corona'
IDENTIFIER = 'SPDX-License-Identifier: MIT'
DIRECTORIES = ('agents', 'templates', 'rules', 'scripts', 'src', 'docs', 'examples', 'test')


def validate(root=ROOT):
    root = Path(root)
    license_text = (root / 'LICENSE').read_text(encoding='utf-8')
    for clause in ('MIT License', 'Copyright (c) 2026 Mario Corona',
                   'Permission is hereby granted, free of charge',
                   'The above copyright notice and this permission notice shall be included',
                   'THE SOFTWARE IS PROVIDED "AS IS"'):
        if clause not in license_text:
            raise ValueError('Root LICENSE lacks the expected MIT notice')
    files = [root / name for name in ('README.md', 'AGENTS.md', 'CLAUDE.md', '.gitignore', '.gitattributes', '.github/README.md', '.gitea/README.md',
                                    '.gitea/installation.md', '.gitea/distribution.json', '.gitea/public-export.json')
             if (root / name).is_file()]
    for directory in DIRECTORIES:
        files.extend(path for path in (root / directory).rglob('*')
                     if path.is_file() and '__pycache__' not in path.parts and
                     path.suffix in {'.py', '.md', '.toml', '.json', '.txt'})
    for directory in ('.github/workflows', '.gitea/workflows'):
        files.extend((root / directory).glob('*.yml'))
    checked = 0
    for path in sorted(files):
        notice = path.with_name(path.name + '.license') if path.suffix in {'.json', '.txt'} else path
        prefix = '\n'.join(notice.read_text(encoding='utf-8').splitlines()[:8])
        if COPYRIGHT not in prefix or IDENTIFIER not in prefix:
            raise ValueError('Missing MIT/SPDX notice: ' + str(path.relative_to(root)))
        checked += 1
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT, help='Toolkit source or installed snapshot; not an application project')
    args = parser.parse_args()
    try:
        count = validate(args.root)
        print(f'PASS: root MIT license and notices for {count} authored toolkit files')
        return 0
    except (OSError, ValueError) as error:
        print('FAIL: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
