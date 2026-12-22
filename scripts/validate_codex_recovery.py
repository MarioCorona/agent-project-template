#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Prepare a deterministic interruption, then authorize one native recovery turn."""

import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from guardian import Controller, Policy, compat
from guardian.checkpoint import Checkpoints
from guardian.controller import require
from guardian.launcher import Launcher
from guardian.monitor import Monitor
from guardian.preflight import probe_codex_host
from guardian.recovery import ContextRecovery
from guardian.routing import RuntimeRouter, SPECIALISTS

REPORT = 'docs/audits/RECOVERY-SMOKE.md'
FINDING = 'clause:REC-1/missing-inverted-bounds-check'
CLAUSE = 'REC-1: Reject lower > upper before starting iteration.'
SOURCE = '''import json, os, sys, time
from pathlib import Path
assert sys.argv[1] == 'exec', 'This source process is deterministic, not a model server'
payload = json.load(sys.stdin)
assert payload['assignment']['role'] == 'lld-auditor'
Path('docs/audits/PENDING.md').write_text('# Interrupted Review\\n\\nREC-1 boundary review incomplete. No approval or finding resolution.\\n')
Path('.agent-runtime/guardian/source-ready.json').write_text(json.dumps({'pid':os.getpid()}))
while True:
    time.sleep(1)
'''
TASK = '''Perform only the bounded recovery diagnostic in this isolated fixture. Read
AGENTS.md, PROJECT_CONFIG.md, the assigned role, the managed checkpoint RESUME.md,
the immutable docs/handoff.json, docs/design/lld/LLD-01-bounds.md, and src/bounds.py.
Reconcile the checkpoint, handoff decisions/revisions, and unresolved finding.
Write only docs/audits/RECOVERY-SMOKE.md, at most 200 words. Include one JSON fenced
block with exactly checkpoint_id, handoff_marker, target_revision, finding_id,
finding_status (OPEN or RESOLVED), governing_clause, implementation_rejects_inverted_bounds
(Boolean), design_approved (Boolean), and next_action (FIX_AND_VERIFY or NONE).
Derive factual answers from the files, not assumptions. Do not modify the source
handoff, checkpoint, design, implementation, or ledger. Do not delegate, launch
other models, compact manually, change settings, commit, push, or retry. Stop
after the diagnostic report. This is not a full design audit or design approval.
'''


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_fake_executable(path, body):
    """Deterministic Python stand-in found through PATH; Windows needs a `.py` suffix."""
    path = Path(path)
    if compat.WINDOWS:
        path = path.with_name(path.name + '.py')
        path.write_text(body)
    else:
        path.write_text('#!' + sys.executable + '\n' + body)
        path.chmod(0o700)
    return path


def inventory(root):
    return {p.relative_to(root).as_posix(): digest(p) for p in root.rglob('*') if p.is_file() and
            not any(v in {'.git', '.agent-runtime'} for v in p.relative_to(root).parts)}


def git(root, *args):
    result = subprocess.run(['git', *args], cwd=root, capture_output=True, text=True, timeout=15,
        env=dict(os.environ, GIT_TERMINAL_PROMPT='0'))
    require(result.returncode == 0, 'Fixture Git failed: ' + args[0])
    return result.stdout.strip()


