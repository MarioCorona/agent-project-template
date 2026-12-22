#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Install one independent toolkit snapshot and a user-local agents-monitor command."""

import argparse
import json
import os
import subprocess
import sys

from toolkit_distribution import DEFAULT_REPOSITORY, bootstrap_command, install


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', help='Snapshot storage; defaults to user-local application data')
    parser.add_argument('--bin-dir', help='Launcher directory; no shell profile or PATH changes are made')
    parser.add_argument('--dry-run', action='store_true', help='Show installation paths without writing')
    parser.add_argument('--print-command', action='store_true', help='Print a standalone command that downloads and installs on another machine')
    parser.add_argument('--repository', help='Bootstrap-only Git URL; defaults to this toolkit repository')
    parser.add_argument('--ref', help='Bootstrap-only branch or tag; defaults to main')
    parser.add_argument('--shell', choices=('posix', 'powershell'), help='Bootstrap-only target shell; defaults to the current platform')
    args = parser.parse_args()
    try:
        if sys.version_info < (3, 11):
            raise ValueError('Python 3.11 or later is required')
        if args.print_command:
            print(bootstrap_command(args.repository if args.repository is not None else DEFAULT_REPOSITORY,
                args.ref if args.ref is not None else 'main', args.prefix, args.bin_dir, args.dry_run,
                args.shell or ('powershell' if os.name == 'nt' else 'posix')))
            return 0
        if any(value is not None for value in (args.repository, args.ref, args.shell)):
            raise ValueError('--repository, --ref and --shell require --print-command')
        result = install(args.prefix, args.bin_dir, args.dry_run)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(json.dumps(dict(status='error', message=str(error))), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
