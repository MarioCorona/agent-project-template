#!/usr/bin/env python3
"""Plan, execute, and inspect bounded local agent assignments."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from guardian import Controller, Policy
from guardian.routing import RuntimeRouter, validate_policy
from guardian.launcher import Launcher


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


def project_routing(root):
    from initialize_project import read_configuration
    answers, _ = read_configuration(root)
    policy = answers.get('guardian_routing')
    validate_policy(policy)
    providers = {profile['provider'] for profile in policy['profiles'].values()}
    if not providers <= set(answers.get('native_tools') or []):
        raise ValueError('Runtime policy includes a provider outside the selected native tools')
    return policy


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
    routing = commands.add_parser('configure-routing')
    routing_source = routing.add_mutually_exclusive_group(required=True)
    routing_source.add_argument('--input', type=Path)
    routing_source.add_argument('--from-project', action='store_true', help='Use guardian_routing from the authoritative PROJECT_CONFIG.md')
    plan = commands.add_parser('plan-runtime')
    plan.add_argument('--assignment', type=Path, required=True)
    plan.add_argument('--task-class', choices=('default', 'routine', 'complex'), default='default')
    plan.add_argument('--escalate-from')
    plan.add_argument('--profile')
    plan.add_argument('--reason')
    plan.add_argument('--unavailable', type=Path, help='Observed availability failures keyed by profile name')
    for name in ('show-runtime', 'render-adapter'):
        command = commands.add_parser(name)
        command.add_argument('--run', required=True)
    packet = commands.add_parser('incident-packet')
    packet.add_argument('--work', required=True)
    launch = commands.add_parser('launch')
    launch.add_argument('--run', required=True)
    launch.add_argument('--task', type=Path, required=True, help='UTF-8 task instructions, at most 16 KiB')
    launch.add_argument('--evidence', action='append', default=[], help='Expected workspace-relative output; repeat for up to eight final artifacts')
    observation = commands.add_parser('show-execution')
    observation.add_argument('--run', required=True)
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
        if args.command in {'plan-runtime', 'render-adapter', 'incident-packet', 'launch'}:
            source = controller.db.execute("SELECT value FROM metadata WHERE key='routing_source'").fetchone()
            if source and source['value'] == 'project':
                expected = validate_policy(project_routing(root))
                if RuntimeRouter(controller).policy()[1] != expected:
                    raise ValueError('Project routing preferences changed; configure-routing --from-project before continuing')
        if args.command == 'register':
            result = controller.register(load(args.assignment))
        elif args.command == 'event':
            result = controller.ingest(load(args.input), args.source, args.fresh)
        elif args.command == 'confirm-progress':
            result = controller.confirm_progress(args.run, args.sequence, args.outcome, args.verifier, args.resolved_finding)
        elif args.command == 'accept-completion':
            result = controller.accept_completion(args.run, args.verifier, args.criterion)
        elif args.command == 'configure-routing':
            if args.from_project:
                routing_policy = project_routing(root)
            else:
                routing_policy = load(args.input)
            with controller.transaction():
                result = RuntimeRouter(controller).configure(routing_policy)
                controller.db.execute("INSERT INTO metadata VALUES ('routing_source',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", ('project' if args.from_project else 'explicit',))
        elif args.command == 'plan-runtime':
            result = RuntimeRouter(controller).reserve(load(args.assignment), args.task_class, args.escalate_from,
                                                       args.profile, args.reason, load(args.unavailable) if args.unavailable else None)
        elif args.command == 'show-runtime':
            result = RuntimeRouter(controller).get_plan(args.run)
        elif args.command == 'render-adapter':
            result = RuntimeRouter(controller).render_adapter(args.run, Path(__file__).resolve().parents[1])
        elif args.command == 'incident-packet':
            result = RuntimeRouter(controller).incident_packet(args.work)
        elif args.command == 'launch':
            if args.task.stat().st_size > 16 * 1024:
                raise ValueError('Task exceeds 16 KiB')
            result = Launcher(controller, Path(__file__).resolve().parents[1]).execute(args.run, args.task.read_text(encoding='utf-8'), evidence_paths=args.evidence)
        elif args.command == 'show-execution':
            result = Launcher(controller, Path(__file__).resolve().parents[1]).observation(args.run)
        else:
            result = controller.inspect()
        print(json.dumps(result, indent=2))
        return 1 if args.command == 'launch' and result['state'] != 'COMPLETED' else 0
    except (ValueError, TypeError, OSError, sqlite3.Error) as error:
        print(json.dumps({'status': 'error', 'message': str(error)}), file=sys.stderr)
        return 1
    finally:
        if controller is not None:
            controller.close()


if __name__ == '__main__':
    sys.exit(main())
