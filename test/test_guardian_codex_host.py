# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Owned App Server protocol, explicit compaction, and launcher bridge without models."""

from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sqlite3
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from src.guardian import Controller, Policy, SupervisionError
from src.guardian.compaction import Compaction
from src.guardian.codex_host import CodexAppServer, usage_sample
from src.guardian.codex_compaction import CompactionCycle
from src.guardian.native_context import SOURCE, SUPPORTED_VERSION, native_context_version
from src.guardian.launcher import Launcher
from src.guardian.monitor import Monitor
from src.guardian.routing import RuntimeRouter
from src.guardian.preflight import probe_codex_host
from fakes import fake_executable, process_alive

ROOT = Path(__file__).resolve().parents[1]

SERVER = '''import json, sys, time
from pathlib import Path
MODE = __MODE__
if '--version' in sys.argv:
    print('codex-cli 0.180.0' if MODE == 'unsupported-version' else 'codex-cli 0.179.0')
    sys.exit(0)
TRACE = Path(__TRACE__)
THREAD = 'thread-owned'
compact_count = 0
work_count = 0
def send(value):
    print(json.dumps(value), flush=True)
def response(message, result):
    send({'id': message['id'], 'result': result})
def note(method, **params):
    send({'method': method, 'params': dict(threadId=THREAD, **params)})
def usage(turn='turn-work', capacity=200000):
    sample = dict(inputTokens=90000, outputTokens=10000, cachedInputTokens=80000, reasoningOutputTokens=0, totalTokens=100000)
    if MODE.startswith('native-') and turn == 'turn-work':
        sample.update(inputTokens=140000, totalTokens=150000)
    total = dict(sample, inputTokens=990000, totalTokens=1000000)
    note('thread/tokenUsage/updated', turnId=turn, tokenUsage=dict(last=sample, total=total, modelContextWindow=capacity))
def compact_items(turn):
    for method in ('item/started', 'item/completed'):
        note(method, turnId=turn, item={'id':'compact-item', 'type':'contextCompaction'})
for raw in sys.stdin:
    message = json.loads(raw)
    with TRACE.open('a') as log:
        log.write(json.dumps(message)+'\\n')
    method = message.get('method')
    if method == 'initialize':
        if MODE == 'initialize-timeout':
            continue
        response(message, {'userAgent': 'synthetic-host'})
    elif method == 'initialized':
        pass
    elif method == 'account/read':
        response(message, {'account':None if MODE=='logged-out' else {'type':'chatgpt', 'email':'private@example.invalid', 'planType':'pro'}})
    elif method == 'account/rateLimits/read':
        if MODE == 'quota-rejected':
            send({'id':message['id'], 'error':{'code':-1, 'message':'private credential detail'}})
        else:
            response(message, {'rateLimits':{'primary':{'windowDurationMins':10080, 'usedPercent':20, 'resetsAt':int(time.time())+604800}}})
    elif method == 'thread/fork':
        params = message['params']
        assert params['sandbox']=='read-only' and params['excludeTurns'] is True
        assert params['lastTurnId'] and params['approvalPolicy']=='never'
        THREAD = 'thread-diagnostic'
        response(message, {'thread':{'id':THREAD}, 'cwd':str(Path.cwd()), 'approvalPolicy':'never',
                           'sandbox':{'type':'workspaceWrite' if MODE=='unsafe-fork' else 'readOnly'},
                           'model':params['model'], 'reasoningEffort':params['config']['model_reasoning_effort']})
    elif method == 'thread/start':
        params = message['params']
        assert params['approvalPolicy']=='never' and params['sandbox']=='workspace-write'
        assert params['developerInstructions']
        response(message, {'thread': {'id': THREAD}, 'model':'reported-model', 'reasoningEffort':'medium',
                           'cwd':str(Path.cwd()), 'approvalPolicy':'never',
                           'sandbox':{'type':'dangerFullAccess' if MODE=='unsafe-policy' else 'workspaceWrite'}})
    elif method == 'turn/start':
        work_count += 1
        work_turn = 'turn-work' if work_count == 1 else 'turn-work-' + str(work_count)
        if MODE == 'continuation-rejected' and work_count > 1:
            send({'id':message['id'], 'error':{'code':-1, 'message':'synthetic continuation rejection'}})
            continue
        if MODE == 'oversized':
            print('x'*70000, flush=True)
            continue
        if MODE == 'malformed':
            print('{broken', flush=True)
            continue
        if MODE == 'duplicate-key':
            print('{"id":3,"id":3,"result":{}}', flush=True)
            continue
        response(message, {'turn': {'id':work_turn, 'status':'inProgress'}})
        note('turn/started', turn={'id':work_turn, 'status':'inProgress'})
        if MODE in ('semantic', 'semantic-tool'):
            note('item/completed', turnId='turn-work', item={'id':'question-1', 'type':'userMessage'})
            if MODE == 'semantic-tool':
                note('item/started', turnId='turn-work', item={'id':'tool-1', 'type':'commandExecution'})
            note('item/completed', turnId='turn-work', item={'id':'answer-1', 'type':'agentMessage', 'text':'{"memory":{},"handoff":{}}'})
            note('turn/completed', turn={'id':'turn-work', 'status':'completed'})
            continue
        if MODE == 'approval':
            send({'id': 99, 'method': 'item/commandExecution/requestApproval', 'params': {'threadId':THREAD}})
            continue
        if MODE == 'reroute':
            note('model/rerouted', turnId='turn-work', toModel='unapproved-model')
            continue
        if MODE == 'disconnect':
            sys.exit(0)
        if MODE != 'native-no-sample':
            usage(work_turn, capacity=100000 if MODE == 'wrong-window' else None if MODE == 'unknown-window' else 200000)
        if MODE == 'auto-compact':
            compact_items('turn-work')
        if MODE not in ('hang', 'interrupt-ack-only'):
            Path('docs').mkdir(exist_ok=True)
            Path('docs/report.md').write_text('Synthetic App Server final evidence, work turn ' + str(work_count) + '.\\n')
            note('turn/completed', turn={'id':work_turn, 'status':'completed'})
            if MODE == 'duplicates':
                note('turn/completed', turn={'id':'turn-work', 'status':'completed'})
                note('turn/started', turn={'id':'turn-work', 'status':'inProgress'})
                send({'method':'turn/completed', 'params':{'threadId':'foreign-thread', 'turn':{'id':'foreign-turn', 'status':'failed'}}})
    elif method == 'turn/interrupt':
        response(message, {})
        if MODE != 'interrupt-ack-only':
            note('turn/completed', turn={'id':'turn-work', 'status':'interrupted'})
    elif method == 'thread/compact/start':
        if MODE == 'compact-rejected':
            send({'id':message['id'], 'error':{'code':-1, 'message':'synthetic rejection'}})
            continue
        response(message, {})
        if MODE == 'compact-ack-only':
            continue
        if MODE == 'compact-disconnect':
            sys.exit(0)
        compact_count += 1
        turn = 'turn-compact-' + str(compact_count)
        note('turn/started', turn={'id':turn, 'status':'inProgress'})
        compact_items(turn)
        if MODE == 'compact-duplicates':
            compact_items(turn)
        if MODE != 'native-no-after':
            usage(turn, capacity=100000 if MODE == 'compact-wrong-window' else 200000)
        note('turn/completed', turn={'id':turn, 'status':'completed'})
'''

