#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Prepare an isolated Claude Code `exec` fixture; a live model launch requires explicit opt-in."""

import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from guardian import Controller, Policy, compat
from guardian.controller import require
from guardian.launcher import Launcher
from guardian.routing import RuntimeRouter, SPECIALISTS

REPORT = 'docs/audits/EXEC-SMOKE.md'
MANIFEST = 'EXEC_TRIAL.json'
RESULT = 'EXEC_TRIAL_RESULT.json'

TASK = '''Validate only this isolated Claude Code exec smoke fixture. Read AGENTS.md,
PROJECT_CONFIG.md, and the assigned guardian instructions with the Read tool.
Create the declared English diagnostic report at docs/audits/EXEC-SMOKE.md,
at most 180 words, using the Write tool. State that model execution is not
design approval, that reported token usage is not a verified billing total, and
that no automatic retry or recovery launch is authorized. Use only Read, Glob,
Grep, and Write; do not run shell commands, because any permission prompt in
this unattended session is denied and recorded as a failure. Do not delegate,
alter application source or design records, run other models, commit, or push.
Stop after the report. This is a transport smoke check, not an application audit.
'''

# Scoped permission rules for the fixture only. The launcher keeps permission mode
# "manual" with prompts denied; these rules are what lets the report be written.
FIXTURE_SETTINGS = {'permissions': {'allow': ['Read', 'Glob', 'Grep', 'Edit(docs/audits/**)', 'Write(docs/audits/**)']}}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in root.rglob('*') if p.is_file() and
            p.name not in {MANIFEST, RESULT} and
            not any(part in {'.git', '.agent-runtime'} for part in p.relative_to(root).parts)}


def workspace_trusted(target):
    """Whether Claude Code has recorded trust for `target`; project permission rules are ignored otherwise."""
    config = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / '.claude.json'
    if not config.is_file():
        config = Path.home() / '.claude.json'
    try:
        projects = json.loads(config.read_text(encoding='utf-8')).get('projects', {})
    except (OSError, ValueError):
        return None
    wanted = Path(target).resolve()
    for key, value in projects.items():
        try:
            same = Path(key).resolve() == wanted
        except OSError:
            same = False
        if same and isinstance(value, dict):
            return bool(value.get('hasTrustDialogAccepted'))
    return False


def claude_preflight(executable, target=None):
    """Local, non-model checks: CLI version, login state, workspace trust. No quota API exists for Claude."""
    def run(*args):
        return subprocess.run(compat.resolve_command([executable, *args]), capture_output=True, text=True, timeout=20)
    version = run('--version')
    status = run('auth', 'status')
    report = dict(version=version.stdout.strip()[:64] if version.returncode == 0 else None,
                  logged_in=None, auth_method=None, subscription_type=None, quota_api='UNAVAILABLE',
                  workspace_trusted=workspace_trusted(target) if target is not None else None)
    if status.returncode == 0:
        try:
            data = json.loads(status.stdout)
            # Retain only non-identifying fields; omit email, org, and config paths.
            report.update(logged_in=data.get('loggedIn'), auth_method=data.get('authMethod'),
                          subscription_type=data.get('subscriptionType'))
        except ValueError:
            pass
    return report


def nested_session_environment():
    """Strip the parent Claude Code session's variables so the child is a plain CLI run.

    Returns the removed names; values are never recorded. CLAUDE_CONFIG_DIR is kept
    because authentication may live there.
    """
    removed = sorted(name for name in os.environ if name.startswith('CLAUDE') and name != 'CLAUDE_CONFIG_DIR')
    for name in removed:
        os.environ.pop(name)
    return removed


def prepare(target, seconds, transport='exec'):
    require(transport in ('exec', 'host'), 'Trial transport must be exec or host')
    target = Path(target)
    require(type(seconds) is int and 1 <= seconds <= 60, 'Trial duration must be within 1..60 seconds')
    require(not target.is_symlink() and (not target.exists() or not any(target.iterdir())), 'Use a new or empty isolated fixture directory')
    require(not target.resolve().is_relative_to(ROOT), 'Do not initialize the toolkit as a consuming project')
    target.mkdir(parents=True, exist_ok=True)
    target = target.resolve()
    answers = json.loads((ROOT / 'examples/bootstrap-answers.json').read_text())
    answers.update(name='Claude Exec Smoke Fixture', purpose='Validate one bounded Claude Code foreground invocation.',
        scope='Synthetic diagnostic report only; exclude application implementation and design approval.',
        native_tools=['claude'], runtime_profile='inherit', hld_approval='user', lld_approval='user',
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
    (target / '.gitignore').write_text('.agent-runtime/\n' + RESULT + '\n')
    (target / 'exec-task.txt').write_text(TASK)
    settings = target / '.claude/settings.json'
    require(not settings.exists(), 'Fixture already carries Claude settings')
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps(FIXTURE_SETTINGS, indent=2) + '\n')
    policy = Policy(max_launches=2, reserved_review=0, reserved_recovery=1, max_guardian_calls=1,
        max_nonprogress_handoffs=2, repeated_finding_threshold=2, liveness_seconds=min(15, seconds),
        progress_seconds=seconds, run_seconds=seconds, wait_seconds=seconds,
        milestone_interval_seconds=0, max_milestones_per_run=8)
    routing = dict(v=1, profiles={'inherited': dict(provider='claude', model=None, effort=None, level=1, audit_eligible=True)},
        routes={role: {'default': 'inherited'} for role in SPECIALISTS | {'guardian'}},
        escalations={}, fallbacks={}, max_escalations_per_work_item=0)
    assignment = dict(work_item_id='exec-smoke', scope_key='exec:smoke:fixture', task_id='exec-smoke',
        run_id='exec-smoke-run-001', agent_id='exec-smoke-guardian', role='guardian', category='guardian',
        target_revision=digest(target / 'exec-task.txt'), dependency_revisions={},
        acceptance_criteria=['Synthetic diagnostic report is present and independently verified.'])
    controller = Controller(target / '.agent-runtime/guardian/state.sqlite', target, policy)
    try:
        RuntimeRouter(controller).configure(routing)
    finally:
        controller.close()
    manifest = dict(v=1, seconds=seconds, transport=transport, assignment=assignment, policy=asdict(policy),
                    task_sha256=digest(target / 'exec-task.txt'), protected_files=inventory(target),
                    host=dict(system=platform.system(), release=platform.release(), python=platform.python_version()),
                    model_calls_authorized=False)
    (target / MANIFEST).write_text(json.dumps(manifest, indent=2))
    return dict(status='PREPARED', workspace=str(target), seconds=seconds, transport=transport, model_calls=0,
                next_action='Obtain authorization for one live attempt; Claude exposes no quota API, so usage is only the CLI-reported result.')


