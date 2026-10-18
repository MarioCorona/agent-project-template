#!/usr/bin/env python3
"""Record and inspect local supervision checkpoints without launching agents."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from guardian import Controller, Policy


def load(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON key: ' + key)
            result[key] = value
        return result
    if path.stat().st_size > 16 * 1024:
        raise ValueError('Input file exceeds 16 KiB')
    return json.loads(path.read_text(), object_pairs_hook=unique)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, default=Path.cwd())
    parser.add_argument('--session', help='Runner observation epoch; reuse within one supervisor session, change after restart')
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init')
    init.add_argument('--policy', type=Path, required=True)
    register = commands.add_parser('register')
    register.add_argument('--assignment', type=Path, required=True)
    event = commands.add_parser('event')
    event.add_argument('--input', type=Path, required=True)
    event.add_argument('--source', choices=('runner', 'agent'), required=True)
    event.add_argument('--fresh', action='store_true', help='Trusted runner observed the execution now; not for replay')
    confirm = commands.add_parser('confirm-progress')
    confirm.add_argument('--run', required=True)
    confirm.add_argument('--sequence', type=int, required=True)
    confirm.add_argument('--outcome', required=True)
    confirm.add_argument('--verifier', required=True)
    confirm.add_argument('--resolved-finding', action='append', default=[])
    accept = commands.add_parser('accept-completion')
    accept.add_argument('--run', required=True)
    accept.add_argument('--verifier', required=True)
    accept.add_argument('--criterion', action='append', required=True)
    commands.add_parser('inspect')
    args = parser.parse_args()
    controller = None
    try:
        root = args.workspace.resolve(strict=True)
        if not root.is_dir():
            raise ValueError('Workspace must be a directory')
        database = root / '.agent-runtime/guardian/state.sqlite'
        for path in (root / '.agent-runtime', database.parent, database):
            if path.is_symlink():
                raise ValueError('Runtime storage cannot use symlinks')
        if args.command != 'init' and not database.is_file():
            raise ValueError('Initialize the ledger with an explicit policy first')
        policy = Policy(**load(args.policy)) if args.command == 'init' else None
        controller = Controller(database, root, policy=policy, observer_session=args.session)
        if args.command == 'register':
            result = controller.register(load(args.assignment))
        elif args.command == 'event':
            result = controller.ingest(load(args.input), args.source, args.fresh)
        elif args.command == 'confirm-progress':
            result = controller.confirm_progress(args.run, args.sequence, args.outcome, args.verifier, args.resolved_finding)
        elif args.command == 'accept-completion':
            result = controller.accept_completion(args.run, args.verifier, args.criterion)
        else:
            result = controller.inspect()
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, TypeError, OSError, sqlite3.Error) as error:
        print(json.dumps({'status': 'error', 'message': str(error)}), file=sys.stderr)
        return 1
    finally:
        if controller is not None:
            controller.close()


if __name__ == '__main__':
    sys.exit(main())
