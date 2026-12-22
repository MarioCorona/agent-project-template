# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Explicit budget decisions preserve lineage, reservations and verification gates."""
import json
import hashlib
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from src.guardian import Controller, Policy, SupervisionError

ROOT = Path(__file__).resolve().parents[1]
POLICY = Policy(max_launches=3, reserved_review=1, reserved_recovery=1,
                max_guardian_calls=0, max_nonprogress_handoffs=3,
                repeated_finding_threshold=3, liveness_seconds=90,
                progress_seconds=600, run_seconds=1800, wait_seconds=300,
                milestone_interval_seconds=60, max_milestones_per_run=8)

class BudgetExtensionTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / '.agent-runtime/guardian/state.sqlite'
        self.c = Controller(self.db, self.root, POLICY, clock=lambda: 100, scope='boot-test')
        self.addCleanup(lambda: self.c.close())
        self.c.register(self.assignment('r1'))

    def assignment(self, run, work='w1', category='work', role='implementer'):
        return dict(work_item_id=work, scope_key=work+':fixed', task_id=run,
                    run_id=run, agent_id='agent-'+run, role=role, category=category,
                    target_revision='immutable-target', dependency_revisions={},
                    acceptance_criteria=['verified'])

    def finish(self, run='r1', state='FAILED'):
        self.c.ingest(dict(v=1,run_id=run,sequence=1,event_type='state',state=state),'agent')

    def decision(self, **changes):
        d=dict(work_item_id='w1',scope_key='w1:fixed',previous_limit=3,new_limit=6,
               authority='user-confirmed-coordinator',reason='Independent review and recovery')
        d.update(changes)
        return d

    def test_requires_reconciled_inactive_boundary(self):
        with self.assertRaisesRegex(SupervisionError,'active runs'):
            self.c.extend_work_budget(self.decision(),'decision.json#sha256:input')
        self.assertEqual(self.c.launch_limit('w1'),3)
        self.assertEqual(self.c.db.execute('SELECT COUNT(*) FROM work_budget_extensions').fetchone()[0],0)

    def test_persists_history_without_counter_or_policy_reset(self):
        self.finish()
        before=dict(self.c.db.execute('SELECT * FROM work').fetchone())
        run=dict(self.c.run('r1'))
        self.c.extend_work_budget(self.decision(),'decision.json#sha256:input')
        self.assertEqual(before,dict(self.c.db.execute('SELECT * FROM work').fetchone()))
        self.assertEqual(run,dict(self.c.run('r1')))
        other=Controller(self.db,self.root,clock=lambda:100,scope='boot-test')
        try:
            self.assertEqual(other.policy,POLICY)
            self.assertEqual(other.launch_limit('w1'),6)
            self.assertEqual(other.launch_limit('unextended'),3)
            item=other.inspect()['work_items'][0]
            self.assertEqual(item['launches'],1)
            self.assertEqual(item['remaining_launches'],5)
            self.assertEqual(item['budget_extensions'][0]['decision_ref'],'decision.json#sha256:input')
        finally:other.close()

    def test_rejects_unknown_scope_stale_or_nonincreasing_decisions_atomically(self):
        self.finish()
        for changes in [dict(work_item_id='unknown'),dict(scope_key='renamed'),
                        dict(previous_limit=2),dict(new_limit=3),dict(new_limit=2),
                        dict(new_limit=True),dict(authority=''),dict(reason='')]:
            with self.subTest(changes=changes),self.assertRaises(SupervisionError):
                self.c.extend_work_budget(self.decision(**changes),'decision.json#sha256:input')
        self.assertEqual(self.c.launch_limit('w1'),3)
        self.c.extend_work_budget(self.decision(),'decision.json#sha256:input')
        with self.assertRaisesRegex(SupervisionError,'Stale'):
            self.c.extend_work_budget(self.decision(),'decision.json#sha256:input')

    def test_extension_does_not_clear_unverified_completion_or_protected_slots(self):
        self.finish(state='COMPLETED')
        self.c.extend_work_budget(self.decision(),'decision.json#sha256:input')
        with self.assertRaisesRegex(SupervisionError,'Recovery required'):
            self.c.register(self.assignment('ordinary'))
        for n in range(2,6):
            self.c.register(self.assignment('r'+str(n),category='recovery'))
            self.finish('r'+str(n))
        with self.assertRaisesRegex(SupervisionError,'protected'):
            self.c.register(self.assignment('r6',category='recovery'))
        self.assertEqual(self.c.inspect()['work_items'][0]['launches'],5)
        self.assertFalse(self.c.run('r1')['accepted'])

    def test_cli_records_workspace_decision_reference(self):
        self.finish()
        decision=self.root/'decision.json';decision.write_text(json.dumps(self.decision()))
        result=subprocess.run([sys.executable,str(ROOT/'scripts/guardian.py'),'--workspace',str(self.root),
                               'extend-work-budget','--decision',str(decision)],text=True,capture_output=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(json.loads(result.stdout)['launches_preserved'],1)
        self.assertEqual(self.c.launch_limit('w1'),6)
        row=self.c.inspect()['work_items'][0]['budget_extensions'][0]
        self.assertEqual(row['decision_ref'],'decision.json#sha256:'+hashlib.sha256(decision.read_bytes()).hexdigest())
        self.assertEqual(row['previous_limit'],3)
        self.assertEqual(row['new_limit'],6)
