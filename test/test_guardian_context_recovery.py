# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Fresh-context fallback preserves quota, provenance, lineage, and finite allowances."""

from dataclasses import replace
import json
from pathlib import Path
import sys
import subprocess
from tempfile import TemporaryDirectory
import unittest

from src.guardian import Controller, Policy, SupervisionError
from src.guardian.checkpoint import Checkpoints
from src.guardian.compaction import Compaction
from src.guardian.launcher import Launcher
from src.guardian.monitor import Monitor
from src.guardian.recovery import ContextRecovery
from src.guardian.routing import RuntimeRouter
from test_guardian_codex_host import SERVER
from fakes import fake_executable

ROOT = Path(__file__).resolve().parents[1]


class ContextRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        policy = Policy(**json.loads((ROOT / 'examples/guardian/policy.json').read_text()))
        self.controller = Controller(self.root / '.agent-runtime/guardian/state.sqlite', self.root,
                                     replace(policy, run_seconds=5, milestone_interval_seconds=0))
        self.addCleanup(self.controller.close)
        self.cp = Checkpoints(self.controller)
        self.router = RuntimeRouter(self.controller)
        self.router.configure(json.loads((ROOT / 'examples/guardian/routing.json').read_text()))
        self.old = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())
        self.router.reserve(self.old)
        for name in ('AGENTS.md', 'PROJECT_CONFIG.md', 'docs/agents/README.md', 'docs/agents/runtime-policy.md',
                     'docs/documentation-rules.md', 'docs/agents/lld-auditor.md'):
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text('Synthetic project instructions.\n')
        (self.root / 'docs/handoff.json').write_text((ROOT / 'examples/guardian/compaction-handoff.json').read_text())
        settings = dict(v=1, registry=str(self.root / 'shared.sqlite'), account_scope='synthetic-account', provider='external',
            policy=json.loads((ROOT / 'examples/guardian/monitor-policy.json').read_text()), auto_checkpoint=False,
            drain_seconds=0, git=dict(commit=False, push=False, remote='origin', branch='main'))
        self.monitor = Monitor(self.controller)
        self.monitor.configure(settings)
        self.sample(1, 20)
        self.monitor.context('old-context', 1, 60)
        self.compactor = Compaction(self.controller)
        self.compactor.configure(json.loads((ROOT / 'examples/guardian/compaction-policy.json').read_text()))
        self.compactor.request('old-context', self.old['role'], self.old['run_id'], 1, 150000, 200000, True, 'docs/handoff.json')
        self.compactor.request('old-context', self.old['role'], self.old['run_id'], 2, 160000, 200000, True)
        self.monitor.context('old-context', 2, 15)
        self.controller.ingest(dict(v=1, run_id=self.old['run_id'], sequence=1, event_type='state', state='INTERRUPTED',
            finding_fingerprints=['clause:unresolved-boundary']), 'runner', fresh=True)
        self.cp.save_work(dict(v=1, task='Finish the same review', phase='Interrupted', unfinished='Boundary remains open',
            next_action='Read the boundary clause and reconcile the open finding.', validation='INCOMPLETE',
            owned_paths=['docs/handoff.json']))
        self.receipt = self.cp.preserve(dict(stage='CHECKPOINT', reason='Context measurement unavailable'))
        self.assertEqual(self.receipt['phase'], 'FILES_SAVED')
        self.cp.set_meta('checkpoint_requested', dict(stage='CHECKPOINT'))
        self.recovery = ContextRecovery(self.controller)
        self.recovery.configure(dict(v=1, enabled=True, max_seconds=2))
        self.assignment = dict(self.old, run_id=self.old['run_id'] + '-fresh', agent_id='fresh-independent-reader', category='recovery')

    def sample(self, sequence, used):
        import time
        registry = self.monitor.registry()
        try:
            registry.observe(dict(v=1, sequence=sequence, exhausted=False,
                windows=[dict(bucket='shared-account', duration_minutes=10080, resets_at=int(time.time()) + 604800, used_percent=used)]))
        finally:
            registry.close()

    def reserve(self):
        return self.recovery.reserve(self.old['run_id'], self.assignment, 'docs/handoff.json', reconciled=True)

    def fake(self, mode='success'):
        self.trace = self.root / 'requests.jsonl'
        return fake_executable(self.root / 'codex', SERVER.replace('__MODE__', repr(mode)).replace('__TRACE__', repr(str(self.trace))))

    def test_full_fresh_context_execution_reconciles_checkpoint_without_fabricated_measurements(self):
        before = self.controller.inspect()['work_items'][0]
        plan = self.reserve()
        packet = plan['context_recovery']
        self.assertEqual(packet['open_findings'], ['clause:unresolved-boundary'])
        self.assertFalse(packet['occupied_context_verified'])
        self.assertFalse(packet['reclaimed_space_verified'])
        self.assertTrue(self.compactor.inspect('old-context')['retired'])
        self.assertEqual(self.compactor.inspect('old-context')['attempts'], 1)
        self.assertIsNone(self.cp.meta('context_observation'))
        self.assertEqual(self.monitor.status()['context']['stage'], 'UNKNOWN')
        self.assertTrue(self.monitor.status()['admission'])
        after = self.controller.inspect()['work_items'][0]
        self.assertEqual(after['launches'], before['launches'] + 1)
        self.assertEqual(after['recoveries'], before['recoveries'] + 1)
        self.assertEqual(after['reviews'], before['reviews'])
        self.assertEqual(self.controller.run(self.old['run_id'])['state'], 'INTERRUPTED')
        runner = Launcher(self.controller, ROOT)
        result = runner.execute(self.assignment['run_id'], 'Reconcile the saved handoff before continuing the original review.',
            executable=self.fake(), transport='app-server', evidence_paths=['docs/report.md'])
        self.assertEqual(result['state'], 'COMPLETED', result)
        self.assertEqual(result['acceptance'], 'UNVERIFIED')
        self.assertEqual(self.controller.run(self.assignment['run_id'])['accepted'], 0)
        methods = [json.loads(line)['method'] for line in self.trace.read_text().splitlines()]
        self.assertEqual(methods.count('thread/start'), 1)
        self.assertEqual(methods.count('turn/start'), 1)
        self.assertNotIn('thread/resume', methods)
        self.assertNotIn('thread/fork', methods)
        self.assertNotIn('thread/compact/start', methods)
        with self.assertRaises(SupervisionError):
            runner.execute(self.assignment['run_id'], 'Retry', executable=str(self.root / 'codex'), transport='app-server')
        with self.assertRaisesRegex(SupervisionError, 'Only one bounded'):
            self.recovery.reserve(self.old['run_id'], dict(self.assignment, run_id='another-name'), 'docs/handoff.json', True)

    def test_quota_failure_rolls_back_retirement_latches_checkpoint_and_budget(self):
        before = self.controller.inspect()['work_items']
        self.sample(2, 99)
        with self.assertRaisesRegex(SupervisionError, 'quota or context'):
            self.reserve()
        self.assertFalse(self.compactor.inspect('old-context').get('retired', False))
        self.assertEqual(self.cp.meta('context_latch'), 2)
        self.assertEqual(self.cp.meta('active_checkpoint'), self.receipt['checkpoint_id'])
        self.assertIsNotNone(self.cp.meta('checkpoint_requested'))
        self.assertEqual(self.controller.inspect()['work_items'], before)

    def test_strict_policy_and_unrelated_context_pressure_are_not_bypassed(self):
        binding = self.cp.meta('monitor_binding')
        binding['policy']['context_required'] = True
        self.cp.set_meta('monitor_binding', binding)
        with self.assertRaisesRegex(SupervisionError, 'Strict context'):
            self.reserve()
        binding['policy']['context_required'] = False
        self.cp.set_meta('monitor_binding', binding)
        self.monitor.context('unrelated-coordinator', 1, 15)
        with self.assertRaises(SupervisionError):
            self.reserve()
        self.assertFalse(self.compactor.inspect('old-context').get('retired', False))

    def test_lineage_changes_disabled_policy_and_changed_checkpoint_fail_closed(self):
        for key, value in [('work_item_id', 'new-budget'), ('category', 'work'), ('role', 'implementer'),
                           ('target_revision', 'different'), ('acceptance_criteria', ['weaker'])]:
            with self.subTest(key=key), self.assertRaises(SupervisionError):
                self.recovery.reserve(self.old['run_id'], dict(self.assignment, **{key: value}), 'docs/handoff.json', True)
        self.recovery.configure(dict(v=1, enabled=False, max_seconds=2))
        with self.assertRaisesRegex(SupervisionError, 'enable'):
            self.reserve()
        self.recovery.configure(dict(v=1, enabled=True, max_seconds=2))
        (self.root / 'AGENTS.md').write_text('Changed instructions since checkpoint')
        with self.assertRaisesRegex(SupervisionError, 'checkpoint changed'):
            self.reserve()
        self.assertFalse(self.compactor.inspect('old-context').get('retired', False))

    def test_exhausted_allowance_and_orphaned_execution_restore_old_gates(self):
        c = self.controller
        c.db.execute('UPDATE work SET launches=? WHERE id=?', (c.policy.max_launches, self.old['work_item_id']))
        before = c.inspect()['work_items']
        with self.assertRaisesRegex(SupervisionError, 'allowance exhausted'):
            self.reserve()
        self.assertEqual(c.inspect()['work_items'], before)
        self.assertFalse(self.compactor.inspect('old-context').get('retired', False))
        c.db.execute('UPDATE work SET launches=1 WHERE id=?', (self.old['work_item_id'],))
        Launcher(c, ROOT)
        c.db.execute('INSERT INTO executions VALUES (?,?)', (self.old['run_id'], json.dumps(dict(state='CLAIMED'))))
        with self.assertRaisesRegex(SupervisionError, 'orphaned'):
            self.reserve()
        self.assertFalse(self.compactor.inspect('old-context').get('retired', False))

    def test_public_cli_configures_and_reserves_a_counted_recovery(self):
        config, assignment = self.root / 'recovery-policy.json', self.root / 'recovery-assignment.json'
        config.write_text(json.dumps(dict(v=1, enabled=True, max_seconds=2)))
        assignment.write_text(json.dumps(self.assignment))
        command = [sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(self.root)]
        configured = subprocess.run(command + ['configure-context-recovery', '--input', str(config)], capture_output=True, text=True, timeout=5)
        self.assertEqual(configured.returncode, 0, configured.stderr)
        result = subprocess.run(command + ['plan-context-recovery', '--previous-run', self.old['run_id'],
            '--assignment', str(assignment), '--handoff', 'docs/handoff.json', '--reconciled'], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['context_recovery']['max_native_turns'], 1)
        self.assertEqual(self.controller.inspect()['work_items'][0]['recoveries'], 1)

    def test_source_changes_policy_drift_and_exec_transport_fail_before_claim(self):
        self.reserve()
        runner = Launcher(self.controller, ROOT)
        with self.assertRaisesRegex(SupervisionError, 'fresh host conversation'):
            runner.execute(self.assignment['run_id'], 'Work', transport='exec')
        handoff = self.root / 'docs/handoff.json'
        old = handoff.read_bytes()
        handoff.write_text('{}')
        with self.assertRaisesRegex(SupervisionError, 'Evidence changed'):
            runner.execute(self.assignment['run_id'], 'Work', transport='app-server')
        handoff.write_bytes(old)
        instructions = self.root / 'AGENTS.md'
        saved = instructions.read_bytes()
        instructions.write_text('Changed after recovery reservation')
        with self.assertRaisesRegex(SupervisionError, 'Evidence changed'):
            runner.execute(self.assignment['run_id'], 'Work', transport='app-server')
        instructions.write_bytes(saved)
        self.controller.db.execute('UPDATE findings SET resolved=1')
        with self.assertRaisesRegex(SupervisionError, 'Open findings changed'):
            runner.execute(self.assignment['run_id'], 'Work', transport='app-server')
        self.controller.db.execute('UPDATE findings SET resolved=0')
        self.recovery.configure(dict(v=1, enabled=True, max_seconds=1))
        with self.assertRaisesRegex(SupervisionError, 'policy changed'):
            runner.execute(self.assignment['run_id'], 'Work', transport='app-server')
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0)

    def test_short_deadline_stops_owned_server_without_resetting_recovery_allowance(self):
        plan = self.reserve()
        runner = Launcher(self.controller, ROOT)
        result = runner.execute(self.assignment['run_id'], 'One bounded recovery.', executable=self.fake('hang'), transport='app-server')
        self.assertEqual(result['state'], 'INTERRUPTED', result)
        self.assertEqual(result['reason'], 'run_timeout')
        self.assertEqual(self.controller.inspect()['work_items'][0]['recoveries'], 1)
        with self.assertRaisesRegex(SupervisionError, 'Only one bounded'):
            self.reserve()

    def test_changed_immutable_handoff_after_execution_reopens_checkpoint(self):
        self.reserve()
        fake = Path(self.fake())
        fake.write_text(fake.read_text().replace("Path('docs/report.md').write_text(",
            "Path('docs/handoff.json').write_text('{}'); Path('docs/report.md').write_text("))
        result = Launcher(self.controller, ROOT).execute(self.assignment['run_id'], 'One recovery.',
            executable=str(fake), transport='app-server', evidence_paths=['docs/report.md'])
        self.assertEqual(result['state'], 'FAILED', result)
        self.assertFalse(result['context_recovery_sources_preserved'])
        self.assertEqual(self.cp.meta('checkpoint_requested')['reason'], 'bounded_context_recovery_failed')
        self.assertFalse(self.monitor.status()['admission'])


if __name__ == '__main__':
    unittest.main()
