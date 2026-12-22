# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Launcher `host` transport with the Claude stream bridge and a fake CLI; no model calls."""

from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from src.guardian import Controller, Policy, SupervisionError
from src.guardian.checkpoint import Checkpoints
from src.guardian.launcher import Launcher
from src.guardian.monitor import Monitor
from src.guardian.recovery import ContextRecovery
from src.guardian.routing import RuntimeRouter
from test_guardian_claude_host import STREAM
from fakes import fake_executable, process_alive

ROOT = Path(__file__).resolve().parents[1]


class ClaudeBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.trace = self.root / 'stdin.jsonl'
        self.assignment = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())
        self.run_id = self.assignment['run_id']
        self.policy = Policy(**json.loads((ROOT / 'examples/guardian/policy.json').read_text()))
        self.controller = Controller(self.root / '.agent-runtime/guardian/state.sqlite', self.root, self.policy)
        self.addCleanup(self.controller.close)
        routing = json.loads((ROOT / 'examples/guardian/routing.json').read_text())
        routing['profiles']['standard']['provider'] = 'claude'
        self.router = RuntimeRouter(self.controller)
        self.router.configure(routing)
        self.router.reserve(self.assignment)
        for name in ('AGENTS.md', 'PROJECT_CONFIG.md', 'docs/agents/README.md', 'docs/agents/runtime-policy.md',
                     'docs/documentation-rules.md', 'docs/agents/lld-auditor.md'):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('Synthetic project instructions.\n')

    def fake(self, mode):
        return fake_executable(self.root / 'claude', STREAM.replace('__MODE__', repr(mode)).replace('__TRACE__', repr(str(self.trace))))

    def launch(self, mode='success', transport='host'):
        return Launcher(self.controller, ROOT).execute(self.run_id, 'Synthetic task', self.fake(mode),
                                                       evidence_paths=['docs/report.md'], transport=transport)

    def test_host_transport_completes_through_the_claude_bridge(self):
        result = self.launch()
        self.assertEqual(result['state'], 'COMPLETED', result)
        self.assertEqual(result['transport'], 'host')
        host = result['host']
        self.assertEqual(host['provider'], 'claude')
        self.assertEqual(host['session_id'], 'session-owned')
        self.assertEqual(host['turn_status'], 'completed')
        self.assertEqual(host['mcp_servers'], [])
        self.assertEqual(host['tools'], ['Read', 'Write'])
        self.assertEqual(result['confirmed']['model'], 'reported-model')
        self.assertIsNone(result['requested']['model'])
        self.assertEqual(result['usage']['cache_read_input_tokens'], 100)
        self.assertEqual(result['cost_usd'], 0.01)
        self.assertEqual(result['final_evidence'][0]['path'], 'docs/report.md')
        self.assertEqual(result['acceptance'], 'UNVERIFIED')
        self.assertEqual(Checkpoints(self.controller).meta('native_host:' + self.run_id)['session_id'], 'session-owned')
        self.assertEqual(self.controller.run(self.run_id)['accepted'], 0)
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)
        sent = [json.loads(line) for line in self.trace.read_text().splitlines()]
        self.assertEqual([m['type'] for m in sent], ['user'])
        payload = json.loads(sent[0]['message']['content'])
        self.assertEqual(payload['assignment']['id'], self.run_id)
        self.assertNotIn('host_settings', payload)

    def test_run_deadline_requests_turn_interruption_before_tree_cleanup(self):
        self.controller.policy = replace(self.policy, run_seconds=1)
        result = self.launch('hang')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['reason'], 'run_timeout')
        record = result['host']['interruption']
        self.assertIsNotNone(record)
        if os.name == 'posix':
            self.assertTrue(record['signal_sent'])
            self.assertTrue(record['result_received'])
            self.assertEqual(record['terminal_subtype'], 'error_during_execution')
        else:
            self.assertFalse(record['signal_sent'])
        self.assertEqual(result['host']['turn_status'], 'interrupted')
        self.assertFalse(process_alive(result['pid']))
        self.assertEqual(result['final_evidence'], [])

    def test_configuration_mismatch_latches_checkpoint_without_work(self):
        result = self.launch('mcp')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['reason'], 'host_checkpoint')
        self.assertFalse(Monitor(self.controller).status()['admission'])
        self.assertIn('MCP servers', Checkpoints(self.controller).meta('checkpoint_requested')['detail'])
        self.assertEqual(result['final_evidence'], [])
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)

    def test_rejected_rate_limit_interrupts_and_requests_checkpoint(self):
        result = self.launch('rate-limit')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['reason'], 'host_checkpoint')
        self.assertTrue(result['host']['quota_rejected'])
        self.assertEqual(result['host']['rate_limits']['seven_day']['used_percent'], 100.0)
        self.assertFalse(Monitor(self.controller).status()['admission'])

    def test_unrevalidated_native_compaction_requests_checkpoint_after_completion(self):
        result = self.launch('compact')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['reason'], 'host_checkpoint')
        self.assertEqual(result['host']['native_compactions'], 1)
        self.assertEqual(result['host']['turn_status'], 'completed')
        self.assertEqual(result['final_evidence'], [], 'A checkpointed run must not attach a successful handoff')

    def test_app_server_alias_stays_codex_only(self):
        with self.assertRaisesRegex(SupervisionError, 'only Codex'):
            self.launch(transport='app-server')
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0)

    def test_recovery_validation_accepts_only_fresh_host_conversations(self):
        plan = {'context_recovery': {'policy_fingerprint': 'stale'}, 'requested': {'provider': 'claude'}, 'work_item_id': 'w'}
        recovery = ContextRecovery(self.controller)
        for transport in ('exec', 'app-server'):
            with self.assertRaisesRegex(SupervisionError, 'fresh host conversation'):
                recovery.validate_plan(plan, transport)
        # Past the transport gate, the next requirement is the project's explicit recovery policy.
        with self.assertRaisesRegex(SupervisionError, 'fresh-context recovery first'):
            recovery.validate_plan(plan, 'host')

    def test_cli_host_transport_survives_process_boundary(self):
        self.fake('success')
        task = self.root / 'task.txt'
        task.write_text('Perform only the assigned synthetic check.\n')
        command = [sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(self.root)]
        env = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ.get('PATH', ''))
        result = subprocess.run(command + ['launch', '--transport', 'host', '--run', self.run_id, '--task', str(task),
                                           '--evidence', 'docs/report.md'], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        observed = json.loads(result.stdout)
        self.assertEqual(observed['state'], 'COMPLETED')
        self.assertEqual(observed['host']['provider'], 'claude')
        self.assertEqual(Launcher(self.controller, ROOT).observation(self.run_id), observed)


if __name__ == '__main__':
    unittest.main()
