# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Shared account policy, freshness, reset epochs, and read-only transport tests."""

import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from src.guardian import SupervisionError
from src.guardian.quota import QuotaRegistry, validate_policy
from src.guardian.quota_reader import CodexQuotaReader, normalize_codex

ROOT = Path(__file__).resolve().parents[1]


class QuotaTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / 'shared.sqlite'
        self.now = 0
        self.policy = json.loads((ROOT / 'examples/guardian/monitor-policy.json').read_text())
        self.registry = QuotaRegistry(self.path, 'synthetic-account', self.policy, clock=lambda: self.now,
                                      epoch='boot-test', wall=lambda: 1000000000)
        self.addCleanup(self.registry.close)

    def sample(self, sequence=1, used=20, duration=10080, reset=1001000000):
        return dict(v=1, sequence=sequence, exhausted=False,
                    windows=[dict(bucket='codex', duration_minutes=duration, resets_at=reset, used_percent=used)])

    def test_no_observation_is_unknown_and_closed(self):
        result = self.registry.status()
        self.assertEqual(result['stage'], 'UNKNOWN')
        self.assertFalse(result['admission'])

    def test_remaining_quota_not_project_tokens_drives_independent_windows(self):
        sample = self.sample(used=20)
        sample['windows'].append(dict(bucket='codex', duration_minutes=300, resets_at=1000010000, used_percent=85))
        result = self.registry.observe(sample)
        self.assertEqual(result['stage'], 'CHECKPOINT')
        self.assertEqual({w['kind'] for w in result['windows']}, {'weekly', 'short'})

    def test_weekly_only_plan_does_not_invent_short_window(self):
        result = self.registry.observe(self.sample())
        self.assertTrue(result['admission'])
        self.assertEqual(len(result['windows']), 1)
        self.assertEqual(result['windows'][0]['remaining_percent'], 80)

    def test_abrupt_exhaustion_skips_intermediate_stages(self):
        self.registry.observe(self.sample())
        result = self.registry.observe(self.sample(2, used=99))
        self.assertEqual(result['stage'], 'EMERGENCY')
        self.assertTrue(result['stop_active'])

    def test_global_consumption_rate_raises_reserve(self):
        for sequence, used in enumerate((70, 74, 78), 1):
            self.now = (sequence - 1) * 30
            result = self.registry.observe(self.sample(sequence, used))
        self.assertEqual(result['stage'], 'CHECKPOINT')
        window = result['windows'][0]
        self.assertEqual(window['estimated_rate_points_per_minute'], 8)
        self.assertEqual(window['checkpoint_threshold'], 25)

    def test_sparse_samples_do_not_claim_a_measured_rate(self):
        result = self.registry.observe(self.sample())
        self.assertIsNone(result['windows'][0]['estimated_rate_points_per_minute'])

    def test_replay_does_not_refresh_stale_telemetry(self):
        self.registry.observe(self.sample())
        self.now = 121
        result = self.registry.observe(self.sample())
        self.assertEqual(result['status'], 'ignored')
        status = self.registry.status()
        self.assertFalse(status['admission'])
        self.assertFalse(status['stop_active'])
        self.now = 181
        self.assertTrue(self.registry.status()['stop_active'])

    def test_missing_previously_observed_window_does_not_release_gate(self):
        self.registry.observe(self.sample())
        sample = self.sample(2)
        sample['windows'] = []
        result = self.registry.observe(sample)
        self.assertEqual(result['stage'], 'UNKNOWN')
        self.assertFalse(result['admission'])

    def test_reset_requires_fresh_two_sample_recovery_and_explicit_reconciliation(self):
        self.registry.observe(self.sample(used=95))
        self.now = 30
        self.registry.observe(self.sample(2, 10, reset=1002000000))
        self.assertFalse(self.registry.status()['admission'])
        with self.assertRaises(SupervisionError):
            self.registry.resume(True)
        self.now = 60
        self.registry.observe(self.sample(3, 10, reset=1002000000))
        with self.assertRaises(SupervisionError):
            self.registry.resume(False)
        self.assertTrue(self.registry.resume(True)['admission'])

    def test_recovered_value_without_hysteresis_cannot_resume(self):
        self.registry.observe(self.sample(used=90))
        self.now = 30
        self.registry.observe(self.sample(2, 82, reset=1002000000))
        self.now = 60
        self.registry.observe(self.sample(3, 82, reset=1002000000))
        with self.assertRaisesRegex(SupervisionError, 'hysteresis'):
            self.registry.resume(True)

    def test_multiple_projects_share_gate_and_poll_lease(self):
        second = QuotaRegistry(self.path, 'synthetic-account', self.policy, clock=lambda: self.now, epoch='boot-test', wall=lambda: 1000000000)
        self.addCleanup(second.close)
        lease = self.registry.claim_poll()
        self.assertTrue(lease)
        self.assertIsNone(second.claim_poll())
        self.registry.observe(self.sample(used=95))
        self.assertEqual(second.status()['stage'], 'EMERGENCY')
        self.registry.finish_poll(lease)
        self.assertIsNone(second.claim_poll())
        self.now = 16
        self.assertTrue(second.claim_poll())

    def test_leased_reader_sequence_survives_source_clock_regression(self):
        lease = self.registry.claim_poll()
        self.registry.observe(self.sample(100), lease_owner=lease)
        self.registry.finish_poll(lease)
        self.now = 61
        lease = self.registry.claim_poll()
        self.registry.observe(self.sample(1, used=95), lease_owner=lease)
        self.assertEqual(self.registry.status()['stage'], 'EMERGENCY')
        self.assertEqual(self.registry.db.execute('SELECT MAX(sequence) FROM samples').fetchone()[0], 2)

    def test_shared_scope_and_policy_cannot_be_silently_replaced(self):
        with self.assertRaises(SupervisionError):
            QuotaRegistry(self.path, 'other-account', self.policy)
        policy = copy.deepcopy(self.policy)
        policy['thresholds']['weekly'] = [30, 20, 10]
        with self.assertRaises(SupervisionError):
            QuotaRegistry(self.path, 'synthetic-account', policy)

    def test_clock_restart_invalidates_freshness_and_preserves_gate(self):
        self.registry.observe(self.sample(used=95))
        second = QuotaRegistry(self.path, 'synthetic-account', self.policy, epoch='new-boot')
        self.addCleanup(second.close)
        self.assertEqual(second.status()['stage'], 'UNKNOWN')
        self.assertFalse(second.status()['admission'])

    def test_provider_window_positions_are_not_hard_coded(self):
        result = normalize_codex({'rateLimits': {'limitId': 'codex', 'primary': {'usedPercent': 25, 'windowDurationMins': 10080, 'resetsAt': 1001000000}, 'secondary': None}}, 1)
        self.assertEqual(result['windows'][0]['duration_minutes'], 10080)
        self.assertEqual(self.registry.observe(result)['windows'][0]['kind'], 'weekly')

    def test_invalid_and_unbounded_inputs_are_rejected(self):
        for value in (float('nan'), True, -1, 101):
            with self.subTest(value=value), self.assertRaises(SupervisionError):
                self.registry.observe(self.sample(used=value))
        policy = copy.deepcopy(self.policy)
        policy['thresholds']['short'] = [10, 20, 30]
        with self.assertRaises(SupervisionError):
            validate_policy(policy)

    def test_fake_provider_transport_uses_no_thread_or_turn_requests(self):
        body = '''import json,sys
for line in sys.stdin:
 value=json.loads(line)
 method=value['method']
 assert method in ('initialize','initialized','account/rateLimits/read')
 if method=='initialize': print(json.dumps({'id':value['id'],'result':{}}),flush=True)
 if method=='account/rateLimits/read': print(json.dumps({'id':value['id'],'result':{'rateLimits':{'limitId':'codex','primary':{'usedPercent':25,'windowDurationMins':10080,'resetsAt':1001000000}}}}),flush=True)
'''
        result = CodexQuotaReader([sys.executable, '-c', body], timeout=2).read()
        self.assertEqual(result['windows'][0]['used_percent'], 25)

    def test_stalled_provider_read_has_a_bounded_deadline(self):
        with self.assertRaises(TimeoutError):
            CodexQuotaReader([sys.executable, '-c', 'import time; time.sleep(10)'], timeout=0.2).read()

    def test_read_only_provider_startup_has_actionable_redacted_diagnostic(self):
        body = 'import sys; sys.stderr.write("Error: Read-only file system; private-auth-marker\\n"); sys.stderr.flush(); sys.exit(1)'
        with self.assertRaisesRegex(ValueError, 'host_read_only') as caught:
            CodexQuotaReader([sys.executable, '-c', body], timeout=2).read()
        self.assertNotIn('private-auth-marker', str(caught.exception))

    def test_provider_stderr_is_not_parsed_as_quota_or_persisted(self):
        body = '''import json,sys
sys.stderr.write('private-auth-marker\\n'*10000); sys.stderr.flush()
for line in sys.stdin:
 value=json.loads(line)
 if value['method']=='initialize': print(json.dumps({'id':value['id'],'result':{}}),flush=True)
 if value['method']=='account/rateLimits/read': print(json.dumps({'id':value['id'],'result':{'rateLimits':{'primary':{'usedPercent':25,'windowDurationMins':10080,'resetsAt':1001000000}}}}),flush=True)
'''
        result = CodexQuotaReader([sys.executable, '-c', body], timeout=3).read()
        self.assertEqual(result['windows'][0]['used_percent'], 25)
        self.assertNotIn('private-auth-marker', json.dumps(result))

    def test_provider_closing_without_stderr_reports_generic_host_hint(self):
        with self.assertRaisesRegex(ValueError, 'startup and host permissions'):
            CodexQuotaReader([sys.executable, '-c', 'pass'], timeout=2).read()

    def test_excessive_provider_diagnostics_are_bounded(self):
        body = 'import sys,time; sys.stderr.write("x"*(2*1024*1024)); sys.stderr.flush(); time.sleep(10)'
        with self.assertRaisesRegex(ValueError, 'diagnostics exceed'):
            CodexQuotaReader([sys.executable, '-c', body], timeout=3).read()


if __name__ == '__main__':
    unittest.main()
