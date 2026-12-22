# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Owned Claude stream protocol handling with a fake CLI; no model calls."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from src.guardian import SupervisionError
from src.guardian.claude_host import ClaudeStreamHost, STREAMING_ARGS, normalize_rate_limits
from fakes import fake_executable, process_alive, requires_posix_signals

STREAM = '''import json, signal, sys, time
from pathlib import Path
MODE = __MODE__
TRACE = Path(__TRACE__)
assert '--input-format' in sys.argv and sys.argv[sys.argv.index('--input-format') + 1] == 'stream-json'
assert '--replay-user-messages' in sys.argv
def send(value):
    print(json.dumps(value), flush=True)
def system(subtype, **fields):
    send(dict(type='system', subtype=subtype, session_id='session-owned', uuid='u', **fields))
def result(subtype='success', is_error=False, **fields):
    send(dict(type='result', subtype=subtype, is_error=is_error, session_id='session-owned', num_turns=3, duration_ms=1234,
              stop_reason='end_turn', total_cost_usd=0.01, permission_denials=fields.pop('denials', []),
              usage={'input_tokens': 10, 'output_tokens': 5, 'cache_read_input_tokens': 100, 'cache_creation_input_tokens': 20},
              modelUsage={'reported-model': {'inputTokens': 10, 'outputTokens': 5, 'cacheReadInputTokens': 100,
                                             'cacheCreationInputTokens': 20, 'contextWindow': 200000, 'costUSD': 0.01}}, **fields))
def rate(status, utilization):
    send(dict(type='rate_limit_event', rate_limit_info=dict(status=status, resetsAt=1794430800, rateLimitType='seven_day',
         unifiedWindows={'seven_day': {'utilization': utilization, 'resetsAt': 1794430800, 'status': status}})))
def interrupted(*_):
    result('error_during_execution', True, errors=['interrupted'])
    sys.exit(1)
signal.signal(signal.SIGINT, interrupted)
tools = ['Read', 'Write'] + (['WebFetch'] if MODE == 'extra-tool' else [])
servers = [{'name': 'leak', 'status': 'connected', 'source': 'user'}] if MODE == 'mcp' else []
first = sys.stdin.readline()
with TRACE.open('a') as log:
    log.write(first)
message = json.loads(first)
if MODE == 'oversized':
    print('x' * (1024 * 1024 + 100), flush=True); time.sleep(5); sys.exit(0)
if MODE == 'malformed':
    print('{broken', flush=True); time.sleep(5); sys.exit(0)
system('init', model='other-model' if MODE == 'wrong-model' else 'reported-model', tools=tools, mcp_servers=servers,
       permissionMode='default', capabilities=['interrupt_receipt_v1'], effort='medium')
if MODE == 'disconnect':
    sys.exit(0)
send(dict(type='user', message=message['message'], parent_tool_use_id=None))
send(dict(type='control_request', request_id='r1', request={'subtype': 'can_use_tool', 'tool_name': 'Bash'}))
send(dict(type='assistant', message={'role': 'assistant', 'content': [{'type': 'tool_use', 'name': 'Write', 'input': {}}]}))
send(dict(type='user', message={'role': 'user', 'content': [{'type': 'tool_result', 'content': 'ok'}]}))
Path('docs').mkdir(exist_ok=True)
Path('docs/report.md').write_text('Synthetic Claude host final evidence.\\n')
if MODE == 'hang':
    while True:
        time.sleep(0.05)
if MODE == 'compact':
    system('status', status='compacting')
    time.sleep(0.05)
    system('compact_boundary', compact_metadata={'trigger': 'auto', 'pre_tokens': 150000})
    system('status', status=None)
if MODE == 'rate-limit':
    rate('allowed', 0.2); rate('allowed_warning', 0.8); rate('rejected', 1.0)
if MODE == 'api-retry':
    system('api_retry', attempt=1, max_retries=3)
if MODE == 'denied':
    system('permission_denied', tool_name='Bash', tool_use_id='t1', decision_reason_type='asyncAgent')
    result(denials=[{'tool_name': 'Bash', 'tool_use_id': 't1', 'tool_input': {}}])
elif MODE == 'max-turns':
    result('error_max_turns', True)
else:
    result()
if MODE == 'duplicate-result':
    result('error_during_execution', True)
time.sleep(0.2)
'''


class ClaudeHostTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.trace = self.root / 'stdin.jsonl'

    def fake(self, mode):
        return fake_executable(self.root / 'claude', STREAM.replace('__MODE__', repr(mode)).replace('__TRACE__', repr(str(self.trace))))

    def host(self, mode='success', timeout=2, **options):
        options.setdefault('expected_tools', ['Read', 'Write'])
        options.setdefault('requested', {'model': 'reported-model', 'effort': None})
        host = ClaudeStreamHost('run-001', [self.fake(mode), '--print', *STREAMING_ARGS], self.root, timeout=timeout, **options)
        self.addCleanup(host.close)
        return host.connect()

    def run_turn(self, host, deadline=5):
        host.start_turn('Only the assigned synthetic check.')
        limit = time.monotonic() + deadline
        while host.turn_status == 'inProgress' and time.monotonic() < limit:
            host.poll()
        return host.summary()

    def sent(self):
        return [json.loads(line) for line in self.trace.read_text().splitlines()]

    def test_success_summary_reports_identity_accounting_and_capacity_only(self):
        host = self.host()
        summary = self.run_turn(host)
        self.assertEqual(summary['turn_status'], 'completed', summary)
        self.assertEqual(summary['session_id'], 'session-owned')
        self.assertTrue(summary['turn_acknowledged'])
        self.assertEqual(summary['confirmed'], {'model': 'reported-model', 'effort': 'medium'})
        self.assertEqual(summary['tools'], ['Read', 'Write'])
        self.assertEqual(summary['mcp_servers'], [])
        self.assertEqual(summary['permission_mode_reported'], 'default')
        self.assertIn('interrupt_receipt_v1', summary['capabilities'])
        self.assertEqual(summary['recent_tools'], ['Write'])
        self.assertEqual(summary['terminal']['subtype'], 'success')
        self.assertEqual(summary['usage']['cache_read_input_tokens'], 100)
        self.assertEqual(summary['model_usage']['reported-model']['contextWindow'], 200000)
        self.assertEqual(summary['context'], {'occupied_tokens': None, 'occupancy_confirmed': False, 'model_context_window': 200000})
        self.assertEqual(summary['cost_basis'], 'cli_estimate')
        self.assertFalse(summary['semantic_revalidation'])
        self.assertIsNone(summary['interruption'])
        # The host wrote exactly one user turn and never answered the control request.
        self.assertEqual([m['type'] for m in self.sent()], ['user'])
        with self.assertRaisesRegex(SupervisionError, 'one explicit'):
            host.start_turn('An unauthorized retry')

    def test_configuration_mismatch_at_init_fails_closed(self):
        for mode, pattern in (('extra-tool', 'tool list'), ('mcp', 'MCP servers'), ('wrong-model', 'differs')):
            with self.subTest(mode=mode):
                host = self.host(mode)
                host.start_turn('Synthetic task')
                with self.assertRaisesRegex(SupervisionError, pattern):
                    while True:
                        host.poll()
                self.assertTrue(host.unusable)
                host.close()

    def test_provider_failures_and_denials_are_not_completion(self):
        self.assertEqual(self.run_turn(self.host('max-turns'))['terminal']['subtype'], 'error_max_turns')
        self.assertEqual(self.host('max-turns').turn_status, None)
        denied = self.run_turn(self.host('denied'))
        self.assertEqual(denied['turn_status'], 'failed')
        self.assertEqual(denied['denials'], [{'tool': 'Bash', 'reason': 'asyncAgent'}])
        self.assertEqual(denied['result_denials'], 1)

    def test_native_compaction_is_observed_with_its_boundary(self):
        summary = self.run_turn(self.host('compact'))
        self.assertEqual(summary['native_compactions'], 1)
        self.assertEqual(summary['last_compaction'], {'trigger': 'auto', 'pre_tokens': 150000})
        self.assertFalse(summary['compaction_in_progress'])
        self.assertEqual(summary['turn_status'], 'completed')

    def test_rate_limit_events_become_monitor_samples(self):
        host = self.host('rate-limit')
        # Windows clocks can repeat ticks; wall time can also move backwards.
        with patch('src.guardian.claude_host.time.time_ns', side_effect=[10, 10, 9]):
            summary = self.run_turn(host)
        self.assertEqual(summary['rate_limit_status'], 'rejected')
        self.assertTrue(summary['quota_rejected'])
        self.assertEqual(summary['rate_limits']['seven_day']['used_percent'], 100.0)
        samples = list(host.rate_limit_samples)
        self.assertEqual([s['windows'][0]['used_percent'] for s in samples], [20.0, 80.0, 100.0])
        self.assertEqual([s['exhausted'] for s in samples], [False, False, True])
        self.assertTrue(samples[0]['sequence'] < samples[1]['sequence'] < samples[2]['sequence'])

    def test_rate_limit_normalizer_handles_both_documented_and_observed_shapes(self):
        observed = {'status': 'allowed', 'resetsAt': 1794430800, 'rateLimitType': 'seven_day', 'overageStatus': 'rejected',
                    'unifiedWindows': {'seven_day': {'utilization': 0.02, 'resetsAt': 1794430800, 'status': 'allowed'},
                                       'seven_day_overage_included': {'utilization': 0.02, 'resetsAt': 1794430800, 'status': 'allowed'},
                                       'mystery': {'utilization': 0.5, 'resetsAt': 1794430800}}}
        sample = normalize_rate_limits(observed, 7)
        self.assertEqual([w['bucket'] for w in sample['windows']], ['seven_day', 'seven_day_overage_included'])
        self.assertEqual(sample['windows'][0], {'bucket': 'seven_day', 'duration_minutes': 10080, 'resets_at': 1794430800, 'used_percent': 2.0})
        self.assertFalse(sample['exhausted'])
        flat = {'status': 'rejected', 'rate_limit_type': 'five_hour', 'utilization': 1.0, 'resets_at': 1794430800}
        sample = normalize_rate_limits(flat, 8)
        self.assertEqual(sample['windows'], [{'bucket': 'five_hour', 'duration_minutes': 300, 'resets_at': 1794430800, 'used_percent': 100.0}])
        self.assertTrue(sample['exhausted'])
        self.assertEqual(normalize_rate_limits({'status': 'allowed', 'rate_limit_type': 'seven_day', 'utilization': 'high', 'resets_at': 1}, 9)['windows'], [])
        with self.assertRaises(ValueError):
            normalize_rate_limits('not a dict', 10)

    def test_api_retries_and_duplicate_results_are_bounded_observations(self):
        self.assertEqual(self.run_turn(self.host('api-retry'))['api_retries'], 1)
        host = self.host('duplicate-result')
        summary = self.run_turn(host)
        time.sleep(0.1)
        while host.poll(0.05) is not None:
            pass
        self.assertEqual(host.turn_status, 'completed')
        self.assertEqual(host.terminal['subtype'], 'success')

    def test_protocol_limits_and_disconnect_fail_closed(self):
        for mode, pattern in (('oversized', '1 MiB'), ('malformed', 'Expecting|Unterminated|Invalid'), ('disconnect', 'disconnected')):
            with self.subTest(mode=mode):
                host = self.host(mode)
                host.start_turn('Synthetic task')
                with self.assertRaisesRegex(ValueError, pattern):
                    deadline = time.monotonic() + 3
                    while time.monotonic() < deadline:
                        host.poll()
                self.assertTrue(host.unusable)
                host.close()

    def test_interrupt_records_signal_path_and_close_stops_the_tree(self):
        host = self.host('hang')
        host.start_turn('Synthetic task')
        deadline = time.monotonic() + 3
        while host.turns_observed == 0 and time.monotonic() < deadline:
            host.poll()
        self.assertEqual(host.turn_status, 'inProgress')
        status = host.interrupt(deadline_seconds=2)
        self.assertEqual(status, 'interrupted')
        record = host.summary()['interruption']
        if record['platform'] == 'posix':
            self.assertTrue(record['signal_sent'])
            self.assertTrue(record['result_received'])
            self.assertEqual(record['terminal_subtype'], 'error_during_execution')
            self.assertTrue(record['provider_confirmed'])
        else:
            self.assertFalse(record['signal_sent'])
            self.assertFalse(record['provider_confirmed'])
        pid = host.process.pid
        host.close()
        self.assertFalse(process_alive(pid))

    @requires_posix_signals
    def test_interrupt_after_terminal_is_a_no_op(self):
        host = self.host()
        self.run_turn(host)
        self.assertEqual(host.interrupt(), 'completed')
        self.assertIsNone(host.interruption)


if __name__ == '__main__':
    unittest.main()