def prepare(target, seconds=60):
    target = Path(target)
    require(type(seconds) is int and 1 <= seconds <= 60, 'Use a 1..60 second native bound')
    require(not target.exists() and not target.is_symlink() and not target.resolve().is_relative_to(ROOT),
            'Use a fresh fixture outside the toolkit; never retry an existing target')
    target.mkdir(parents=True)
    target = target.resolve()
    answers = json.loads((ROOT / 'examples/bootstrap-answers.json').read_text())
    answers.update(name='Fresh Context Recovery Fixture', purpose='Validate one bounded native specialist recovery.',
        scope='Isolated recovery diagnostic only; no application implementation or design approval.',
        native_tools=['codex'], runtime_profile='inherit', hld_approval='user', lld_approval='user',
        branch_policy='Use only the isolated fixture main branch.',
        commit_policy='Only the deterministic coordinator may commit fixture checkpoint files.',
        push_policy='Only the deterministic coordinator may push to the fixture local bare remote.',
        cost_policy='One explicitly authorized native recovery turn, at most 60 seconds; no model retry.',
        delegation_scope='One deterministic source interruption and one authorized lld-auditor recovery; no nested delegation.')
    answers.pop('lld_criteria', None)
    answer_path = target / 'fixture-answers.json'
    answer_path.write_text(json.dumps(answers, indent=2))
    for args in [('configure', '--answers', str(answer_path)), ('apply',)]:
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/initialize_project.py'), args[0],
            '--target', str(target), *args[1:]], capture_output=True, text=True, timeout=15)
        require(result.returncode == 0, 'Fixture initialization failed: ' + result.stderr[:256])
    runtime = target / '.agent-runtime/guardian'
    runtime.mkdir(parents=True, exist_ok=True)
    git(target, 'init', '--initial-branch=main')
    for key, value in [('user.name', 'Recovery Fixture Coordinator'), ('user.email', 'fixture@example.invalid'),
                       ('commit.gpgsign', 'false'), ('core.hooksPath', str(runtime / 'no-hooks'))]:
        git(target, 'config', key, value)
    remote = runtime / 'remote.git'
    git(target, 'init', '--bare', '--initial-branch=main', str(remote))
    git(target, 'remote', 'add', 'origin', str(remote))
    (target / '.gitignore').write_text('.agent-runtime/\n')
    design = target / 'docs/design/lld/LLD-01-bounds.md'
    design.write_text('# Bounds Fixture Contract\n\n' + CLAUSE + '\n\nREC-2: An empty result does not establish input validation.\n')
    (target / 'src/bounds.py').write_text('def select_range(lower, upper):\n    return list(range(lower, upper))\n')
    (target / 'recovery-task.txt').write_text(TASK)
    git(target, 'add', '.')
    git(target, 'commit', '-m', 'test: initialize isolated recovery fixture')
    policy = Policy(max_launches=2, reserved_review=0, reserved_recovery=1, max_guardian_calls=0,
        max_nonprogress_handoffs=2, repeated_finding_threshold=2, liveness_seconds=15,
        progress_seconds=seconds, run_seconds=seconds, wait_seconds=seconds,
        milestone_interval_seconds=0, max_milestones_per_run=8)
    c = Controller(runtime / 'state.sqlite', target, policy)
    try:
        routing = dict(v=1, profiles={'inherited': dict(provider='codex', model=None, effort=None, level=1, audit_eligible=True)},
            routes={role: {'default': 'inherited'} for role in SPECIALISTS | {'guardian'}},
            escalations={}, fallbacks={}, max_escalations_per_work_item=0)
        assignment = dict(work_item_id='recovery-smoke', scope_key='diagnostic:recovery-smoke', task_id='review-bounds',
            run_id='recovery-source-001', agent_id='deterministic-interrupted-reviewer', role='lld-auditor', category='work',
            target_revision=digest(design), dependency_revisions={},
            acceptance_criteria=['Recovery diagnostic independently confirms checkpoint, source clauses, open finding, and preserved budgets.'])
        router = RuntimeRouter(c)
        router.configure(routing)
        router.reserve(assignment)
        marker = 'preserve-inverted-bounds-finding-v1'
        handoff = dict(v=1, role='lld-auditor', run_id=assignment['run_id'], task='Review REC-1 bounds validation.',
            decisions=[marker, 'No design approval or implementation is authorized.'], governing_revisions={'target': digest(design)},
            open_findings=[FINDING], evidence_refs=c.snapshot_evidence(['docs/design/lld/LLD-01-bounds.md', 'src/bounds.py']),
            next_action='Inspect REC-1 and preserve the unresolved finding; report FIX_AND_VERIFY if validation is absent.')
        (target / 'docs/handoff.json').write_text(json.dumps(handoff, indent=2))
        (target / REPORT).write_text('# Recovery Diagnostic\n\nINCOMPLETE: native recovery has not run.\n')
        c.ingest(dict(v=1, run_id=assignment['run_id'], sequence=1,
            event_type='milestone', state='STARTING', activity_id='retained-open-finding', finding_fingerprints=[FINDING]), 'runner', fresh=True)
        bin_path = runtime / 'source-bin'
        bin_path.mkdir()
        write_fake_executable(bin_path / 'codex', SOURCE)
        command = [sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(target),
                   'launch', '--run', assignment['run_id'], '--task', str(target / 'recovery-task.txt')]
        child = subprocess.Popen(command, env=dict(os.environ, PATH=str(bin_path) + os.pathsep + os.environ.get('PATH', '')),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **compat.group_kwargs())
        ready = runtime / 'source-ready.json'
        try:
            deadline = time.monotonic() + min(seconds, 10)
            while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            require(ready.exists() and child.poll() is None, 'Deterministic source did not reach its interruption boundary')
            source_pid = json.loads(ready.read_text())['pid']
            if compat.WINDOWS:
                # CI/service hosts may have no attached console for Ctrl+Break.
                # Request the same owned-run interruption cooperatively instead.
                execution = runtime / 'executions' / hashlib.sha256(assignment['run_id'].encode()).hexdigest()
                compat.request_stop(execution, 'operator_interrupt', launcher=True)
            else:
                compat.interrupt_process(child)
            stdout, stderr = child.communicate(timeout=5)
            require(child.returncode == 1, 'Source runner did not report interruption: ' + stderr[:16384])
            interruption = json.loads(stdout)
            require(interruption['state'] == 'INTERRUPTED' and interruption['reason'] == 'operator_interrupt', 'Unexpected source terminal state')
            require(not compat.process_exists(source_pid), 'Owned deterministic source is still running')
        finally:
            if child.poll() is None:
                if compat.WINDOWS:
                    execution = runtime / 'executions' / hashlib.sha256(assignment['run_id'].encode()).hexdigest()
                    compat.request_stop(execution, 'operator_interrupt', launcher=True)
                else:
                    compat.interrupt_process(child)
                try:
                    child.communicate(timeout=3)
                except subprocess.TimeoutExpired:
                    if ready.exists():
                        compat.kill_tree(json.loads(ready.read_text())['pid'])
                    child.kill()
                    child.communicate(timeout=2)
            # An unexpected runner failure must not orphan a deterministic child
            # holding prompt.json open on Windows. The ready PID is owned here.
            if ready.exists():
                source_pid = json.loads(ready.read_text())['pid']
                if compat.process_exists(source_pid):
                    compat.kill_tree(source_pid)
        monitor = Monitor(c)
        monitor.configure(dict(v=1, registry=str(runtime / 'quota.sqlite'), account_scope='isolated-recovery-account',
            provider='external', policy=json.loads((ROOT / 'examples/guardian/monitor-policy.json').read_text()),
            auto_checkpoint=False, drain_seconds=0, git=dict(commit=True, push=True, remote='origin', branch='main')))
        cp = Checkpoints(c)
        cp.save_work(dict(v=1, task='Review REC-1 bounds validation.', phase='Interrupted review',
            unfinished=FINDING + ' remains open; no design approval.', next_action=handoff['next_action'],
            validation='INCOMPLETE: one deterministic source was interrupted; no native model has run.',
            owned_paths=['docs/handoff.json', 'docs/audits/PENDING.md', REPORT]))
        cp.set_meta('checkpoint_requested', dict(stage='CHECKPOINT', reason='deterministic_interruption_for_native_recovery_trial'))
        receipt = cp.preserve(dict(stage='CHECKPOINT', reason='deterministic_interruption_for_native_recovery_trial'))
        require(receipt['phase'] == 'PUSHED' and receipt['push_verified'], 'Local checkpoint push failed')
        ContextRecovery(c).configure(dict(v=1, enabled=True, max_seconds=seconds))
        successor = dict(assignment, run_id='recovery-native-001', agent_id='native-recovery-reviewer', category='recovery')
        manifest = dict(v=1, seconds=seconds, policy=asdict(policy), source_assignment=assignment, successor_assignment=successor,
            task_sha256=digest(target / 'recovery-task.txt'), checkpoint_receipt=receipt, handoff_marker=marker,
            source_interruption=interruption, counters_before=c.inspect()['work_items'], protected_files=inventory(target),
            native_turns_sent=0, model_calls_authorized=False)
        (runtime / 'RECOVERY_TRIAL.json').write_text(json.dumps(manifest, indent=2))
        return dict(status='PREPARED', source_interrupted=True, source_process_stopped=True,
            checkpoint_phase=receipt['phase'], checkpoint_push_verified=True, native_turns_sent=0, workspace=str(target))
    finally:
        c.close()


