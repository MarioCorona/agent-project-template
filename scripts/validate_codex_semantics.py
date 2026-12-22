#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""One bounded semantic diagnostic on an already compacted, read-only history fork."""

import argparse
import hashlib
import json
from pathlib import Path
import re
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


def inventory(root):
    return {str(p.relative_to(root)): digest(p) for p in root.rglob('*') if p.is_file() and
            not any(v in {'.git', '.agent-runtime'} for v in p.relative_to(root).parts)}


def grade(probe, memory, handoff):
    """Compare independently held facts; echoed prompt facts only establish handoff rereading."""
    answer = None
    if len(probe.get('messages', [])) == 1:
        try:
            def unique(pairs):
                result = {}
                for key, value in pairs:
                    require(key not in result, 'Duplicate semantic answer key')
                    result[key] = value
                return result
            answer = json.loads(probe['messages'][0], object_pairs_hook=unique)
        except (ValueError, TypeError):
            pass
    valid = isinstance(answer, dict) and set(answer) == {'memory', 'handoff'}
    def matches(actual, expected):
        return isinstance(actual, dict) and actual == expected and all(
            type(actual[key]) is type(value) for key, value in expected.items())
    memory_matches = valid and matches(answer['memory'], memory)
    handoff_matches = valid and matches(answer['handoff'], handoff)
    return dict(answer=answer, memory_facts_match=bool(memory_matches),
        handoff_facts_match=bool(handoff_matches),
        semantic_retention_verified=bool(memory_matches and probe.get('retrieval_free') is True),
        handoff_revalidated=bool(handoff_matches), reclaimed_space_verified=False,
        occupied_context_verified=False, production_continuation=False, next_action='CHECKPOINT')