COMPACTION_HOST = '''import hashlib, json, os, time
from pathlib import Path
ROOT = Path(__ROOT__)
MODE = __MODE__
seen = set()
injected_read_contention = False
def read_bytes(path):
    global injected_read_contention
    deadline = time.monotonic() + 1
    while True:
        try:
            if MODE == 'read-contention' and path.name == 'request.json' and not injected_read_contention:
                injected_read_contention = True
                raise PermissionError('Synthetic transient Windows read contention')
            return path.read_bytes()
        except (PermissionError, FileNotFoundError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.01)
def read_json(path):
    return json.loads(read_bytes(path))
(ROOT / 'context-host-ready.json').write_text(json.dumps({'pid':os.getpid()}))
while True:
    for path in ROOT.glob('.agent-runtime/guardian/executions/*/compaction-host/request.json'):
        request = read_json(path)
        key = request['request_id']
        if key in seen:
            continue
        seen.add(key)
        # A trusted integration reads the preserved state and supplies actual
        # measurements. These synthetic observations never use token accounting.
        handoff = read_json(ROOT / request['handoff'])
        assert handoff['run_id'] == request['run_id']
        after = request['phase'] == 'revalidate'
        if not after and request['turn_id'] == 'turn-work':
            handoff['open_findings'].append('Boundary finding must survive compaction and continuation.')
            handoff['next_action'] = 'Inspect the boundary finding before finishing the assigned audit.'
            (ROOT / request['handoff']).write_text(json.dumps(handoff))
        more = MODE != 'finished' and (request['turn_id'] == 'turn-work' or after or MODE == 'exhausted')
        occupied = (145000 if MODE == 'ineffective' else 100000) if after else (150000 if more else 100000)
        if MODE == 'checkpoint':
            occupied = 160000
        if MODE == 'not-due':
            occupied = 100000
        if request.get('measurement'):
            occupied = request['measurement']['used_tokens']
            if MODE == 'forge-native' and after:
                occupied = 50000
        result = {k:request[k] for k in ('v', 'request_id', 'run_id', 'thread_id', 'turn_id', 'phase', 'sequence', 'capacity')}
        result.update(used_tokens=occupied, safe_point=MODE != 'unsafe', work_remaining=more,
                      revalidated=after and MODE != 'unvalidated')
        if after:
            pending = request['pending']
            for ref in [pending['handoff_ref']] + pending['evidence_refs']:
                assert hashlib.sha256(read_bytes(ROOT / ref['path'])).hexdigest() == ref['sha256']
            if MODE == 'tampered':
                (ROOT / request['handoff']).write_text(json.dumps(dict(handoff, next_action='Changed after compaction.')))
            if MODE == 'tampered-evidence':
                (ROOT / pending['evidence_refs'][0]['path']).write_text('Changed governing clause.')
            if MODE == 'wrong-after':
                result['turn_id'] = 'foreign-turn'
        if MODE == 'wrong-run':
            result['run_id'] = 'foreign-run'
        if MODE == 'replay':
            result['sequence'] -= 1
        if MODE == 'wrong-capacity':
            result['capacity'] = 400000
        with (ROOT / 'host-exchanges.jsonl').open('a') as log:
            log.write(json.dumps(dict(request=request, response=result, open_findings=handoff['open_findings']))+'\\n')
        if MODE == 'silent':
            continue
        target = path.parent / (key + '.json')
        temporary = target.with_suffix('.tmp-response')
        temporary.write_text(json.dumps(result))
        if MODE == 'oversized-response':
            temporary.write_text('x'*16385)
        if MODE == 'duplicate-response':
            temporary.write_text(json.dumps(result)[:-1] + ', "safe_point":true}')
        if MODE == 'symlink-response':
            target.symlink_to(temporary)
            continue
        temporary.replace(target)
    time.sleep(0.01)
'''


class CodexHostTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()  # Match the controller's resolved workspace.
        self.trace = self.root / 'requests.jsonl'
        self.assignment = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())
        self.run_id = self.assignment['run_id']
        self.policy = Policy(**json.loads((ROOT / 'examples/guardian/policy.json').read_text()))
        self.controller = Controller(self.root / '.agent-runtime/guardian/state.sqlite', self.root, self.policy)
        self.addCleanup(self.controller.close)
        self.router = RuntimeRouter(self.controller)
        self.router.configure(json.loads((ROOT / 'examples/guardian/routing.json').read_text()))
        self.router.reserve(self.assignment)
        self.compactor = Compaction(self.controller)
        self.compactor.configure(json.loads((ROOT / 'examples/guardian/compaction-policy.json').read_text()))
        for name in ('AGENTS.md', 'PROJECT_CONFIG.md', 'docs/agents/README.md', 'docs/agents/runtime-policy.md',
                     'docs/documentation-rules.md', 'docs/agents/lld-auditor.md'):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('Synthetic project instructions.\n')
        (self.root / 'docs/handoff.json').write_text((ROOT / 'examples/guardian/compaction-handoff.json').read_text())

    def fake(self, mode):
        return fake_executable(self.root / 'codex', SERVER.replace('__MODE__', repr(mode)).replace('__TRACE__', repr(str(self.trace))))

    def client(self, mode='success', timeout=0.3):
        # Interpreter start-up is not what short timeouts test; apply them after connect.
        client = CodexAppServer(self.run_id, [self.fake(mode)], self.root, timeout=max(timeout, 2))
        self.addCleanup(client.close)
        client.connect()
        client.timeout = timeout
        return client

    def requests(self):
        return [json.loads(line) for line in self.trace.read_text().splitlines()]

    def started(self, mode='success', timeout=0.3, native_context=False):
        client = self.client(mode, timeout)
        if native_context:
            client.native_context_version = SUPPORTED_VERSION
        client.start_thread('Synthetic independent role instructions.', {'model': None, 'effort': None},
                            self.compactor.native_plan('lld-auditor', 'codex', 200000))
        client.start_turn('Only the assigned synthetic check.')
        deadline = time.monotonic() + 2
        while client.turn_status == 'inProgress' and time.monotonic() < deadline:
            client.poll()
        self.assertEqual(client.turn_status, 'completed')
        return client

    def test_connect_does_not_create_thread_or_turn(self):
        self.client()
        # Initialized is a notification; wait for the fake server to consume it.
        deadline = time.monotonic() + 1
        while len(self.requests()) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual([m['method'] for m in self.requests()], ['initialize', 'initialized'])

    def test_native_identity_settings_and_accounting_have_separate_meanings(self):
        client = self.started()
        summary = client.summary()
        self.assertEqual(summary['run_id'], self.run_id)
        self.assertEqual(summary['confirmed'], {'model': 'reported-model', 'effort': 'medium'})
        self.assertEqual(summary['usage']['total']['totalTokens'], 1000000)
        self.assertEqual(summary['usage']['model_context_window'], 200000)
        self.assertIsNone(summary['usage']['occupied_tokens'])
        self.assertFalse(summary['usage']['occupancy_confirmed'])
        params = next(m['params'] for m in self.requests() if m.get('method') == 'thread/start')
        self.assertNotIn('model', params)
        # SandboxMode in the generated 0.163.0 request schema uses kebab case;
        # the SandboxPolicy response discriminant separately uses camel case.
        self.assertEqual(params['sandbox'], 'workspace-write')
        self.assertEqual(params['config']['model_auto_compact_token_limit'], 150000)
        self.assertNotIn('model_context_window', params['config'])
        with self.assertRaisesRegex(SupervisionError, 'one explicit'):
            client.start_turn('An unauthorized retry')

    def test_duplicate_terminal_events_cannot_reopen_or_cross_threads(self):
        client = self.started('duplicates')
        for _ in range(6):
            client.poll(0.01)
        self.assertEqual(client.turn_id, 'turn-work')
        self.assertEqual(client.turn_status, 'completed')
        self.assertEqual(len(client.completed_turns), 1)

    def test_unknown_capacity_stays_unknown(self):
        client = self.started('unknown-window')
        self.assertIsNone(client.usage['model_context_window'])
        self.assertIsNone(self.compactor.checkpoints.meta('context_observation'))

    def test_malformed_duplicate_keys_and_server_requests_fail_closed(self):
        for mode in ('malformed', 'duplicate-key', 'approval', 'reroute'):
            with self.subTest(mode=mode):
                client = self.client(mode)
                client.start_thread('Synthetic instructions.', {})
                try:
                    client.start_turn('Synthetic task')
                    while True:
                        client.poll()
                except ValueError:
                    pass
                self.assertTrue(client.unusable)
                client.close()

    def test_disconnect_is_not_success_and_does_not_restart(self):
        client = self.client('disconnect')
        client.start_thread('Synthetic instructions.', {})
        client.start_turn('Synthetic task')
        with self.assertRaisesRegex(ValueError, 'disconnected'):
            while client.turn_status == 'inProgress':
                client.poll()
        self.assertTrue(client.unusable)
        self.assertEqual(sum(m.get('method') == 'turn/start' for m in self.requests()), 1)

    def test_interrupt_waits_for_terminal_event_not_just_ack(self):
        client = self.client('hang')
        client.start_thread('Synthetic instructions.', {})
        client.start_turn('Synthetic task')
        self.assertEqual(client.interrupt(), 'interrupted')
        request = next(m for m in self.requests() if m.get('method') == 'turn/interrupt')
        self.assertEqual(request['params'], {'threadId': 'thread-owned', 'turnId': 'turn-work'})

    def test_interrupt_ack_without_terminal_confirmation_expires(self):
        client = self.client('interrupt-ack-only', timeout=0.1)
        client.start_thread('Synthetic instructions.', {})
        client.start_turn('Synthetic task')
        with self.assertRaisesRegex(ValueError, 'not confirmed'):
            client.interrupt()
        self.assertEqual(client.turn_status, 'inProgress')

    def compact(self, client, revalidate=lambda: True, measure=lambda: 100000, safe=True):
        return client.compact(self.compactor, 'native-context', 'lld-auditor', self.run_id,
                              1, 150000, 200000, 'docs/handoff.json', safe, measure, revalidate)

    def test_explicit_compaction_combines_native_event_with_host_revalidation(self):
        client = self.started()
        before = dict(self.controller.run(self.run_id))
        result = self.compact(client)
        self.assertEqual(result['action'], 'CONTINUE')
        self.assertEqual(result['attempts'], 1)
        self.assertEqual(len(client.compactions), 1)
        self.assertTrue(client.summary()['semantic_revalidation'])
        self.assertEqual(dict(self.controller.run(self.run_id)), before)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM progress').fetchone()[0], 0)

    def test_duplicate_compaction_items_consume_one_attempt(self):
        client = self.started('compact-duplicates')
        self.assertEqual(self.compact(client)['action'], 'CONTINUE')
        self.assertEqual(len(client.compactions), 1)

    def test_native_adapter_cannot_exceed_controller_compaction_allowance(self):
        client = self.started()
        for sequence in (1, 3):
            result = client.compact(self.compactor, 'native-context', 'lld-auditor', self.run_id,
                sequence, 150000, 200000, 'docs/handoff.json', True, lambda: 100000, lambda: True)
            self.assertEqual(result['action'], 'CONTINUE')
        blocked = client.compact(self.compactor, 'native-context', 'lld-auditor', self.run_id,
            5, 150000, 200000, 'docs/handoff.json', True, lambda: 100000, lambda: True)
        self.assertEqual(blocked['action'], 'CHECKPOINT')
        self.assertEqual(blocked['attempts'], 2)
        self.assertEqual(len(client.compactions), 2)
        self.assertEqual(sum(m.get('method') == 'thread/compact/start' for m in self.requests()), 2)

    def test_native_completion_does_not_replace_semantic_revalidation(self):
        client = self.started()
        self.assertEqual(self.compact(client, revalidate=lambda: False)['action'], 'CHECKPOINT')
        self.assertFalse(Monitor(self.controller).status()['admission'])

    def test_compaction_requires_safe_point_and_bound_assignment(self):
        client = self.started()
        self.assertEqual(self.compact(client, safe=False)['action'], 'WAIT_FOR_SAFE_POINT')
        self.assertNotIn('thread/compact/start', [m.get('method') for m in self.requests()])
        with self.assertRaisesRegex(ValueError, 'bound run'):
            client.compact(self.compactor, 'other', 'lld-auditor', 'other-run', 1, 150000, 200000,
                           'docs/handoff.json', True, lambda: 100000, lambda: True)

    def test_rejection_disconnect_or_ack_only_latches_checkpoint_without_retry(self):
        for mode in ('compact-rejected', 'compact-disconnect', 'compact-ack-only'):
            with self.subTest(mode=mode):
                # Each fault gets its own independent ledger/assignment, not a reset allowance.
                with TemporaryDirectory() as path:
                    root = Path(path)
                    controller = Controller(root / 'state.sqlite', root, self.policy)
                    try:
                        controller.register(self.assignment)
                        compactor = Compaction(controller)
                        compactor.configure(json.loads((ROOT / 'examples/guardian/compaction-policy.json').read_text()))
                        (root / 'docs').mkdir()
                        (root / 'docs/handoff.json').write_text((ROOT / 'examples/guardian/compaction-handoff.json').read_text())
                        client = CodexAppServer(self.run_id, [self.fake(mode)], root, timeout=2).connect()
                        client.timeout = 0.1
                        try:
                            client.start_thread('Synthetic instructions.', {})
                            client.start_turn('Synthetic task')
                            while client.turn_status == 'inProgress':
                                client.poll()
                            with self.assertRaises((ValueError, TimeoutError)):
                                client.compact(compactor, 'fault-context', 'lld-auditor', self.run_id,
                                    1, 150000, 200000, 'docs/handoff.json', True, lambda: 100000, lambda: True)
                            state = compactor.inspect('fault-context')
                            self.assertTrue(state['blocked'])
                            self.assertEqual(state['attempts'], 1)
                            self.assertEqual(state['action'], 'CHECKPOINT')
                        finally:
                            client.close()
                    finally:
                        controller.close()

    def launch(self, mode='success'):
        return Launcher(self.controller, ROOT).execute(self.run_id, 'Synthetic task', self.fake(mode),
            evidence_paths=['docs/report.md'], context_window_tokens=200000,
            compaction_handoff='docs/handoff.json', transport='app-server')

    def compaction_host(self, mode='success'):
        executable = fake_executable(self.root / 'context-host', COMPACTION_HOST
            .replace('__ROOT__', repr(str(self.root))).replace('__MODE__', repr(mode)))
        process = subprocess.Popen([sys.executable, executable], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        def close():
            process.terminate()
            process.communicate(timeout=3)
        self.addCleanup(close)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and process.poll() is None:
            try:
                ready = json.loads((self.root / 'context-host-ready.json').read_text())
                if ready.get('pid') == process.pid:
                    return process
            except (OSError, ValueError):
                pass
            time.sleep(0.01)
        self.fail('Simulated compaction host did not become ready')

    def launch_cycle(self, mode='success', native='success', context_source='external'):
        host = self.compaction_host(mode)
        result = Launcher(self.controller, ROOT).execute(self.run_id, 'Synthetic task', self.fake(native),
            evidence_paths=['docs/report.md'], context_window_tokens=200000,
            compaction_handoff='docs/handoff.json', transport='app-server', compaction_host=True,
            context_source=context_source)
        if host.poll() is not None:
            result['simulated_host_failure'] = host.communicate(timeout=3)[1].decode('utf-8', errors='replace')
        return result

    def test_versioned_native_reporting_uses_active_context_instead_of_cumulative_usage(self):
        client = self.started(native_context=True)
        sample = client.current_context()
        self.assertEqual(sample['used_tokens'], 100000)
        self.assertEqual(client.usage['total']['totalTokens'], 1000000)
        self.assertEqual(sample['capacity'], 200000)
        self.assertEqual(sample['source'], SOURCE)
        self.assertEqual(sample['kind'], 'native_reported_active_context')
        self.assertFalse(sample['independently_verified'])
        self.assertIsNone(client.usage['occupied_tokens'])

    def test_native_reporting_refuses_stale_or_other_turn_measurements(self):
        client = self.started(native_context=True)
        client.context_sample_at -= 121
        with self.assertRaisesRegex(ValueError, 'Fresh native context'):
            client.current_context()
        client.context_sample_at = time.monotonic()
        client.context_sample['turn_id'] = 'other-turn'
        with self.assertRaisesRegex(ValueError, 'Fresh native context'):
            client.current_context()
        client.context_sample['turn_id'] = client.turn_id
        client.context_sample['thread_id'] = 'other-thread'
        with self.assertRaisesRegex(ValueError, 'Fresh native context'):
            client.current_context()

    def test_unsupported_native_version_rejects_before_execution_claim(self):
        with self.assertRaisesRegex(ValueError, 'unsupported versions'):
            Launcher(self.controller, ROOT).execute(self.run_id, 'Synthetic task', self.fake('unsupported-version'),
                transport='app-server', context_source='codex-native')
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0)

    def test_native_version_probe_creates_no_native_thread_or_turn(self):
        self.assertEqual(native_context_version(self.fake('success')), SUPPORTED_VERSION)
        self.assertFalse(self.trace.exists())

    def test_native_context_drives_the_automatic_cycle_through_real_process_boundaries(self):
        result = self.launch_cycle(native='native-cycle', context_source='codex-native')
        self.assertEqual(result['state'], 'COMPLETED', result)
        control = result['host']['compaction_control']
        self.assertEqual(control['occupancy']['source'], SOURCE)
        self.assertFalse(control['occupancy']['independently_verified'])
        self.assertEqual(control['continuations'], 1)
        exchanges = [json.loads(line) for line in (self.root / 'host-exchanges.jsonl').read_text().splitlines()]
        self.assertEqual([e['request']['measurement']['used_tokens'] for e in exchanges], [150000, 100000, 100000])
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)

    def test_host_cannot_substitute_its_own_numbers_for_native_context(self):
        result = self.launch_cycle('forge-native', 'native-cycle', context_source='codex-native')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['host']['compaction_control']['action'], 'CHECKPOINT')
        self.assertEqual(sum(m.get('method') == 'turn/start' for m in self.requests()), 1)

    def test_missing_post_compaction_native_report_cannot_reuse_work_turn_sample(self):
        result = self.launch_cycle(native='native-no-after', context_source='codex-native')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['host']['compaction_control']['attempts'], 1)
        self.assertEqual(result['final_evidence'], [])
        self.assertEqual(sum(m.get('method') == 'turn/start' for m in self.requests()), 1)

    def test_missing_initial_native_report_stays_unknown_and_prevents_compaction(self):
        result = self.launch_cycle(native='native-no-sample', context_source='codex-native')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertIsNone(result['host']['context_reporting']['measurement'])
        self.assertNotIn('thread/compact/start', [m.get('method') for m in self.requests()])

    def assert_cycle_checkpoint(self, mode, attempts, native='success'):
        result = self.launch_cycle(mode, native)
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertFalse(Monitor(self.controller).status()['admission'])
        self.assertEqual(result['final_evidence'], [])
        methods = [m.get('method') for m in self.requests()]
        self.assertEqual(methods.count('thread/compact/start'), attempts)
        self.assertEqual(methods.count('turn/start'), 1)
        self.assertEqual(result['host']['compaction_control']['action'], 'CHECKPOINT')
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)
        self.assertFalse(process_alive(result['pid']))
        return result

    def test_automatic_cycle_compacts_revalidates_and_continues_same_claim(self):
        before = (self.root / 'docs/handoff.json').read_bytes()
        result = self.launch_cycle()
        self.assertEqual(result['state'], 'COMPLETED', result)
        control = result['host']['compaction_control']
        self.assertEqual(control['action'], 'COMPLETED')
        self.assertEqual(control['attempts'], 1)
        self.assertEqual(control['continuations'], 1)
        self.assertEqual(control['occupancy']['used_tokens'], 100000)
        self.assertEqual(result['host']['native_compactions'], 1)
        self.assertTrue(result['host']['semantic_revalidation'])
        self.assertIsNone(result['host']['usage']['occupied_tokens'])
        methods = [m.get('method') for m in self.requests()]
        self.assertEqual(methods.count('thread/start'), 1)
        self.assertEqual(methods.count('turn/start'), 2)
        self.assertEqual(methods.count('thread/compact/start'), 1)
        self.assertLess(methods.index('thread/compact/start'), len(methods) - 1)
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)
        self.assertEqual(self.controller.run(self.run_id)['accepted'], 0)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM progress').fetchone()[0], 0)
        final_handoff = json.loads((self.root / 'docs/handoff.json').read_text())
        self.assertEqual(final_handoff['decisions'], json.loads(before)['decisions'])
        self.assertIn('Boundary finding must survive compaction and continuation.', final_handoff['open_findings'])
        self.assertIn('work turn 2', (self.root / 'docs/report.md').read_text())
        self.assertEqual(len(result['final_evidence']), 1)
        exchanges = [json.loads(line) for line in (self.root / 'host-exchanges.jsonl').read_text().splitlines()]
        self.assertEqual([e['request']['phase'] for e in exchanges], ['boundary', 'revalidate', 'boundary'])
        self.assertTrue(all(e['open_findings'] == final_handoff['open_findings'] for e in exchanges))
        state = self.compactor.inspect('app-server:' + self.run_id)
        self.assertEqual(state['attempts'], 1)
        self.assertFalse(state['blocked'])

    def test_automatic_cycle_rejects_missing_semantic_ack(self):
        self.assert_cycle_checkpoint('unvalidated', 1)

    def test_automatic_cycle_rejects_ineffective_compaction(self):
        self.assert_cycle_checkpoint('ineffective', 1)

    def test_automatic_cycle_rechecks_durable_handoff_hash(self):
        self.assert_cycle_checkpoint('tampered', 1)

    def test_automatic_cycle_rechecks_governing_evidence_hash(self):
        source = self.root / 'docs/governing.md'
        source.write_text('Exact governing clause.')
        path = self.root / 'docs/handoff.json'
        handoff = json.loads(path.read_text())
        handoff['evidence_refs'] = self.controller.snapshot_evidence(['docs/governing.md'])
        path.write_text(json.dumps(handoff))
        self.assert_cycle_checkpoint('tampered-evidence', 1)

    def test_automatic_cycle_requires_matching_post_compaction_ack(self):
        self.assert_cycle_checkpoint('wrong-after', 1)

    def test_automatic_cycle_rejects_foreign_run(self):
        self.assert_cycle_checkpoint('wrong-run', 0)

    def test_automatic_cycle_rejects_replayed_observation(self):
        self.assert_cycle_checkpoint('replay', 0)

    def test_automatic_cycle_rejects_changed_capacity(self):
        self.assert_cycle_checkpoint('wrong-capacity', 0)

    def test_automatic_cycle_requires_safe_boundary(self):
        self.assert_cycle_checkpoint('unsafe', 0)

    def test_automatic_cycle_bounds_host_response_size(self):
        self.assert_cycle_checkpoint('oversized-response', 0)

    def test_automatic_cycle_rejects_duplicate_host_response_keys(self):
        self.assert_cycle_checkpoint('duplicate-response', 0)

    def test_automatic_cycle_rejects_symlink_host_response(self):
        self.assert_cycle_checkpoint('symlink-response', 0)

    def test_automatic_cycle_finished_work_needs_no_extra_model_operation(self):
        result = self.launch_cycle('finished')
        self.assertEqual(result['state'], 'COMPLETED', result)
        methods = [m.get('method') for m in self.requests()]
        self.assertEqual(methods.count('turn/start'), 1)
        self.assertNotIn('thread/compact/start', methods)
        self.assertEqual(result['host']['compaction_control']['attempts'], 0)

    def test_automatic_cycle_option_rejects_exec_before_consuming_claim(self):
        with self.assertRaisesRegex(ValueError, 'configured Codex host transport'):
            Launcher(self.controller, ROOT).execute(self.run_id, 'Synthetic task', self.fake('success'),
                context_window_tokens=200000, compaction_handoff='docs/handoff.json', compaction_host=True)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0)

    def test_automatic_cycle_prioritizes_context_checkpoint(self):
        self.assert_cycle_checkpoint('checkpoint', 0)

    def test_automatic_cycle_does_not_invent_a_continuation_below_threshold(self):
        self.assert_cycle_checkpoint('not-due', 0)

    def test_automatic_cycle_native_failure_does_not_retry(self):
        self.assert_cycle_checkpoint('success', 1, native='compact-rejected')

    def test_automatic_cycle_failed_continuation_cannot_retry_or_reclaim_budget(self):
        result = self.launch_cycle(native='continuation-rejected')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        methods = [m.get('method') for m in self.requests()]
        self.assertEqual(methods.count('thread/start'), 1)
        self.assertEqual(methods.count('turn/start'), 2)
        self.assertEqual(methods.count('thread/compact/start'), 1)
        self.assertEqual(result['host']['compaction_control']['action'], 'CHECKPOINT')
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)
        self.assertEqual(result['final_evidence'], [])

    def test_successful_compaction_grants_only_one_continuation_permit(self):
        client = self.started()
        self.compact(client)
        client.continue_after_compaction('Finish only the original synthetic assignment.')
        with self.assertRaisesRegex(ValueError, 'new verified compaction'):
            client.continue_after_compaction('Unauthorized extra continuation.')
        with self.assertRaisesRegex(ValueError, 'one explicit model turn'):
            client.start_turn('Unauthorized retry.')
        self.assertEqual(sum(m.get('method') == 'turn/start' for m in self.requests()), 2)

    def test_automatic_cycle_rejects_native_capacity_change_during_compaction(self):
        self.assert_cycle_checkpoint('success', 1, native='compact-wrong-window')

    def test_automatic_cycle_missing_host_observation_expires_and_stays_unknown(self):
        client = self.started()
        cycle = CompactionCycle(self.controller, client, self.root,
            self.compactor.native_plan('lld-auditor', 'codex', 200000), 'docs/handoff.json',
            lambda: False, lambda: None, timeout=0.03)
        with self.assertRaisesRegex(ValueError, 'deadline exceeded'):
            cycle.boundary()
        self.assertIsNone(client.compaction_control['occupancy'])
        self.assertEqual(client.compaction_control['action'], 'CHECKPOINT')
        self.assertFalse(Monitor(self.controller).status()['admission'])
        self.assertNotIn('thread/compact/start', [m.get('method') for m in self.requests()])

    def test_automatic_cycle_keeps_unsupervised_native_compaction_blocked(self):
        self.assert_cycle_checkpoint('success', 0, native='auto-compact')

    def test_automatic_cycle_exhaustion_preserves_attempts_and_launch_budget(self):
        result = self.launch_cycle('exhausted')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        methods = [m.get('method') for m in self.requests()]
        self.assertEqual(methods.count('thread/compact/start'), 2, result)
        self.assertEqual(methods.count('turn/start'), 3, result)
        state = self.compactor.inspect('app-server:' + self.run_id)
        self.assertEqual(state['attempts'], 2)
        self.assertTrue(state['blocked'])
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)
        self.assertEqual(result['final_evidence'], [])

    def test_automatic_cycle_survives_transient_simulated_host_read_contention(self):
        result = self.launch_cycle('read-contention')
        self.assertEqual(result['state'], 'COMPLETED', result)
        self.assertEqual(result['host']['compaction_control']['attempts'], 1, result)
        self.assertEqual([m.get('method') for m in self.requests()].count('turn/start'), 2)

    def test_automatic_cycle_wait_keeps_parent_deadline_and_cooperative_stop(self):
        self.controller.policy = replace(self.policy, run_seconds=1)
        result = self.launch_cycle('silent')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['reason'], 'run_timeout')
        self.assertEqual(result['host']['compaction_control']['action'], 'CHECKPOINT')
        self.assertNotIn('thread/compact/start', [m.get('method') for m in self.requests()])
        self.assertFalse(process_alive(result['pid']))

    def test_host_transport_dispatches_codex_to_the_app_server_bridge(self):
        result = Launcher(self.controller, ROOT).execute(self.run_id, 'Synthetic task', self.fake('success'),
            evidence_paths=['docs/report.md'], context_window_tokens=200000,
            compaction_handoff='docs/handoff.json', transport='host')
        self.assertEqual(result['state'], 'COMPLETED', result)
        self.assertEqual(result['transport'], 'host')
        self.assertEqual(result['host']['thread_id'], 'thread-owned')

    def test_launcher_app_server_transport_preserves_existing_evidence_contract(self):
        result = self.launch()
        self.assertEqual(result['state'], 'COMPLETED', result)
        self.assertEqual(result['transport'], 'app-server')
        self.assertEqual(result['host']['thread_id'], 'thread-owned')
        self.assertEqual(result['confirmed']['model'], 'reported-model')
        self.assertEqual(result['acceptance'], 'UNVERIFIED')
        self.assertEqual(result['final_evidence'][0]['path'], 'docs/report.md')
        self.assertEqual(self.controller.run(self.run_id)['accepted'], 0)
        self.assertIsNone(self.compactor.checkpoints.meta('context_observation'))
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)
        with self.assertRaisesRegex(ValueError, 'already claimed|STARTING'):
            self.launch()

    def test_bridge_native_compaction_requires_checkpoint_without_a_host_ack(self):
        result = self.launch('auto-compact')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['reason'], 'app_server_checkpoint')
        self.assertEqual(result['host']['native_compactions'], 1)
        self.assertIsNone(result['compaction']['confirmed'])
        self.assertFalse(Monitor(self.controller).status()['admission'])
        self.assertEqual(result['final_evidence'], [])
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)

    def test_bridge_window_mismatch_is_not_silently_accepted(self):
        result = self.launch('wrong-window')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertFalse(Monitor(self.controller).status()['admission'])
        self.assertEqual(result['final_evidence'], [])

    def test_bridge_disconnect_latches_project_even_without_account_binding(self):
        result = self.launch('disconnect')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertFalse(Monitor(self.controller).status()['admission'])
        self.assertTrue(Monitor(self.controller).resume_project(True)['admission'])
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)

    def test_runtime_deadline_requests_native_interrupt_before_group_cleanup(self):
        self.controller.policy = replace(self.policy, run_seconds=1)
        result = self.launch('hang')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['reason'], 'run_timeout')
        self.assertIn('turn/interrupt', [m.get('method') for m in self.requests()])
        self.assertFalse(process_alive(result['pid']))

    def test_usage_validation_rejects_invalid_counters(self):
        for value in (None, {}, {'last': {'inputTokens': True}, 'total': {}}):
            with self.assertRaises(ValueError):
                usage_sample(value)

    def test_observed_postcompact_total_is_not_rewritten_as_billing_or_occupancy(self):
        # The live 0.163.0 diagnostic reported this shape after native compaction.
        value = dict(last=dict(inputTokens=0, outputTokens=0, cachedInputTokens=0,
                               reasoningOutputTokens=0, totalTokens=8603),
                     total=dict(inputTokens=179786, outputTokens=1555, cachedInputTokens=160000,
                                reasoningOutputTokens=63, totalTokens=181341), modelContextWindow=475000)
        sample = usage_sample(value)
        self.assertEqual(sample['last']['totalTokens'], 8603)
        self.assertEqual(sample['last']['inputTokens'], 0)
        self.assertEqual(sample['total']['totalTokens'], 181341)
        self.assertIsNone(sample['occupied_tokens'])
        self.assertFalse(sample['occupancy_confirmed'])

    def test_native_policy_mismatch_prevents_a_model_turn(self):
        client = self.client('unsafe-policy')
        with self.assertRaisesRegex(ValueError, 'sandbox/approval'):
            client.start_thread('Synthetic instructions.', {})
        self.assertNotIn('turn/start', [m.get('method') for m in self.requests()])

    def test_initialize_deadline_closes_owned_process_and_cannot_reconnect(self):
        client = CodexAppServer(self.run_id, [self.fake('initialize-timeout')], self.root, timeout=0.1)
        with self.assertRaises(TimeoutError):
            client.connect()
        self.assertIsNotNone(client.process.poll())
        with self.assertRaisesRegex(ValueError, 'cannot be restarted'):
            client.connect()
        client.close()

    def test_protocol_line_and_total_output_limits_fail_closed(self):
        client = self.client('oversized')
        client.start_thread('Synthetic instructions.', {})
        with self.assertRaisesRegex(ValueError, '64 KiB'):
            client.start_turn('Synthetic task')
        self.assertTrue(client.unusable)
        second = self.client()
        with patch('src.guardian.codex_host.MAX_OUTPUT', second.output_bytes + 16):
            with self.assertRaisesRegex(ValueError, 'output exceeds'):
                second.start_thread('Synthetic instructions.', {})

    def test_compaction_callback_failure_retains_the_consumed_attempt(self):
        client = self.started()
        def unavailable():
            raise RuntimeError('Synthetic host measurement unavailable')
        with self.assertRaises(RuntimeError):
            self.compact(client, measure=unavailable)
        state = self.compactor.inspect('native-context')
        self.assertEqual(state['attempts'], 1)
        self.assertTrue(state['blocked'])
        self.assertFalse(client.summary()['semantic_revalidation'])

    def test_cli_opt_in_transport_survives_process_boundary(self):
        self.fake('success')
        task = self.root / 'task.txt'
        task.write_text('Perform only the assigned synthetic check.\n')
        command = [sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(self.root)]
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ.get('PATH', ''))
        result = subprocess.run(command + ['launch', '--transport', 'app-server', '--run', self.run_id,
            '--task', str(task), '--evidence', 'docs/report.md', '--context-window-tokens', '200000',
            '--compaction-handoff', 'docs/handoff.json'], env=env, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        observed = json.loads(result.stdout)
        self.assertEqual(observed['state'], 'COMPLETED')
        self.assertEqual(observed['host']['run_id'], self.run_id)
        self.assertEqual(Launcher(self.controller, ROOT).observation(self.run_id), observed)

    def test_cli_automatic_compaction_cycle_with_separate_simulated_host_process(self):
        self.fake('native-cycle')
        self.compaction_host()
        task = self.root / 'task.txt'
        task.write_text('Perform only the assigned synthetic check.\n')
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ.get('PATH', ''))
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(self.root),
            'launch', '--transport', 'host', '--run', self.run_id, '--task', str(task),
            '--evidence', 'docs/report.md', '--context-window-tokens', '200000',
            '--compaction-handoff', 'docs/handoff.json', '--compaction-host', '--context-source', 'codex-native'],
            env=env, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        observed = json.loads(result.stdout)
        self.assertEqual(observed['state'], 'COMPLETED', observed)
        self.assertEqual(observed['host']['compaction_control']['continuations'], 1)
        self.assertEqual(observed['host']['compaction_control']['occupancy']['source'], SOURCE)
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)

    def test_bridge_uses_the_parent_ledger_instead_of_opening_a_new_one(self):
        database = self.root / 'alternate.sqlite'
        destination = sqlite3.connect(database)
        try:
            self.controller.db.backup(destination)
        finally:
            destination.close()
        parent = Controller(database, self.root)
        try:
            result = Launcher(parent, ROOT).execute(self.run_id, 'Synthetic task', self.fake('success'),
                evidence_paths=['docs/report.md'], context_window_tokens=200000,
                compaction_handoff='docs/handoff.json', transport='app-server')
            self.assertEqual(result['state'], 'COMPLETED', result)
            self.assertIsNotNone(Compaction(parent).checkpoints.meta('native_host:' + self.run_id))
            self.assertIsNone(self.compactor.checkpoints.meta('native_host:' + self.run_id))
            self.assertEqual(parent.inspect()['work_items'][0]['launches'], 1)
        finally:
            parent.close()

    def configure_preservation(self):
        # File preservation uses the real writer; this fixture grants no Git authority.
        subprocess.run(['git', 'init', '--initial-branch=main', str(self.root)], check=True, capture_output=True)
        policy = json.loads((ROOT / 'examples/guardian/monitor-policy.json').read_text())
        binding = dict(v=1, registry=str(self.root / 'account.sqlite'), account_scope='synthetic-host',
            provider='external', policy=policy, auto_checkpoint=True, drain_seconds=0,
            git=dict(commit=False, push=False, remote='origin', branch='main'))
        monitor = Monitor(self.controller)
        monitor.configure(binding)
        registry = monitor.registry()
        try:
            registry.observe(dict(v=1, sequence=1, exhausted=False, windows=[dict(bucket='shared',
                duration_minutes=10080, resets_at=int(time.time()) + 604800, used_percent=20)]))
        finally:
            registry.close()
        self.compactor.checkpoints.save_work(dict(v=1, task='Synthetic review', phase='Review incomplete',
            unfinished='Recorded finding still requires independent review.', next_action='Re-read the saved finding.',
            validation='NOT RUN: independent verification.', owned_paths=['docs/handoff.json']))

    def test_bridge_failure_drives_automatic_preservation_after_stopping_writers(self):
        self.configure_preservation()
        result = self.launch('auto-compact')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['checkpoint']['phase'], 'FILES_SAVED', result)
        self.assertIn('Re-read the saved finding.', (self.root / 'CLAUDE.md').read_text())
        self.assertIn('INTERRUPTED', (self.root / 'docs/operations/guardian/RESUME.md').read_text())
        self.assertFalse(process_alive(result['pid']))

    def test_automatic_cycle_failure_preserves_checkpoint_and_boundary_findings(self):
        self.configure_preservation()
        result = self.launch_cycle('unvalidated')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['checkpoint']['phase'], 'FILES_SAVED', result)
        self.assertIn('Re-read the saved finding.', (self.root / 'CLAUDE.md').read_text())
        self.assertIn('INTERRUPTED', (self.root / 'docs/operations/guardian/RESUME.md').read_text())
        handoff = json.loads((self.root / 'docs/handoff.json').read_text())
        self.assertIn('Boundary finding must survive compaction and continuation.', handoff['open_findings'])
        self.assertEqual(result['host']['compaction_control']['attempts'], 1)
        self.assertEqual(result['final_evidence'], [])
        self.assertFalse(process_alive(result['pid']))

    def test_preflight_reads_auth_and_quota_without_threads_or_private_details(self):
        result = probe_codex_host(self.root, [self.fake('success')], timeout=1)
        self.assertEqual(result['status'], 'OBSERVED')
        self.assertEqual(result['authentication_kind'], 'chatgpt')
        self.assertTrue(result['quota_read_succeeded'])
        self.assertFalse(result['inference_verified'])
        self.assertEqual(result['model_calls'], 0)
        self.assertEqual(result['occupied_context_status'], 'UNAVAILABLE')
        self.assertNotIn('private@example.invalid', json.dumps(result))
        self.assertEqual([m['method'] for m in self.requests()],
                         ['initialize', 'initialized', 'account/read', 'account/rateLimits/read'])
        self.assertEqual(self.requests()[2]['params'], {'refreshToken': False})

    def test_failed_preflight_preserves_unknowns_and_hides_provider_errors(self):
        result = probe_codex_host(self.root, [self.fake('quota-rejected')], timeout=1)
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertFalse(result['quota_read_succeeded'])
        self.assertEqual(result['quota_windows'], [])
        self.assertNotIn('private credential detail', json.dumps(result))
        self.assertEqual(result['model_calls'], 0)

    def test_preflight_cli_needs_no_ledger_and_creates_no_runtime_files(self):
        self.fake('success')
        workspace = self.root / 'uninitialized'
        workspace.mkdir()
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ.get('PATH', ''))
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(workspace),
                                 'probe-codex-host', '--timeout', '1'], env=env, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        self.assertEqual(json.loads(result.stdout)['threads_created'], 0)
        self.assertEqual(list(workspace.iterdir()), [])

    def test_trial_preparation_and_single_fake_live_attempt(self):
        from scripts.validate_codex_host import prepare, run_live
        target = self.root / 'trial'
        prepared = prepare(target, 3)
        self.assertEqual(prepared['model_calls'], 0)
        self.assertFalse(self.trace.exists())
        executable = Path(self.fake('success'))
        executable.write_text(executable.read_text().replace("Path('docs/report.md')", "Path('docs/audits/HOST-SMOKE.md')"))
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ.get('PATH', ''))
        with patch.dict(os.environ, env):
            result = run_live(target)
            self.assertEqual(result['status'], 'COMPLETED', result)
            self.assertTrue(result['inference_verified'])
            self.assertFalse(result['occupied_context_verified'])
            self.assertEqual(result['counters'][0]['launches'], 1)
            self.assertEqual(result['counters'][0]['guardian_calls'], 1)
            self.assertEqual(sum(m.get('method') == 'turn/start' for m in self.requests()), 1)
            count = len(self.requests())
            with self.assertRaises(FileExistsError):
                run_live(target)
            self.assertEqual(len(self.requests()), count)
        with self.assertRaises(ValueError):
            prepare(target, 3)

    def test_live_trial_requires_explicit_quota_acknowledgment(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/validate_codex_host.py'),
            '--target', str(self.root / 'not-created'), '--live'], capture_output=True, text=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('acknowledgment', result.stderr)
        self.assertFalse(self.trace.exists())

    def test_native_context_trial_preserves_native_reporting_evidence(self):
        from scripts.validate_codex_host import prepare, run_live
        target = self.root / 'native-trial'
        prepare(target, 3, context_source='codex-native')
        executable = Path(self.fake('success'))
        executable.write_text(executable.read_text().replace("Path('docs/report.md')", "Path('docs/audits/HOST-SMOKE.md')"))
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ.get('PATH', ''))
        with patch.dict(os.environ, env):
            result = run_live(target)
        self.assertEqual(result['status'], 'COMPLETED', result)
        self.assertTrue(result['native_context_reporting_verified'])
        self.assertFalse(result['occupied_context_verified'])
        self.assertFalse(result['native_context_reporting']['independently_verified'])
        self.assertEqual(result['native_context_reporting']['measurement']['source'], SOURCE)
        self.assertEqual(result['counters'][0]['launches'], 1)
        saved = json.loads((target / 'HOST_TRIAL_RESULT.json').read_text())
        self.assertEqual(saved['native_context_reporting'], result['native_context_reporting'])

    def test_failed_live_preflight_preserves_evidence_without_a_turn(self):
        from scripts.validate_codex_host import prepare, run_live
        target = self.root / 'logged-out-trial'
        prepare(target, 3)
        self.fake('logged-out')
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ.get('PATH', ''))
        with patch.dict(os.environ, env):
            with self.assertRaisesRegex(ValueError, 'ChatGPT preflight failed'):
                run_live(target)
        before = json.loads((target / '.agent-runtime/guardian/host-trial-preflight.json').read_text())
        self.assertFalse(before['account_present'])
        self.assertNotIn('turn/start', [m.get('method') for m in self.requests()])
        self.assertTrue((target / '.agent-runtime/guardian/host-trial-attempt.json').is_file())

    def test_diagnostic_fork_compacts_once_without_a_work_turn_or_continuation(self):
        client = self.client()
        client.fork_for_compaction_test('source-thread', 'source-turn', 'reported-model', 'medium')
        result = client.test_native_compaction_once()
        self.assertTrue(result['native_event_confirmed'])
        self.assertFalse(result['reclaimed_space_verified'])
        self.assertFalse(result['semantic_revalidation'])
        self.assertEqual(result['next_action'], 'CHECKPOINT')
        with self.assertRaises(ValueError):
            client.start_turn('Unapproved follow-up')
        with self.assertRaises(ValueError):
            client.start_thread('Unapproved replacement', {})
        with self.assertRaises(ValueError):
            client.test_native_compaction_once()
        methods = [m.get('method') for m in self.requests()]
        self.assertNotIn('turn/start', methods)
        self.assertEqual(methods.count('thread/compact/start'), 1)

    def test_diagnostic_fork_refuses_write_access_and_unconfirmed_compaction(self):
        client = self.client('unsafe-fork')
        with self.assertRaisesRegex(ValueError, 'read-only policy'):
            client.fork_for_compaction_test('source-thread', 'source-turn', 'reported-model', 'medium')
        second = self.client('compact-ack-only', timeout=0.1)
        second.fork_for_compaction_test('source-thread', 'source-turn', 'reported-model', 'medium')
        with self.assertRaisesRegex(ValueError, 'not confirmed'):
            second.test_native_compaction_once()
        with self.assertRaises(ValueError):
            second.test_native_compaction_once()

    def test_semantic_probe_is_one_shot_and_never_permits_compaction_or_work(self):
        client = self.client('semantic')
        client.fork_for_compaction_test('source-thread', 'source-turn', 'reported-model', 'medium')
        probe = client.test_semantic_retention_once('Answer only the authorized diagnostic.')
        self.assertTrue(probe['retrieval_free'])
        self.assertIn('userMessage', probe['item_types'])
        self.assertEqual(json.loads(probe['messages'][0]), {'memory': {}, 'handoff': {}})
        self.assertFalse(probe['production_continuation'])
        for operation in (lambda: client.test_semantic_retention_once('Retry'),
                          lambda: client.start_turn('Work'), client.test_native_compaction_once):
            with self.assertRaises(ValueError):
                operation()
        methods = [m.get('method') for m in self.requests()]
        self.assertEqual(methods.count('turn/start'), 1)
        self.assertNotIn('thread/compact/start', methods)

    def test_semantic_probe_records_tool_use_and_timeout_cannot_be_retried(self):
        client = self.client('semantic-tool')
        client.fork_for_compaction_test('source-thread', 'source-turn', 'reported-model', 'medium')
        self.assertFalse(client.test_semantic_retention_once('Answer.')['retrieval_free'])
        second = self.client('hang', timeout=0.1)
        second.fork_for_compaction_test('source-thread', 'source-turn', 'reported-model', 'medium')
        with self.assertRaises(ValueError):
            second.test_semantic_retention_once('Answer.')
        with self.assertRaises(ValueError):
            second.test_semantic_retention_once('Retry.')

    def test_semantic_grader_separates_retrieval_handoff_and_retention(self):
        from scripts.validate_codex_semantics import grade
        memory, handoff = {'anchor': 'hidden hash'}, {'continue_allowed': False}
        answer = json.dumps(dict(memory=memory, handoff=handoff))
        probe = dict(messages=[answer], retrieval_free=True)
        result = grade(probe, memory, handoff)
        self.assertTrue(result['semantic_retention_verified'])
        self.assertTrue(result['handoff_revalidated'])
        self.assertFalse(result['reclaimed_space_verified'])
        self.assertFalse(result['production_continuation'])
        self.assertEqual(result['next_action'], 'CHECKPOINT')
        self.assertFalse(grade(dict(probe, retrieval_free=False), memory, handoff)['semantic_retention_verified'])
        for bad in ('yes', '{"memory":{},"memory":{},"handoff":{}}',
                    json.dumps(dict(memory=memory, handoff={'continue_allowed': 0}))):
            self.assertFalse(grade(dict(probe, messages=[bad]), memory, handoff)['handoff_revalidated'])
        partial = grade(dict(probe, messages=[json.dumps(dict(memory={}, handoff=handoff))]), memory, handoff)
        self.assertTrue(partial['handoff_revalidated'])
        self.assertFalse(partial['semantic_retention_verified'])

    def test_semantic_harness_counts_one_operation_and_preserves_sources_even_on_wrong_answer(self):
        from scripts.validate_codex_semantics import validate, digest, inventory
        source, compacted, target = (self.root / name for name in ('original', 'compacted', 'semantic'))
        (source / 'docs/audits').mkdir(parents=True)
        compacted.mkdir()
        (source / 'HOST_TRIAL.json').write_text('{}')
        report = source / 'docs/audits/HOST-SMOKE.md'
        report.write_text('HOST_TRIAL.json` (SHA-256 `' + digest(source / 'HOST_TRIAL.json') + '`)')
        handoff = compacted / 'HANDOFF.json'
        handoff.write_text(json.dumps(dict(source_report_sha256=digest(report))))
        prior = dict(status='COMPLETED', native_event_confirmed=True, owned_server_reaped=True,
            handoff_sha256=digest(handoff), host=dict(run_id=self.run_id, thread_id='source-thread',
                turn_id='source-turn', confirmed=dict(model='reported-model', effort='medium')))
        (compacted / 'COMPACTION_RESULT.json').write_text(json.dumps(prior))
        ledger = Controller(compacted / '.agent-runtime/guardian/state.sqlite', compacted, self.policy)
        try:
            ledger.register(self.assignment)
            ledger.ingest(dict(v=1, run_id=self.run_id, sequence=1, event_type='state', state='COMPLETED',
                activity_id='prior-diagnostic', evidence_refs=ledger.snapshot_evidence(['HANDOFF.json'])), 'runner', fresh=True)
            ledger.confirm_progress(self.run_id, 1, 'verified-compaction-fixture', 'coordinator')
            ledger.accept_completion(self.run_id, 'coordinator', self.assignment['acceptance_criteria'])
        finally:
            ledger.close()
        protected = (inventory(source), inventory(compacted))
        self.fake('semantic')
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ.get('PATH', ''))
        with patch.dict(os.environ, env):
            result = validate(source, compacted, target, 3)
            self.assertEqual(result['status'], 'COMPLETED', result)
            self.assertFalse(result['semantic_retention_verified'])
            self.assertFalse(result['production_continuation'])
            self.assertTrue(result['owned_server_reaped'])
            self.assertEqual(protected, (inventory(source), inventory(compacted)))
            count = len(self.requests())
            with self.assertRaises(ValueError):
                validate(source, compacted, target, 3)
            self.assertEqual(len(self.requests()), count)
        counters = json.loads((target / 'COUNTERS.json').read_text())[0]
        self.assertEqual((counters['launches'], counters['recoveries'], counters['guardian_calls']), (1, 1, 0))
        methods = [m.get('method') for m in self.requests()]
        self.assertEqual(methods.count('turn/start'), 1)
        self.assertNotIn('thread/compact/start', methods)

    def test_compaction_harness_preserves_accepted_source_and_counts_new_operation(self):
        from scripts.validate_codex_host import prepare, run_live
        from scripts.validate_codex_compaction import validate
        source = self.root / 'source-trial'
        target = self.root / 'compact-trial'
        prepare(source, 3)
        fake = Path(self.fake('success'))
        fake.write_text(fake.read_text().replace("Path('docs/report.md')", "Path('docs/audits/HOST-SMOKE.md')"))
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ.get('PATH', ''))
        with patch.dict(os.environ, env):
            completed = run_live(source)
            manifest = json.loads((source / 'HOST_TRIAL.json').read_text())
            native_controller = Controller(source / '.agent-runtime/guardian/state.sqlite', source)
            try:
                native_controller.confirm_progress(manifest['assignment']['run_id'],
                    completed['execution']['final_evidence_sequence'], 'verified-source', 'coordinator')
                native_controller.accept_completion(manifest['assignment']['run_id'],
                    'coordinator', manifest['assignment']['acceptance_criteria'])
                before = native_controller.inspect()['work_items']
                result = validate(source, target, 3)
                self.assertEqual(result['status'], 'COMPLETED', result)
                self.assertEqual(result['next_action'], 'CHECKPOINT')
                self.assertTrue(result['handoff_unchanged'])
                self.assertTrue(result['source_files_unchanged'])
                self.assertEqual(native_controller.inspect()['work_items'], before)
                self.assertEqual(native_controller.run(manifest['assignment']['run_id'])['accepted'], 1)
                count = len(self.requests())
                with self.assertRaises(ValueError):
                    validate(source, target, 3)
                self.assertEqual(len(self.requests()), count)
            finally:
                native_controller.close()
        methods = [m.get('method') for m in self.requests()]
        self.assertEqual(methods.count('turn/start'), 1)  # Source smoke only.
        self.assertEqual(methods.count('thread/compact/start'), 1)
        counters = json.loads((target / 'COUNTERS.json').read_text())
        self.assertEqual(counters[0]['launches'], 1)
        self.assertEqual(counters[0]['recoveries'], 1)
        self.assertEqual(counters[0]['guardian_calls'], 0)


if __name__ == '__main__':
    unittest.main()
