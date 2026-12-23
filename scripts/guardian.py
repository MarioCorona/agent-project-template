#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Plan, execute, and inspect bounded local agent assignments."""

import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from guardian import Controller, Policy, compat
from guardian.routing import RuntimeRouter, validate_policy
from guardian.launcher import Launcher
from guardian.monitor import Monitor
from guardian.checkpoint import Checkpoints
from guardian.compaction import Compaction
from guardian.recovery import ContextRecovery
from guardian.preflight import probe_codex_host


def load(path, snapshot=None):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON key: ' + key)
            result[key] = value
        return result
    if path.stat().st_size > 16 * 1024:
        raise ValueError('Input file exceeds 16 KiB')
    if snapshot is not None and len(snapshot) > 16 * 1024:
        raise ValueError('Input file exceeds 16 KiB')
    return json.loads(path.read_text() if snapshot is None else snapshot.decode('utf-8'), object_pairs_hook=unique)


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
    compat.install_console_interrupt()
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
    reconcile = commands.add_parser('reconcile-completion')
    reconcile.add_argument('--decision', type=Path, required=True,
                           help='Workspace-local verified successor decision; retains original claims and counters')
    budget = commands.add_parser('extend-work-budget')
    budget.add_argument('--decision', type=Path, required=True, help='Explicit workspace-local authorization JSON; preserves all counters')
    commands.add_parser('inspect')
    probe = commands.add_parser('probe-codex-host')
    probe.add_argument('--timeout', type=int, default=20, help='Total read-only protocol deadline in seconds; starts no model turn')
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
    launch.add_argument('--transport', choices=('exec', 'host', 'app-server'), default='exec',
                        help='Opt-in provider host bridge (Codex App Server or Claude stream); app-server is the Codex alias. All modes can invoke paid models')
    launch.add_argument('--task', type=Path, required=True, help='UTF-8 task instructions, at most 16 KiB')
    launch.add_argument('--evidence', action='append', default=[], help='Expected workspace-relative output; repeat for up to eight final artifacts')
    launch.add_argument('--write-scope', action='append', default=[], help='Workspace-relative pattern (e.g. src/feature/**) the Claude specialist may edit; repeat up to eight times. Codex keeps its sandbox')
    launch.add_argument('--context-window-tokens', type=int, help='Actual host-confirmed model context capacity; required for configured specialist compaction')
    launch.add_argument('--compaction-handoff', help='Workspace-relative persisted handoff JSON for context compaction')
    launch.add_argument('--compaction-host', action='store_true', help='Enable trusted host measurement/revalidation exchange for automatic Codex host compaction')
    launch.add_argument('--context-source', choices=('external', 'codex-native'), default='external',
                        help='Opt in to inspected Codex native active-context reports; these are not independent measurements')
    observation = commands.add_parser('show-execution')
    observation.add_argument('--run', required=True)
    configure_monitor = commands.add_parser('configure-monitor')
    configure_monitor.add_argument('--input', type=Path, required=True, help='Explicit account binding, policy, and Git authority')
    configure_monitor.add_argument('--from-project', action='store_true', help='Load policy from saved guardian_monitor preferences')
    observe_quota = commands.add_parser('observe-quota')
    observe_quota.add_argument('--input', type=Path, required=True)
    observe_quota.add_argument('--fresh', action='store_true', required=True, help='Trusted host observed these current account windows; never replay')
    context = commands.add_parser('observe-context')
    context.add_argument('--session', required=True)
    context.add_argument('--sequence', type=int, required=True)
    context.add_argument('--remaining', type=float, required=True)
    commands.add_parser('inspect-monitor')
    commands.add_parser('refresh-quota')
    watch = commands.add_parser('watch-monitor')
    watch.add_argument('--ticks', type=int, help='Stop after a bounded number of watcher ticks')
    resume_quota = commands.add_parser('resume-quota')
    resume_quota.add_argument('--reconciled', action='store_true', required=True)
    resume_project = commands.add_parser('resume-project')
    resume_project.add_argument('--reconciled', action='store_true', required=True)
    resume_context = commands.add_parser('resume-context')
    resume_context.add_argument('--context-session', required=True)
    save = commands.add_parser('save-work')
    save.add_argument('--input', type=Path, required=True)
    commands.add_parser('show-work')
    checkpoint = commands.add_parser('checkpoint')
    checkpoint.add_argument('--reason', default='explicit coordinator checkpoint')
    compact_config = commands.add_parser('configure-compaction')
    compact_source = compact_config.add_mutually_exclusive_group(required=True)
    compact_source.add_argument('--input', type=Path)
    compact_source.add_argument('--from-project', action='store_true')
    compact_plan = commands.add_parser('plan-compaction')
    compact_plan.add_argument('--role', required=True)
    compact_plan.add_argument('--provider', choices=('codex', 'claude'), required=True)
    compact_plan.add_argument('--context-window-tokens', type=int)
    compact_request = commands.add_parser('request-compaction')
    compact_request.add_argument('--context-session', required=True)
    compact_request.add_argument('--role', required=True)
    compact_request.add_argument('--run')
    compact_request.add_argument('--sequence', type=int, required=True)
    compact_request.add_argument('--used-tokens', type=int, required=True)
    compact_request.add_argument('--context-window-tokens', type=int, required=True)
    compact_request.add_argument('--safe-point', action='store_true')
    compact_request.add_argument('--handoff')
    compact_confirm = commands.add_parser('confirm-compaction')
    compact_confirm.add_argument('--context-session', required=True)
    compact_confirm.add_argument('--request', required=True)
    compact_confirm.add_argument('--sequence', type=int, required=True)
    compact_confirm.add_argument('--used-tokens', type=int, required=True)
    compact_confirm.add_argument('--revalidated', action='store_true')
    compact_inspect = commands.add_parser('inspect-compaction')
    compact_inspect.add_argument('--context-session', required=True)
    compact_retire = commands.add_parser('retire-compaction')
    compact_retire.add_argument('--context-session', required=True)
    compact_retire.add_argument('--reconciled', action='store_true', required=True)
    recovery_config = commands.add_parser('configure-context-recovery')
    recovery_config.add_argument('--input', type=Path, required=True)
    recovery_plan = commands.add_parser('plan-context-recovery')
    recovery_plan.add_argument('--previous-run', required=True)
    recovery_plan.add_argument('--assignment', type=Path, required=True)
    recovery_plan.add_argument('--handoff', required=True)
    recovery_plan.add_argument('--reconciled', action='store_true', required=True)
    args = parser.parse_args()
    controller = None
    try:
        root = args.workspace.resolve(strict=True)
        if not root.is_dir():
            raise ValueError('Workspace must be a directory')
        if args.command == 'probe-codex-host':
            result = probe_codex_host(root, timeout=args.timeout)
            print(json.dumps(result, indent=2))
            return 0 if result['status'] == 'OBSERVED' else 1
        database = root / '.agent-runtime/guardian/state.sqlite'
        for path in (root / '.agent-runtime', database.parent, database):
            if path.is_symlink():
                raise ValueError('Runtime storage cannot use symlinks')
        if args.command != 'init' and not database.is_file():
            raise ValueError('Initialize the ledger with an explicit policy first')
        policy = Policy(**load(args.policy)) if args.command == 'init' else None
        controller = Controller(database, root, policy=policy, observer_session=args.session)
        if args.command in {'plan-runtime', 'plan-context-recovery', 'render-adapter', 'incident-packet', 'launch'}:
            source = controller.db.execute("SELECT value FROM metadata WHERE key='routing_source'").fetchone()
            if source and source['value'] == 'project':
                expected = validate_policy(project_routing(root))
                if RuntimeRouter(controller).policy()[1] != expected:
                    raise ValueError('Project routing preferences changed; configure-routing --from-project before continuing')
        if args.command == 'register':
            result = controller.register(load(args.assignment))
        elif args.command == 'extend-work-budget':
            decision_path = args.decision.resolve(strict=True)
            decision_relative = decision_path.relative_to(root).as_posix()
            decision_snapshot = decision_path.read_bytes()
            decision_ref = decision_relative + '#sha256:' + hashlib.sha256(decision_snapshot).hexdigest()
            result = controller.extend_work_budget(load(decision_path, decision_snapshot), decision_ref)
        elif args.command == 'event':
            result = controller.ingest(load(args.input), args.source, args.fresh)
        elif args.command == 'confirm-progress':
            result = controller.confirm_progress(args.run, args.sequence, args.outcome, args.verifier, args.resolved_finding)
        elif args.command == 'accept-completion':
            result = controller.accept_completion(args.run, args.verifier, args.criterion)
        elif args.command == 'reconcile-completion':
            decision_path = args.decision.resolve(strict=True)
            decision_relative = decision_path.relative_to(root).as_posix()
            decision_snapshot = decision_path.read_bytes()
            decision_ref = decision_relative + '#sha256:' + hashlib.sha256(decision_snapshot).hexdigest()
            result = controller.reconcile_completion(load(decision_path, decision_snapshot), decision_ref)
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
        elif args.command == 'configure-context-recovery':
            result = ContextRecovery(controller).configure(load(args.input))
        elif args.command == 'plan-context-recovery':
            result = ContextRecovery(controller).reserve(args.previous_run, load(args.assignment), args.handoff, args.reconciled)
        elif args.command == 'show-runtime':
            result = RuntimeRouter(controller).get_plan(args.run)
        elif args.command == 'render-adapter':
            result = RuntimeRouter(controller).render_adapter(args.run, Path(__file__).resolve().parents[1])
        elif args.command == 'incident-packet':
            result = RuntimeRouter(controller).incident_packet(args.work)
        elif args.command == 'launch':
            if args.task.stat().st_size > 16 * 1024:
                raise ValueError('Task exceeds 16 KiB')
            result = Launcher(controller, Path(__file__).resolve().parents[1]).execute(args.run, args.task.read_text(encoding='utf-8'), evidence_paths=args.evidence,
                context_window_tokens=args.context_window_tokens, compaction_handoff=args.compaction_handoff, transport=args.transport,
                write_scopes=args.write_scope, compaction_host=args.compaction_host, context_source=args.context_source)
        elif args.command == 'show-execution':
            result = Launcher(controller, Path(__file__).resolve().parents[1]).observation(args.run)
        elif args.command == 'configure-compaction':
            if args.from_project:
                from initialize_project import read_configuration
                answers, _ = read_configuration(root)
                compaction_policy = answers.get('guardian_compaction')
            else:
                compaction_policy = load(args.input)
            result = Compaction(controller).configure(compaction_policy)
        elif args.command == 'plan-compaction':
            result = Compaction(controller).native_plan(args.role, args.provider, args.context_window_tokens)
        elif args.command == 'request-compaction':
            result = Compaction(controller).request(args.context_session, args.role, args.run, args.sequence,
                args.used_tokens, args.context_window_tokens, args.safe_point, args.handoff)
        elif args.command == 'confirm-compaction':
            result = Compaction(controller).confirm(args.context_session, args.request, args.sequence, args.used_tokens, args.revalidated)
        elif args.command == 'inspect-compaction':
            result = Compaction(controller).inspect(args.context_session)
        elif args.command == 'retire-compaction':
            result = Compaction(controller).retire(args.context_session, args.reconciled)
        elif args.command == 'configure-monitor':
            settings = load(args.input)
            if args.from_project:
                from initialize_project import read_configuration
                answers, _ = read_configuration(root)
                settings['policy'] = answers.get('guardian_monitor')
            result = Monitor(controller).configure(settings)
        elif args.command == 'observe-quota':
            registry = Monitor(controller).registry()
            try:
                result = registry.observe(load(args.input))
            finally:
                registry.close()
            result['checkpoint'] = Monitor(controller).checkpoint_if_safe()
        elif args.command == 'observe-context':
            monitor = Monitor(controller)
            result = monitor.context(args.session, args.sequence, args.remaining)
            result['checkpoint'] = monitor.checkpoint_if_safe(result)
        elif args.command == 'inspect-monitor':
            result = Monitor(controller).status()
        elif args.command == 'refresh-quota':
            result = Monitor(controller).refresh()
        elif args.command == 'resume-quota':
            registry = Monitor(controller).registry()
            try:
                result = registry.resume(args.reconciled)
            finally:
                registry.close()
        elif args.command == 'resume-context':
            result = Monitor(controller).resume_context(args.context_session)
        elif args.command == 'resume-project':
            result = Monitor(controller).resume_project(args.reconciled)
        elif args.command == 'save-work':
            result = Checkpoints(controller).save_work(load(args.input))
        elif args.command == 'show-work':
            checkpoints = Checkpoints(controller)
            result = {key: checkpoints.meta(key) for key in ('resume_record', 'active_checkpoint', 'checkpoint_attempted')}
        elif args.command == 'checkpoint':
            checkpoints = Checkpoints(controller)
            result = checkpoints.preserve({'reason': args.reason})
            if checkpoints.meta('checkpoint_requested'):
                checkpoints.set_meta('checkpoint_attempted', result)
        elif args.command == 'watch-monitor':
            if args.ticks is not None and args.ticks < 1:
                raise ValueError('Watcher ticks must be positive')
            monitor = Monitor(controller)
            previous, ticks = None, 0
            while args.ticks is None or ticks < args.ticks:
                monitor.refresh()
                current = monitor.status()
                current['checkpoint'] = monitor.checkpoint_if_safe(current)
                signature = (current['stage'], json.dumps(current['checkpoint'], sort_keys=True))
                if signature != previous:
                    print(json.dumps(current), flush=True)
                    previous = signature
                ticks += 1
                if args.ticks is None or ticks < args.ticks:
                    time.sleep(1)
            return 0
        else:
            result = controller.inspect()
        print(json.dumps(result, indent=2))
        if args.command == 'refresh-quota' and (result.get('poll_error') or result.get('stage') == 'UNKNOWN'):
            return 2
        return 1 if args.command == 'launch' and result['state'] != 'COMPLETED' else 0
    except (ValueError, TypeError, OSError, sqlite3.Error) as error:
        print(json.dumps({'status': 'error', 'message': str(error)}), file=sys.stderr)
        return 1
    finally:
        if controller is not None:
            controller.close()


if __name__ == '__main__':
    sys.exit(main())