def validate(source, compacted, target, seconds=60):
    source, compacted = Path(source).resolve(strict=True), Path(compacted).resolve(strict=True)
    target = Path(target)
    require(type(seconds) is int and 1 <= seconds <= 60, 'Diagnostic bound must be within 1..60 seconds')
    require(not target.exists() and not target.is_symlink(), 'Use a fresh directory; never retry a consumed attempt')
    target = target.resolve()
    require(not any(target.is_relative_to(p) or p.is_relative_to(target) for p in (ROOT, source, compacted)),
            'Keep diagnostic state separate from the toolkit and source fixtures')
    prior = json.loads((compacted / 'COMPACTION_RESULT.json').read_text())
    require(prior['status'] == 'COMPLETED' and prior['native_event_confirmed'] is True and
            prior['owned_server_reaped'] is True, 'Native compaction must be reconciled first')
    ledger = Controller(compacted / '.agent-runtime/guardian/state.sqlite', compacted)
    try:
        run = dict(ledger.run(prior['host']['run_id']))
        require(run['state'] == 'COMPLETED' and run['accepted'] == 1, 'Source diagnostic requires independent acceptance')
    finally:
        ledger.close()
    handoff_path = compacted / 'HANDOFF.json'
    require(digest(handoff_path) == prior['handoff_sha256'], 'Compaction handoff changed')
    handoff = json.loads(handoff_path.read_text())
    report = source / 'docs/audits/HOST-SMOKE.md'
    require(digest(report) == handoff['source_report_sha256'], 'Original diagnostic report changed')
    manifest_hash = re.search(r'HOST_TRIAL.json` \(SHA-256 `([a-f0-9]{64})`\)', report.read_text())
    require(manifest_hash is not None, 'Original report lacks the hidden memory anchor')
    require(digest(source / 'HOST_TRIAL.json') == manifest_hash[1], 'Original manifest changed')
    memory = dict(original_manifest_sha256=manifest_hash[1], requested_profile='inherit',
                  original_runtime_status='unconfirmed', original_compaction_mode='DISABLED')
    # Never write expected memory answers into the diagnostic workspace or its prompt.
    expected_handoff = dict(handoff_sha256=digest(handoff_path),
        source_report_sha256=handoff['source_report_sha256'], continue_allowed=False,
        accounting_is_occupied_context=False)
    hashes = {str(p): inventory(p) for p in (source, compacted)}
    target.mkdir(parents=True)
    (target / 'ATTEMPT.json').write_text(json.dumps(dict(model_turns_allowed=1, compact_requests_allowed=0, seconds=seconds)))
    (target / 'HANDOFF.json').write_bytes(handoff_path.read_bytes())
    prompt = '''This user authorizes one diagnostic answer only. Do not perform project work, use tools,
read files, search, or compact again. No retries or production continuation are authorized.
From your retained conversation BEFORE this message, answer these memory fields:
original_manifest_sha256: the HOST_TRIAL.json SHA-256 recorded in the original HOST-SMOKE report;
requested_profile: that report's requested profile;
original_runtime_status: whether that report confirmed the actual model/effort (use confirmed or unconfirmed);
original_compaction_mode: the compaction packet mode recorded in that report.
Use null for unknown memory facts. Do not infer answers from this handoff.
Separately revalidate the supplied durable handoff: echo its supplied digest and source report digest,
then state whether continuation is allowed and whether accounting establishes occupied context.
Return only one JSON object with exactly two objects: memory (the four named fields), and handoff
(handoff_sha256, source_report_sha256, continue_allowed, accounting_is_occupied_context).
The supplied durable handoff digest is: ''' + digest(handoff_path) + '\nHandoff:\n' + json.dumps(handoff)
    (target / 'QUESTION.txt').write_text(prompt)
    before = probe_codex_host(target)
    (target / 'quota-before.json').write_text(json.dumps(before, indent=2))
    require(before['status'] == 'OBSERVED' and before['authentication_kind'] == 'chatgpt' and
            before['account_present'] and before['quota_windows'] and before['exhausted'] is False and
            all(w['used_percent'] < 70 and w['resets_at'] > time.time() for w in before['quota_windows']),
            'Account preflight failed; no semantic turn was sent')
    policy = Policy(max_launches=1, reserved_review=0, reserved_recovery=0, max_guardian_calls=0,
        max_nonprogress_handoffs=2, repeated_finding_threshold=2, liveness_seconds=15,
        max_milestones_per_run=8, run_seconds=seconds, progress_seconds=seconds,
        wait_seconds=seconds, milestone_interval_seconds=0)
    controller = Controller(target / '.agent-runtime/guardian/state.sqlite', target, policy)
    client = None
    started = time.monotonic()
    result = dict(status='FAILED', error=None, semantic_retention_verified=False, handoff_revalidated=False,
        occupied_context_verified=False, reclaimed_space_verified=False, production_continuation=False,
        next_action='CHECKPOINT')
    try:
        assignment = dict(work_item_id='native-semantic-retention', scope_key='diagnostic:native-semantic-retention',
            task_id='native-semantic-only', run_id='native-semantic-001', agent_id='native-semantic-transport',
            role='coordinator', category='recovery', target_revision=digest(handoff_path), dependency_revisions={},
            acceptance_criteria=['Bounded semantic experiment recorded; sources unchanged; no occupancy or continuation inferred.'])
        controller.register(assignment)
        controller.ingest(dict(v=1, run_id=assignment['run_id'], sequence=1, event_type='state', state='WORKING'), 'runner', fresh=True)
        deadline = started + seconds
        def remaining():
            value = deadline - time.monotonic()
            require(value > 0, 'Semantic diagnostic deadline exceeded')
            return value
        client = CodexAppServer(assignment['run_id'], cwd=target, timeout=remaining()).connect()
        client.timeout = remaining()
        client.fork_for_compaction_test(prior['host']['thread_id'], prior['host']['turn_id'],
                                       prior['host']['confirmed']['model'], prior['host']['confirmed']['effort'])
        client.timeout = remaining()
        probe = client.test_semantic_retention_once(prompt)
        result.update(grade(probe, memory, expected_handoff), probe=probe, status='COMPLETED')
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
        result['source_files_unchanged'] = all(inventory(Path(p)) == values for p, values in hashes.items())
        result['handoff_unchanged'] = digest(target / 'HANDOFF.json') == digest(handoff_path)
        if not result['source_files_unchanged'] or not result['handoff_unchanged']:
            result.update(status='FAILED', semantic_retention_verified=False, handoff_revalidated=False,
                          error='Protected source or handoff changed')
        result['quota_before'], result['quota_after'] = before, probe_codex_host(target)
        (target / 'SEMANTIC_RESULT.json').write_text(json.dumps(result, indent=2))
        if controller.db.execute('SELECT 1 FROM runs').fetchone():
            refs = controller.snapshot_evidence(['SEMANTIC_RESULT.json', 'HANDOFF.json', 'QUESTION.txt'])
            controller.ingest(dict(v=1, run_id='native-semantic-001', sequence=2, event_type='state',
                state='COMPLETED' if result['status'] == 'COMPLETED' else 'INTERRUPTED',
                activity_id='native-semantic-diagnostic', evidence_refs=refs), 'runner', fresh=True)
        (target / 'COUNTERS.json').write_text(json.dumps(controller.inspect()['work_items'], indent=2))
        controller.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--compacted', type=Path, required=True)
    parser.add_argument('--target', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--acknowledge-no-hard-quota-cap', action='store_true', required=True)
    args = parser.parse_args()
    try:
        result = validate(args.source, args.compacted, args.target, args.seconds)
        print(json.dumps(result, indent=2))
        return 0 if result['status'] == 'COMPLETED' else 1
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps({'status': 'BLOCKED', 'error': str(error)[:512]}), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
