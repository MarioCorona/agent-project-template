# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Replay supervision failures with a deterministic clock and real SQLite state."""

from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from src.guardian import Controller, Policy, SupervisionError


POLICY = Policy(max_launches=8, reserved_review=1, reserved_recovery=2,
                max_guardian_calls=1, max_nonprogress_handoffs=2,
                repeated_finding_threshold=2, liveness_seconds=90,
                progress_seconds=600, run_seconds=1800, wait_seconds=300,
                milestone_interval_seconds=60, max_milestones_per_run=4)
ROOT = Path(__file__).resolve().parents[1]


class GuardianTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.database = self.root / '.agent-runtime/guardian/state.sqlite'
        self.time = 100.0
        self.controller = Controller(self.database, self.root, POLICY, clock=lambda: self.time, scope='boot-A')
        self.addCleanup(lambda: self.controller.close())

    def assignment(self, run='r1', work='w1', category='work', role='implementer'):
        return dict(work_item_id=work, scope_key=work + ':contract', task_id='task-' + run,
                    run_id=run, agent_id='agent-' + run, role=role, category=category,
                    target_revision='sha256:input-A', dependency_revisions={},
                    acceptance_criteria=['contract verified'])

    def register(self, run='r1', work='w1', category='work', role='implementer'):
        return self.controller.register(self.assignment(run, work, category, role))

    def event(self, sequence, run='r1', kind='pulse', state='STARTING', **extra):
        return dict(v=1, run_id=run, sequence=sequence, event_type=kind, state=state, **extra)

    def artifact(self, name='result.txt', content='Verified contract result'):
        path = self.root / name
        path.write_text(content)
        return dict(path=name, sha256=hashlib.sha256(content.encode()).hexdigest())

    def milestone(self, sequence=1, run='r1', evidence=None):
        event = self.event(sequence, run, kind='milestone', activity_id='check-contract',
                           evidence_refs=evidence or [self.artifact()])
        return self.controller.ingest(event, 'agent')

    def finish(self, run='r1', sequence=1, state='INTERRUPTED'):
        return self.controller.ingest(self.event(sequence, run, kind='state', state=state), 'agent')

    def causes(self):
        return {a['cause'] for a in self.controller.inspect()['alerts']}

    def test_pulses_are_live_but_cannot_renew_progress_or_budget(self):
        self.register()
        for sequence in range(1, 8):
            self.time += 89
            self.controller.ingest(self.event(sequence), 'runner', fresh=True)
        self.assertIn('progress_stalled', self.causes())
        self.assertNotIn('telemetry_stale', self.causes())
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM milestones').fetchone()[0], 0)

    def test_duplicate_and_replayed_events_do_not_refresh_liveness(self):
        self.register()
        event = self.event(3)
        self.controller.ingest(event, 'runner', fresh=True)
        self.time += 100
        self.assertEqual(self.controller.ingest(event, 'runner', fresh=True)['status'], 'ignored')
        self.assertEqual(self.controller.ingest(self.event(2), 'runner', fresh=True)['status'], 'ignored')
        self.assertIn('telemetry_stale', self.causes())

    def test_backlogged_runner_pulse_does_not_establish_fresh_liveness(self):
        self.register()
        self.controller.ingest(self.event(1), 'runner', fresh=False)
        self.assertIn('liveness_unknown', self.causes())
        self.controller.ingest(self.event(2), 'runner', fresh=True)
        self.assertNotIn('liveness_unknown', self.causes())

    def test_unknown_runs_and_invalid_sequences_are_rejected(self):
        self.register()
        for event in (self.event(1, run='unknown'), self.event(True), self.event(0)):
            with self.subTest(event=event), self.assertRaises(SupervisionError):
                self.controller.ingest(event, 'runner')
        self.assertEqual(self.controller.run('r1')['sequence'], 0)

    def test_unverified_claim_does_not_reset_progress(self):
        self.register()
        self.time += 610
        self.milestone()
        self.assertIn('progress_stalled', self.causes())
        result = self.controller.confirm_progress('r1', 1, 'outcome-1', 'coordinator')
        self.assertTrue(result['progress_confirmed'])
        self.assertFalse(result['design_approved'])
        self.assertNotIn('progress_stalled', self.causes())

    def test_hash_changed_evidence_and_self_verification_fail(self):
        self.register()
        self.milestone()
        with self.assertRaises(SupervisionError):
            self.controller.confirm_progress('r1', 1, 'one', 'agent-r1')
        (self.root / 'result.txt').write_text('Changed after reporting')
        with self.assertRaises(SupervisionError):
            self.controller.confirm_progress('r1', 1, 'one', 'coordinator')
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM progress').fetchone()[0], 0)

    def test_renamed_evidence_does_not_create_progress(self):
        self.register()
        self.milestone()
        self.controller.confirm_progress('r1', 1, 'one', 'coordinator')
        self.time += 61
        self.milestone(2, evidence=[self.artifact('renamed.txt')])
        result = self.controller.confirm_progress('r1', 2, 'renamed-outcome', 'coordinator')
        self.assertEqual(result['status'], 'duplicate_evidence')

    def test_rate_limit_retains_sequence_for_later_retry_and_terminal_handoff(self):
        self.register()
        self.milestone()
        self.time += 1
        result = self.milestone(2, evidence=[self.artifact('other.txt', 'New result')])
        self.assertEqual(result['status'], 'rate_limited')
        self.assertTrue(result['retain_evidence'])
        self.assertEqual(self.controller.run('r1')['sequence'], 1)
        event = self.event(2, kind='state', state='COMPLETED', activity_id='final', evidence_refs=[self.artifact('other.txt', 'New result')])
        self.controller.ingest(event, 'agent')
        self.assertEqual(self.controller.run('r1')['state'], 'COMPLETED')

    def test_terminal_evidence_has_reserved_history_slot(self):
        self.register()
        for sequence in range(1, 5):
            self.milestone(sequence, evidence=[self.artifact(content=str(sequence))])
            self.time += 61
        with self.assertRaises(SupervisionError):
            self.milestone(5)
        self.controller.ingest(self.event(5, kind='state', state='COMPLETED', activity_id='final', evidence_refs=[self.artifact(content='Final report')]), 'agent')
        self.assertEqual(self.controller.run('r1')['milestone_count'], 5)

    def test_oversized_pulse_and_agent_pulse_are_rejected(self):
        self.register()
        with self.assertRaises(SupervisionError):
            self.controller.ingest(self.event(1), 'agent')
        event = self.event(1)
        event['extra'] = 'x' * 600
        with self.assertRaises(SupervisionError):
            self.controller.ingest(event, 'runner')
        self.assertEqual(self.controller.run('r1')['sequence'], 0)

    def test_two_nonprogress_handoffs_block_ordinary_retry_and_allow_diagnosis(self):
        self.register(); self.finish()
        self.register('r2'); self.finish('r2')
        self.assertIn('nonprogress_handoffs', self.causes())
        with self.assertRaises(SupervisionError):
            self.register('r3')
        self.register('g1', category='guardian', role='guardian')
        with self.assertRaises(SupervisionError):
            self.register('g2', category='guardian', role='guardian')

    def test_repeated_finding_is_counted_once_per_run_and_never_auto_closed(self):
        self.register()
        for sequence in (1, 2):
            event = self.event(sequence, kind='milestone', activity_id='review', finding_fingerprints=['clause:cancel/contradiction'])
            self.controller.ingest(event, 'agent')
            self.time += 61
        self.assertNotIn('repeated_finding', self.causes())
        self.finish(sequence=3)
        self.register('r2')
        self.controller.ingest(self.event(1, 'r2', kind='milestone', activity_id='review', finding_fingerprints=['clause:cancel/contradiction']), 'agent')
        self.assertIn('repeated_finding', self.causes())
        self.controller.inspect(); self.controller.inspect()
        self.assertEqual(self.controller.db.execute("SELECT COUNT(*) FROM incidents WHERE cause='repeated_finding'").fetchone()[0], 1)
        self.assertEqual(self.controller.db.execute('SELECT resolved FROM findings').fetchone()[0], 0)

    def test_completion_is_not_accepted_without_evidence_and_all_criteria(self):
        self.register()
        self.milestone()
        self.finish(sequence=2, state='COMPLETED')
        self.assertIn('unverified_completion', self.causes())
        with self.assertRaises(SupervisionError):
            self.controller.accept_completion('r1', 'coordinator', ['contract verified'])
        self.controller.confirm_progress('r1', 1, 'one', 'coordinator')
        with self.assertRaises(SupervisionError):
            self.controller.accept_completion('r1', 'coordinator', [])
        result = self.controller.accept_completion('r1', 'coordinator', ['contract verified'])
        self.assertFalse(result['design_approved'])
        self.assertNotIn('unverified_completion', self.causes())
        with self.assertRaises(SupervisionError):
            self.controller.ingest(self.event(3), 'runner', fresh=True)

    def test_restart_preserves_launches_and_requires_fresh_observation(self):
        self.register()
        self.controller.ingest(self.event(1), 'runner', fresh=True)
        self.controller.close()
        self.time += 10
        self.controller = Controller(self.database, self.root, clock=lambda: self.time, scope='boot-A')
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)
        self.assertIn('liveness_unknown', self.causes())
        self.controller.ingest(self.event(2), 'runner', fresh=True)
        self.assertNotIn('liveness_unknown', self.causes())
        alias = self.assignment('r2', work='renamed')
        alias['scope_key'] = 'w1:contract'
        with self.assertRaises(SupervisionError):
            self.controller.register(alias)

    def test_changed_clock_scope_cannot_fabricate_elapsed_time(self):
        self.register()
        self.controller.close()
        self.time = 1
        self.controller = Controller(self.database, self.root, clock=lambda: self.time, scope='boot-B')
        self.assertIn('clock_unknown', self.causes())
        self.assertNotIn('run_allowance_exceeded', self.causes())
        with self.assertRaises(SupervisionError):
            self.register('r2')
        self.finish()
        self.register('r2')
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 2)

    def test_dependency_waits_cycles_and_missing_owner(self):
        self.register('r1', work='w1'); self.register('r2', work='w2')
        for run, dependency in (('r1', 'r2'), ('r2', 'r1')):
            self.controller.ingest(self.event(1, run, kind='state', state='WAITING_FOR_DEPENDENCY', waiting_on=[dependency]), 'agent')
        self.assertIn('dependency_cycle', self.causes())
        self.time += 400
        self.assertNotIn('progress_stalled', self.causes())
        self.assertIn('dependency_wait_exceeded', self.causes())
        self.finish('r2', sequence=2)
        self.assertIn('missing_dependency', self.causes())

    def test_absolute_runtime_is_not_renewed_by_pulses(self):
        self.register()
        self.time += 1801
        self.controller.ingest(self.event(1), 'runner', fresh=True)
        self.assertIn('run_allowance_exceeded', self.causes())
        self.assertTrue(all(not a['automatic_cancellation'] for a in self.controller.inspect()['alerts']))

    def test_launch_reservations_survive_renamed_tasks_and_review_is_protected(self):
        for index in range(5):
            self.register('r' + str(index))
        with self.assertRaises(SupervisionError):
            self.register('normal-6')
        self.register('g1', category='guardian', role='guardian')
        self.register('repair', category='recovery')
        self.register('final-review', category='review', role='lld-auditor')
        self.assertEqual(self.controller.inspect()['work_items'][0]['remaining_launches'], 0)
        with self.assertRaises(SupervisionError):
            self.register('extra', category='review', role='lld-auditor')

    def test_unconfirmed_policy_change_is_rejected(self):
        with self.assertRaises(SupervisionError):
            other = Controller(self.database, self.root, replace(POLICY, max_launches=9))
            other.close()

    def test_concurrent_registrations_cannot_overspend_normal_allowance(self):
        def attempt(index):
            controller = Controller(self.database, self.root, clock=lambda: self.time, scope='boot-A')
            try:
                controller.register(self.assignment('parallel-' + str(index)))
                return True
            except SupervisionError:
                return False
            finally:
                controller.close()
        with ThreadPoolExecutor(max_workers=4) as executor:
            successes = list(executor.map(attempt, range(10)))
        self.assertEqual(sum(successes), 5)
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 5)

    def test_unknown_finding_resolution_rolls_back_progress_confirmation(self):
        self.register()
        self.milestone()
        with self.assertRaises(SupervisionError):
            self.controller.confirm_progress('r1', 1, 'one', 'coordinator', ['nonexistent'])
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM progress').fetchone()[0], 0)
        self.assertEqual(self.controller.db.execute('SELECT confirmed FROM milestones').fetchone()[0], 0)

    def test_evidence_cannot_escape_workspace(self):
        self.register()
        event = self.event(1, kind='milestone', activity_id='bad', evidence_refs=[dict(path='../outside', sha256='0' * 64)])
        self.controller.ingest(event, 'agent')
        with self.assertRaises(SupervisionError):
            self.controller.confirm_progress('r1', 1, 'outside', 'coordinator')

    def test_cli_replays_real_files_without_models(self):
        workspace = self.root / 'cli'; workspace.mkdir()
        policy = self.root / 'policy.json'; policy.write_text(json.dumps(POLICY.__dict__))
        assignment = self.root / 'assignment.json'; assignment.write_text(json.dumps(self.assignment()))
        event = self.root / 'event.json'; event.write_text(json.dumps(self.event(1)))
        def command(*args):
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(workspace), '--session', 'simulation', *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        command('init', '--policy', str(policy))
        command('register', '--assignment', str(assignment))
        command('event', '--input', str(event), '--source', 'runner', '--fresh')
        state = command('inspect')
        self.assertEqual(state['model_calls'], 0)
        self.assertIsNone(state['metered_tokens'])
        self.assertEqual(state['runs'][0]['sequence'], 1)


if __name__ == '__main__':
    unittest.main()
