#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Prepare an isolated fixture; a live model launch requires explicit opt-in."""

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from guardian import Controller, Policy
from guardian.controller import require
from guardian.launcher import Launcher
from guardian.preflight import probe_codex_host
from guardian.routing import RuntimeRouter, SPECIALISTS


TASK = '''Validate only this isolated Codex App Server smoke fixture. Read AGENTS.md,
PROJECT_CONFIG.md, and the assigned guardian instructions. Create the declared
English diagnostic report at docs/audits/HOST-SMOKE.md, at most 180 words. State
that model execution is not design approval, accounting is not occupied context,
and no automatic retry or recovery launch is authorized. Do not delegate, alter
application source or design records, run other models, commit, or push. Stop
after the report. This is a transport smoke check, not an application audit.
'''


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(target, seconds, context_source='external'):
    target = Path(target)
    require(type(seconds) is int and 1 <= seconds <= 60, 'Trial duration must be within 1..60 seconds')
    require(context_source in {'external', 'codex-native'}, 'Invalid trial context source')
    require(not target.is_symlink() and (not target.exists() or not any(target.iterdir())), 'Use a new or empty isolated fixture directory')
    require(not target.resolve().is_relative_to(ROOT), 'Do not initialize the toolkit as a consuming project')
    target.mkdir(parents=True, exist_ok=True)
    target = target.resolve()
    answers = json.loads((ROOT / 'examples/bootstrap-answers.json').read_text())
    answers.update(name='Codex Host Smoke Fixture', purpose='Validate one bounded native host invocation.',
        scope='Synthetic diagnostic report only; exclude application implementation and design approval.',
        native_tools=['codex'], runtime_profile='inherit', hld_approval='user', lld_approval='user',
        branch_policy='No branch changes.', commit_policy='No commits in the fixture.', push_policy='No pushes.',
        cost_policy='No model invocation until separately authorized; at most one bounded live attempt.',
        delegation_scope='Only the explicitly authorized synthetic guardian invocation; no recursive delegation.')
    answers.pop('lld_criteria', None)
    answer_file = target / 'fixture-answers.json'
    answer_file.write_text(json.dumps(answers, indent=2))
    for args in [('configure', '--answers', str(answer_file)), ('apply',)]:
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/initialize_project.py'), args[0],
            '--target', str(target), *args[1:]], capture_output=True, text=True, timeout=15)
        require(result.returncode == 0, 'Fixture initialization failed: ' + result.stderr[:256])
    subprocess.run(['git', 'init', '--initial-branch=main', str(target)], check=True, capture_output=True, timeout=10)
    (target / '.gitignore').write_text('.agent-runtime/\nHOST_TRIAL_RESULT.json\n')
    (target / 'host-task.txt').write_text(TASK)
    policy = Policy(max_launches=2, reserved_review=0, reserved_recovery=1, max_guardian_calls=1,
        max_nonprogress_handoffs=2, repeated_finding_threshold=2, liveness_seconds=min(15, seconds),
        progress_seconds=seconds, run_seconds=seconds, wait_seconds=seconds,
        milestone_interval_seconds=0, max_milestones_per_run=8)
    routing = dict(v=1, profiles={'inherited': dict(provider='codex', model=None, effort=None, level=1, audit_eligible=True)},
        routes={role: {'default': 'inherited'} for role in SPECIALISTS | {'guardian'}},
        escalations={}, fallbacks={}, max_escalations_per_work_item=0)
    assignment = dict(work_item_id='host-smoke', scope_key='host:smoke:fixture', task_id='host-smoke',
        run_id='host-smoke-run-001', agent_id='host-smoke-guardian', role='guardian', category='guardian',
        target_revision=digest(target / 'host-task.txt'), dependency_revisions={},
        acceptance_criteria=['Synthetic diagnostic report is present and independently verified.'])
    controller = Controller(target / '.agent-runtime/guardian/state.sqlite', target, policy)
    try:
        RuntimeRouter(controller).configure(routing)
    finally:
        controller.close()
    manifest = dict(v=1, seconds=seconds, assignment=assignment, policy=asdict(policy),
                    task_sha256=digest(target / 'host-task.txt'), model_calls_authorized=False,
                    context_source=context_source)
    (target / 'HOST_TRIAL.json').write_text(json.dumps(manifest, indent=2))
    return dict(status='PREPARED', workspace=str(target), seconds=seconds, model_calls=0,
                next_action='Obtain authorization for one live attempt, acknowledging that account quota is not a hard cap.')