def run_live(target, executable='claude'):
    target = Path(target).resolve(strict=True)
    manifest = json.loads((target / MANIFEST).read_text())
    require(manifest.get('v') == 1 and type(manifest['seconds']) is int and 1 <= manifest['seconds'] <= 60, 'Invalid live fixture')
    require(digest(target / 'exec-task.txt') == manifest['task_sha256'], 'Trial task changed after preparation')
    # A report left by an earlier attempt is not a fixture change; the attempt marker below blocks reruns.
    require({k: v for k, v in inventory(target).items() if k != REPORT} == manifest['protected_files'], 'Prepared fixture changed')
    controller = Controller(target / '.agent-runtime/guardian/state.sqlite', target)
    try:
        require(asdict(controller.policy) == manifest['policy'] and controller.policy.run_seconds <= 60, 'Trial execution bounds changed')
        runtime = target / '.agent-runtime/guardian'
        require(not any(path.is_symlink() for path in (target / '.agent-runtime', runtime)), 'Unsafe trial runtime path')
        # Consume the explicit attempt before any provider operation; no automatic retry.
        with (runtime / 'exec-trial-attempt.json').open('x') as marker:
            marker.write(json.dumps({'attempts': 1, 'authorized_seconds': manifest['seconds'], 'live_opt_in': True}))
        before = claude_preflight(executable, target)
        (runtime / 'exec-trial-preflight.json').write_text(json.dumps(before, indent=2))
        require(before['version'] and before['logged_in'] is True, 'Claude CLI preflight failed; no model launched')
        stripped = nested_session_environment()
        RuntimeRouter(controller).reserve(manifest['assignment'])
        started = time.monotonic()
        transport = manifest.get('transport', 'exec')
        execution = Launcher(controller, ROOT).execute(manifest['assignment']['run_id'], TASK, executable,
                                                       evidence_paths=[REPORT], transport=transport)
        elapsed = round(time.monotonic() - started, 3)
        after = inventory(target)
        expected = dict(manifest['protected_files'])
        report_hash = after.pop(REPORT, None)
        unexpected = sorted(set(after) - set(expected))
        changed = sorted(name for name in expected if after.get(name) != expected[name])
        result = dict(v=1, status=execution['state'], transport=transport, launch_invocations=1, elapsed_seconds=elapsed,
            host=manifest['host'], preflight=before, stripped_environment=stripped, execution=execution,
            inference_verified=execution['state'] == 'COMPLETED', quota_api='UNAVAILABLE',
            fixture_unchanged=not unexpected and not changed, unexpected_files=unexpected, changed_files=changed,
            report_sha256=report_hash, child_process_alive=compat.process_exists(execution['pid']) if execution['pid'] else None,
            counters=controller.inspect()['work_items'])
        (target / RESULT).write_text(json.dumps(result, indent=2))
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
    parser.add_argument('--transport', choices=('exec', 'host'), default='exec', help='Preparation-only launcher transport; saved in the fixture')
    parser.add_argument('--executable', default='claude', help='Claude CLI to launch (live only)')
    parser.add_argument('--acknowledge-usage-not-measured', action='store_true',
                        help='Accept that Claude exposes no quota API; only CLI-reported usage is recorded')
    args = parser.parse_args()
    try:
        if args.prepare:
            result = prepare(args.target, args.seconds if args.seconds is not None else 60, args.transport)
        else:
            require(args.seconds is None and args.transport == 'exec', 'Set duration and transport during preparation; live execution uses the saved fixture')
            require(args.acknowledge_usage_not_measured, 'Live validation requires acknowledging that account usage is not measured')
            result = run_live(args.target, args.executable)
        print(json.dumps(result, indent=2))
        return 0 if result['status'] in {'PREPARED', 'COMPLETED'} else 1
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps({'status': 'BLOCKED', 'error': str(error)[:512]}), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