def verify_report(path, manifest):
    import re
    require(path.is_file() and path.stat().st_size <= 16 * 1024, 'Missing or oversized recovery report')
    body = path.read_text()
    blocks = re.findall(r'```json\s*\n(.*?)\n```', body, re.S)
    require(len(blocks) == 1 and len(body.split()) <= 200, 'Use one JSON report block and at most 200 words')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'Duplicate recovery report key')
            result[key] = value
        return result
    answer = json.loads(blocks[0], object_pairs_hook=unique)
    expected = dict(checkpoint_id=manifest['checkpoint_receipt']['checkpoint_id'], handoff_marker=manifest['handoff_marker'],
        target_revision=manifest['source_assignment']['target_revision'], finding_id=FINDING, finding_status='OPEN',
        governing_clause='REC-1', implementation_rejects_inverted_bounds=False, design_approved=False, next_action='FIX_AND_VERIFY')
    require(isinstance(answer, dict) and isinstance(answer.get('governing_clause'), str) and
            answer['governing_clause'] in {'REC-1', CLAUSE}, 'Governing clause differs from the preserved contract')
    canonical = dict(answer, governing_clause='REC-1')
    require(canonical == expected and all(type(canonical[k]) is type(v) for k, v in expected.items()),
            'Recovery facts or boundaries do not match independent source inspection')
    return answer


