#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""One explicitly authorized native compaction on a read-only diagnostic fork."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from guardian import Controller, Policy
from guardian.codex_host import CodexAppServer
from guardian.controller import require
from guardian.preflight import probe_codex_host


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(source, target, seconds=60):
    source = Path(source).resolve(strict=True)
    target = Path(target)
    require(type(seconds) is int and 1 <= seconds <= 60, 'Diagnostic bound must be within 1..60 seconds')
    require(not target.exists() and not target.is_symlink(), 'Use a fresh diagnostic directory; never retry an existing one')
    target = target.resolve()
    require(not target.is_relative_to(ROOT) and not target.is_relative_to(source), 'Keep diagnostic state outside the toolkit and source fixture')
    source_result = json.loads((source / 'HOST_TRIAL_RESULT.json').read_text())
    execution = source_result['execution']
    require(execution['state'] == 'COMPLETED' and execution['transport'] == 'app-server', 'Source must be a completed App Server trial')
    report = source / 'docs/audits/HOST-SMOKE.md'
    require(digest(report) == source_result['report_sha256'], 'Source diagnostic evidence changed')
    original = Controller(source / '.agent-runtime/guardian/state.sqlite', source)
    try:
        run = dict(original.run(execution['run_id']))
        require(run['state'] == 'COMPLETED' and run['accepted'] == 1, 'Independently reconcile the source handoff first')
    finally:
        original.close()
    target.mkdir(parents=True)
    # Creating this directory and marker consumes the diagnostic attempt before native activity.
    (target / 'ATTEMPT.json').write_text(json.dumps({'native_compaction_requests_allowed': 1, 'seconds': seconds}))
    handoff = dict(v=1, task='Validate only the native compaction lifecycle on an isolated history fork.',
        decisions=['The source report is independently accepted; no design is approved.',
                   'Accounting counters do not establish occupied context.'],
        source_report_sha256=digest(report), source_target_revision=run['target'],
        open_findings=['Occupied-context measurement and semantic conversation retention remain unverified.'],
        next_action='Checkpoint after the diagnostic; do not resume agent work without validated context and source reconciliation.')
    handoff_path = target / 'HANDOFF.json'
    handoff_path.write_text(json.dumps(handoff, indent=2))
    hashes = {str(path.relative_to(source)): digest(path) for path in source.rglob('*') if path.is_file() and
              not any(part in {'.git', '.agent-runtime'} for part in path.relative_to(source).parts)}
    handoff_hash = digest(handoff_path)
    before = probe_codex_host(target)
    (target / 'quota-before.json').write_text(json.dumps(before, indent=2))
    require(before['status'] == 'OBSERVED' and before['authentication_kind'] == 'chatgpt' and before['account_present'] and
            before['quota_windows'] and before['exhausted'] is False and
            all(w['used_percent'] < 70 and w['resets_at'] > time.time() for w in before['quota_windows']),
            'Read-only account preflight failed; no compact request was sent')
    policy = Policy(max_launches=1, reserved_review=0, reserved_recovery=0, max_guardian_calls=0,
        max_nonprogress_handoffs=2, repeated_finding_threshold=2, liveness_seconds=15,
        progress_seconds=seconds, run_seconds=seconds, wait_seconds=seconds,
        milestone_interval_seconds=0, max_milestones_per_run=8)
    controller = Controller(target / '.agent-runtime/guardian/state.sqlite', target, policy)
    client = None
    started = time.monotonic()
    result = dict(status='FAILED', native_event_confirmed=False, occupied_context_verified=False,
        reclaimed_space_verified=False, semantic_revalidation=False, next_action='CHECKPOINT', error=None)
    try:
        assignment = dict(work_item_id='native-compaction-lifecycle', scope_key='diagnostic:native-compaction-lifecycle',
            task_id='native-compaction-only', run_id='native-compaction-001', agent_id='native-compaction-transport',
            role='coordinator', category='recovery', target_revision=handoff_hash, dependency_revisions={},
            acceptance_criteria=['Native compact lifecycle observed; handoff/source preserved; no continuation inferred.'])
        controller.register(assignment)
        controller.ingest(dict(v=1, run_id=assignment['run_id'], sequence=1, event_type='state', state='WORKING'), 'runner', fresh=True)
        deadline = started + seconds
        def remaining():
            value = deadline - time.monotonic()
            require(value > 0, 'Diagnostic deadline exceeded')
            return value
        client = CodexAppServer(assignment['run_id'], cwd=target, timeout=remaining()).connect()
        native = execution['host']
        client.timeout = remaining()
        client.fork_for_compaction_test(native['thread_id'], native['turn_id'],
                                       execution['confirmed']['model'], execution['confirmed']['effort'])
        client.timeout = remaining()
        result.update(client.test_native_compaction_once(), status='COMPLETED')
    except (ValueError, OSError, TimeoutError, KeyError, TypeError) as error:
        result['error'] = type(error).__name__ + ': ' + str(error)[:256]
        if client and client.turn_id and client.turn_status == 'inProgress' and not client.unusable:
            try:
                client.timeout = 0.25
                client.interrupt()
            except (ValueError, OSError, TimeoutError):
                pass
    finally:
        if client:
            result['host'] = client.summary()
            client.close()
            result['owned_server_reaped'] = client.process is not None and client.process.returncode is not None
        result['elapsed_seconds'] = round(time.monotonic() - started, 3)
        after_hashes = {str(path.relative_to(source)): digest(path) for path in source.rglob('*') if path.is_file() and
                        not any(part in {'.git', '.agent-runtime'} for part in path.relative_to(source).parts)}
        unchanged = after_hashes == hashes
        result.update(handoff_unchanged=digest(handoff_path) == handoff_hash, source_files_unchanged=unchanged,
                      handoff_sha256=handoff_hash, source_files_checked=len(hashes), quota_before=before)
        if not result['handoff_unchanged'] or not unchanged:
            result.update(status='FAILED', error='Protected source or handoff changed')
        result['quota_after'] = probe_codex_host(target)
        result_path = target / 'COMPACTION_RESULT.json'
        result_path.write_text(json.dumps(result, indent=2))
        if controller.db.execute('SELECT 1 FROM runs').fetchone():
            refs = controller.snapshot_evidence(['COMPACTION_RESULT.json', 'HANDOFF.json'])
            controller.ingest(dict(v=1, run_id='native-compaction-001', sequence=2, event_type='state',
                state='COMPLETED' if result['status'] == 'COMPLETED' else 'INTERRUPTED',
                activity_id='native-compaction-diagnostic', evidence_refs=refs), 'runner', fresh=True)
        counters = controller.inspect()['work_items']
        (target / 'COUNTERS.json').write_text(json.dumps(counters, indent=2))
        controller.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--target', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--acknowledge-no-hard-quota-cap', action='store_true', required=True)
    args = parser.parse_args()
    try:
        result = validate(args.source, args.target, args.seconds)
        print(json.dumps(result, indent=2))
        return 0 if result['status'] == 'COMPLETED' else 1
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({'status': 'BLOCKED', 'error': str(error)[:512]}), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
