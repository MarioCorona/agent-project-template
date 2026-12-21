#!/usr/bin/env python3
"""Install one independent toolkit snapshot and a user-local agents-monitor command."""

import argparse
import json
import subprocess
import sys

from toolkit_distribution import install


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', help='Snapshot storage; defaults to user-local application data')
    parser.add_argument('--bin-dir', help='Launcher directory; no shell profile or PATH changes are made')
    parser.add_argument('--dry-run', action='store_true', help='Show installation paths without writing')
    args = parser.parse_args()
    try:
        if sys.version_info < (3, 11):
            raise ValueError('Python 3.11 or later is required')
        result = install(args.prefix, args.bin_dir, args.dry_run)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(json.dumps(dict(status='error', message=str(error))), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
