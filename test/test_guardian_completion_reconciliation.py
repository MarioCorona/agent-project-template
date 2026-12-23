# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Verify accepted successor reconciliation without accepting historical claims."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from src.guardian import Controller, SupervisionError
from test_guardian_controller import POLICY


class CompletionReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / '.agent-runtime/guardian/state.sqlite'
        self.c = Controller(self.db, self.root, POLICY, clock=lambda: 100.0, scope='boot-A')
        self.addCleanup(lambda: self.c.close())
        self.finish('old', accepted=False)
        self.finish('new', accepted=True, category='recovery')
        self.decision = dict(run_id='old', replacement_run_id='new', verifier='coordinator',
                             reason='Later accepted review verifies the original bounded criteria.',
                             verified_criteria=['contract verified'])

    def finish(self, run, accepted, category='work', work='w'):
        self.c.register(dict(work_item_id=work, scope_key=work, task_id=run, run_id=run,
                             agent_id='agent-' + run, role='tester', category=category,
                             target_revision='input', dependency_revisions={},
                             acceptance_criteria=['contract verified']))
        p = self.root / (run + '.txt')
        p.write_text('Result ' + run)
        self.c.ingest(dict(v=1, run_id=run, sequence=1, event_type='state', state='COMPLETED',
                           activity_id='result', evidence_refs=[dict(path=p.name,
                           sha256=hashlib.sha256(p.read_bytes()).hexdigest())]), 'agent')
        if accepted:
            self.c.confirm_progress(run, 1, run + '-verified', 'coordinator')
            self.c.accept_completion(run, 'coordinator', ['contract verified'])

    def reconcile(self, **changes):
        return self.c.reconcile_completion(dict(self.decision, **changes), 'decision.json#sha256:example')

    def test_gate_clears_with_durable_link_and_original_claim_unchanged(self):
        before = self.c.inspect()
        original = dict(self.c.run('old'))
        milestones = list(self.c.db.execute('SELECT * FROM milestones WHERE run_id="old"'))
        with self.assertRaises(SupervisionError):
            self.c.register(dict(work_item_id='w', scope_key='w', task_id='next', run_id='next',
                                 agent_id='next', role='tester', category='work', target_revision='x',
                                 dependency_revisions={}, acceptance_criteria=['x']))
        self.assertTrue(any(a['cause'] == 'unverified_completion' for a in before['alerts']))
        (self.root / 'old.txt').write_text('Original report with appended resolution; still historically incomplete')
        result = self.reconcile()
        self.assertTrue(result['completion_reconciled'])
        self.assertFalse(result['original_accepted'])
        self.assertFalse(result['design_approved'])
        after = self.c.inspect()
        self.assertEqual(before['work_items'], after['work_items'])
        self.assertEqual(original, dict(self.c.run('old')))
        self.assertEqual([tuple(r) for r in milestones], [tuple(r) for r in self.c.db.execute('SELECT * FROM milestones WHERE run_id="old"')])
        self.assertEqual(after['alerts'], [])
        journal = after['completion_reconciliations'][0]
        self.assertEqual(journal['replacement_run_id'], 'new')
        self.assertEqual(journal['original_evidence'], milestones[0]['evidence'])
        self.c.close()
        self.c = Controller(self.db, self.root, clock=lambda: 200.0, scope='boot-B')
        self.assertEqual(self.c.inspect()['completion_reconciliations'][0], journal)
        self.assertEqual(self.c.run('old')['accepted'], 0)

    def test_same_work_and_later_accepted_successor_required(self):
        self.finish('foreign', True, work='other')
        self.finish('pending', False, category='recovery')
        for replacement in ['foreign', 'pending', 'old', 'unknown']:
            with self.subTest(replacement=replacement), self.assertRaises(SupervisionError):
                self.reconcile(replacement_run_id=replacement)
        with self.assertRaises(SupervisionError):
            self.reconcile(run_id='new')
        self.finish('later', False, category='recovery')
        with self.assertRaises(SupervisionError):
            self.reconcile(run_id='later')
        self.assertEqual(self.c.inspect()['completion_reconciliations'], [])

    def test_current_successor_evidence_is_revalidated(self):
        (self.root / 'new.txt').write_text('Changed after accepted review')
        with self.assertRaises(SupervisionError):
            self.reconcile()
        self.assertEqual(self.c.inspect()['completion_reconciliations'], [])

    def test_all_criteria_distinct_verifier_and_bounded_fields(self):
        for change in [dict(verified_criteria=[]), dict(verified_criteria=['wrong']),
                       dict(verifier='agent-old'), dict(verifier='agent-new'),
                       dict(reason=''), dict(reason='x' * 257), dict(extra=True)]:
            with self.subTest(change=change), self.assertRaises(SupervisionError):
                self.reconcile(**change)
        self.assertEqual(self.c.inspect()['completion_reconciliations'], [])

    def test_journal_cannot_be_overwritten_or_implicitly_accept_dependency(self):
        self.reconcile()
        with self.assertRaises(SupervisionError):
            self.reconcile(reason='Replacement claim')
        self.assertEqual(len(self.c.inspect()['completion_reconciliations']), 1)
        self.assertEqual(self.c.run('old')['accepted'], 0)
        self.assertEqual(self.c.run('old')['sequence'], 1)

    def test_other_unverified_claims_still_block_and_limits_remain(self):
        self.finish('unrelated', False, category='recovery')
        self.reconcile()
        state = self.c.inspect()
        alerts = [a for a in state['alerts'] if a['cause'] == 'unverified_completion']
        self.assertEqual(alerts[0]['details'], ['unrelated'])
        self.assertEqual(state['work_items'][0]['launches'], 3)
        self.assertEqual(state['work_items'][0]['max_launches'], POLICY.max_launches)

    def test_cli_hashes_workspace_decision_and_reports_original_unaccepted(self):
        p = self.root / 'decision.json'
        p.write_text(json.dumps(self.decision))
        cli = Path(__file__).resolve().parents[1] / 'scripts/guardian.py'
        cp = subprocess.run([sys.executable, str(cli), '--workspace', str(self.root),
                             'reconcile-completion', '--decision', str(p)], capture_output=True, text=True)
        self.assertEqual(cp.returncode, 0, cp.stderr + cp.stdout)
        self.assertFalse(json.loads(cp.stdout)['original_accepted'])
        row = self.c.inspect()['completion_reconciliations'][0]
        self.assertEqual(row['decision_ref'], 'decision.json#sha256:' + hashlib.sha256(p.read_bytes()).hexdigest())


if __name__ == '__main__':
    unittest.main()