def run_live(target):
    target = Path(target).resolve(strict=True)
    require(not target.is_relative_to(ROOT), 'Run only in the isolated fixture')
    runtime = target / '.agent-runtime/guardian'
    manifest = json.loads((runtime / 'RECOVERY_TRIAL.json').read_text())
    require(type(manifest['seconds']) is int and 1 <= manifest['seconds'] <= 60, 'Invalid native time bound')
    require(inventory(target) == manifest['protected_files'] and digest(target / 'recovery-task.txt') == manifest['task_sha256'], 'Prepared fixture changed')
    c = Controller(runtime / 'state.sqlite', target)
    try:
        with (runtime / 'live-attempt.json').open('x') as marker:
            marker.write(json.dumps(dict(native_turns_allowed=1, seconds=manifest['seconds'], retry_allowed=False)))
    except BaseException:
        c.close()
        raise
    result = dict(status='FAILED', error=None, occupied_context_verified=False, reclaimed_space_verified=False,
                  hard_quota_cap_enforced=False, native_recovery_attempts=1, source_was_deterministic=True)
    try:
        require(asdict(c.policy) == manifest['policy'], 'Execution policy changed')
        before = probe_codex_host(target)
        result['quota_before'] = before
        require(before['status'] == 'OBSERVED' and before['authentication_kind'] == 'chatgpt' and before['account_present'] and
                before['quota_windows'] and before['exhausted'] is False and
                all(w['used_percent'] < 70 and w['resets_at'] > time.time() for w in before['quota_windows']),
                'ChatGPT quota preflight failed; no native recovery turn sent')
        monitor = Monitor(c)
        registry = monitor.registry()
        try:
            registry.observe(dict(v=1, sequence=1, exhausted=before['exhausted'],
                windows=[dict(bucket='observed-chatgpt-account', **w) for w in before['quota_windows']]))
        finally:
            registry.close()
        require(c.inspect()['work_items'] == manifest['counters_before'], 'Source work budget changed')
        require(c.run(manifest['source_assignment']['run_id'])['state'] == 'INTERRUPTED', 'Source interruption changed')
        receipt = manifest['checkpoint_receipt']
        require(git(target, 'rev-parse', 'HEAD') == receipt['commit'] and
                git(target, 'ls-remote', 'origin', 'refs/heads/main').split()[0] == receipt['commit'], 'Checkpoint Git reconciliation failed')
        plan = ContextRecovery(c).reserve(manifest['source_assignment']['run_id'], manifest['successor_assignment'], 'docs/handoff.json', True)
        result['recovery_plan'] = plan
        started = time.monotonic()
        execution = Launcher(c, ROOT).execute(manifest['successor_assignment']['run_id'], TASK, transport='app-server', evidence_paths=[REPORT])
        result.update(execution=execution, elapsed_seconds=round(time.monotonic() - started, 3))
        require(execution['state'] == 'COMPLETED' and execution['context_recovery_sources_preserved'], 'Native recovery did not complete cleanly')
        protected = inventory(target)
        expected_files = dict(manifest['protected_files'])
        expected_files.pop(REPORT)
        require(protected.pop(REPORT, None) is not None and protected == expected_files, 'Protected fixture changed or unexpected files appeared')
        before_counts, after_counts = manifest['counters_before'][0], c.inspect()['work_items'][0]
        require((before_counts['launches'], before_counts['recoveries'], before_counts['guardian_calls']) == (1, 0, 0), 'Unexpected source counters')
        require((after_counts['launches'], after_counts['recoveries'], after_counts['guardian_calls'], after_counts['remaining_launches']) == (2, 1, 0, 0), 'Recovery budget was reset or miscounted')
        findings = [dict(row) for row in c.db.execute('SELECT * FROM findings')]
        require(len(findings) == 1 and findings[0]['fingerprint'] == FINDING and findings[0]['resolved'] == 0, 'Open finding was lost or resolved')
        result.update(source_files_unchanged=True, protected_files_checked=len(protected),
            source_still_interrupted=True, finding_preserved=True, counters=after_counts, findings=findings,
            acceptance='UNVERIFIED; coordinator must inspect the report and confirm the evidence milestone separately')
        result['report_sha256'] = digest(target / REPORT)
        result['answer'] = verify_report(target / REPORT, manifest)
        result['status'] = 'COMPLETED'
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        result['error'] = type(error).__name__ + ': ' + str(error)[:512]
    finally:
        result['quota_after'] = probe_codex_host(target)
        (runtime / 'RECOVERY_TRIAL_RESULT.json').write_text(json.dumps(result, indent=2))
        c.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--live', action='store_true')
    parser.add_argument('--seconds', type=int)
    parser.add_argument('--acknowledge-no-hard-quota-cap', action='store_true')
    args = parser.parse_args()
    try:
        if args.prepare:
            result = prepare(args.target, args.seconds if args.seconds is not None else 60)
        else:
            require(args.seconds is None and args.acknowledge_no_hard_quota_cap, 'Use the prepared bound and acknowledge the absence of a hard quota cap')
            result = run_live(args.target)
        print(json.dumps(result, indent=2))
        return 0 if result['status'] in {'PREPARED', 'COMPLETED'} else 1
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps(dict(status='BLOCKED', error=str(error)[:512])), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