def run_live(target):
    target = Path(target).resolve(strict=True)
    manifest = json.loads((target / 'HOST_TRIAL.json').read_text())
    require(manifest.get('v') == 1 and type(manifest['seconds']) is int and 1 <= manifest['seconds'] <= 60, 'Invalid live fixture')
    require(digest(target / 'host-task.txt') == manifest['task_sha256'], 'Trial task changed after preparation')
    controller = Controller(target / '.agent-runtime/guardian/state.sqlite', target)
    try:
        require(asdict(controller.policy) == manifest['policy'] and controller.policy.run_seconds <= 60, 'Trial execution bounds changed')
        runtime = target / '.agent-runtime/guardian'
        require(not any(path.is_symlink() for path in (target / '.agent-runtime', runtime)), 'Unsafe trial runtime path')
        # Consume the explicit attempt before any native operation; no automatic retry.
        with (runtime / 'host-trial-attempt.json').open('x') as marker:
            marker.write(json.dumps({'attempts': 1, 'authorized_seconds': manifest['seconds'], 'live_opt_in': True}))
        before = probe_codex_host(target)
        (runtime / 'host-trial-preflight.json').write_text(json.dumps(before, indent=2))
        require(before['status'] == 'OBSERVED' and before['authentication_kind'] == 'chatgpt' and before['account_present'], 'ChatGPT preflight failed; no model launched')
        require(before['quota_windows'] and before['exhausted'] is False and
                all(w['used_percent'] < 70 and w['resets_at'] > time.time() for w in before['quota_windows']),
                'Fresh quota reserve is insufficient for the bounded trial; no model launched')
        RuntimeRouter(controller).reserve(manifest['assignment'])
        started = time.monotonic()
        execution = Launcher(controller, ROOT).execute(manifest['assignment']['run_id'], TASK,
            evidence_paths=['docs/audits/HOST-SMOKE.md'], transport='app-server',
            context_source=manifest.get('context_source', 'external'))
        elapsed = round(time.monotonic() - started, 3)
        after = probe_codex_host(target)
        result = dict(v=1, status=execution['state'], launch_invocations=1, elapsed_seconds=elapsed,
            quota_before=before, quota_after=after, execution=execution,
            inference_verified=execution['state'] == 'COMPLETED',
            occupied_context_verified=False, hard_quota_cap_enforced=False,
            counters=controller.inspect()['work_items'])
        reporting = execution.get('host', {}).get('context_reporting')
        result['native_context_reporting_verified'] = bool(
            execution['state'] == 'COMPLETED' and reporting and reporting.get('measurement'))
        if reporting:
            result['native_context_reporting'] = reporting
        report = target / 'docs/audits/HOST-SMOKE.md'
        if report.is_file():
            result['report_sha256'] = digest(report)
        (target / 'HOST_TRIAL_RESULT.json').write_text(json.dumps(result, indent=2))
        return result
    finally:
        controller.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true', help='Create an isolated fixture without model calls')
    mode.add_argument('--live', action='store_true', help='Explicitly authorize one paid-model invocation; no automatic retry')
    parser.add_argument('--seconds', type=int, help='Preparation-only run/progress bound, at most 60 seconds')
    parser.add_argument('--acknowledge-no-hard-quota-cap', action='store_true')
    parser.add_argument('--context-source', choices=('external', 'codex-native'),
                        help='Preparation-only context source; native reports are not independent measurements')
    args = parser.parse_args()
    try:
        if args.prepare:
            result = prepare(args.target, args.seconds if args.seconds is not None else 60, args.context_source or 'external')
        else:
            require(args.seconds is None, 'Set the duration during preparation; live execution uses its saved bound')
            require(args.context_source is None, 'Set the context source during preparation; live execution uses its saved choice')
            require(args.acknowledge_no_hard_quota_cap, 'Live validation requires acknowledgment that concurrent account usage prevents a hard quota cap')
            result = run_live(args.target)
        print(json.dumps(result, indent=2))
        return 0 if result['status'] in {'PREPARED', 'COMPLETED'} else 1
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps({'status': 'BLOCKED', 'error': str(error)[:512]}), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
