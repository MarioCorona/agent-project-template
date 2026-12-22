# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Explicit plan gates, task transitions, evidence freshness and portable handoffs."""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import feature_plans, project_features
from scripts import project_start
from scripts.feature_context import active_feature
from scripts.feature_plan_context import GATES, assess
from scripts.initialize_project import configuration_text
from scripts.toolkit_distribution import ROOT
from fakes import requires_symlinks


class FeaturePlanTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.project = self.base / 'existing project'
        self.project.mkdir()
        self.write('api.py', 'Existing API.\n')
        self.write('view.py', 'Existing UI.\n')
        self.write('AGENTS.md', 'Preserve the existing application rules.\n')
        self.write('docs/design/HLD.md', '# Existing overall design\n')
        self.write('reviews.txt', 'Explicit review transcript from the project owner.\n')
        answers = dict(chat_language='Spanish', documentation_language='English', title='Export history',
            goal='Let the owner download their records.', acceptance_criteria=['Only owned records are exported.'],
            scope='One export format.', compatibility='Preserve interfaces.', constraints=['No new service.'],
            verification_checks=['Check owner authorization and the export UI.'])
        self.input = self.base / 'input.json'
        self.input.write_text(json.dumps(answers), encoding='utf-8')
        project_features.feature(self.project, answers_file=self.input)
        self.plan = dict(summary='Add an authorized export and its UI.', affected_paths=['api.py', 'view.py'],
            design_refs=[dict(kind='hld', path='docs/design/HLD.md', reason='Review compatibility with the existing boundary.')],
            checks=[dict(id='check-api', description='Owner isolation regression.', command='touch MUST_NOT_RUN', cwd='.'),
                    dict(id='check-view', description='UI regression.', command=None, cwd='.')],
            tasks=[dict(id='task-api', title='Implement the owner export.', depends_on=[], paths=['api.py'],
                        acceptance_criteria=['Only owned records are exported.'], check_ids=['check-api']),
                   dict(id='task-view', title='Expose the export in the UI.', depends_on=['task-api'], paths=['view.py'],
                        acceptance_criteria=['The owner can request an export.'], check_ids=['check-view'])])

    def write(self, name, content):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8', newline='\n')
        return path

    def input_file(self, value):
        self.input.write_text(json.dumps(value), encoding='utf-8')
        return self.input

    def install(self, plan=None, **kwargs):
        return feature_plans.operate(self.project, plan_file=self.input_file(self.plan if plan is None else plan), **kwargs)

    def status(self):
        return feature_plans.operate(self.project, status_only=True)['progress']

    def approve(self, gate=None, authority='user', decision='approved'):
        values = [dict(gate=key, decision=decision, authority=authority, actor='Project owner' if authority == 'user' else 'Independent reviewer',
                       note='Explicitly reviewed the governing revision and its scope.', evidence=['reviews.txt'])
                  for key in ([gate] if gate else GATES)]
        return feature_plans.operate(self.project, approval_file=self.input_file(values))

    def check(self, key, result='passed'):
        name = key + '.log'
        self.write(name, 'Observed check result: ' + result + '\n')
        return feature_plans.operate(self.project, check_file=self.input_file(dict(check_id=key, result=result,
            note='Recorded the actual observed check output.', evidence=[name])))

    def task(self, key, state):
        return feature_plans.operate(self.project, task=key, state=state, note='Explicit test transition: ' + state)

    def snapshot(self):
        return {p.relative_to(self.project).as_posix():p.read_bytes() for p in self.project.rglob('*') if p.is_file()}

    def complete(self):
        self.install()
        self.approve()
        for key, check in (('task-api', 'check-api'), ('task-view', 'check-view')):
            self.task(key, 'in_progress')
            self.check(check)
            self.task(key, 'done')

    def test_plan_upgrade_preserves_intake_notes_configuration_and_pin(self):
        path = self.project / 'docs/features/feature-001.md'
        path.write_bytes(path.read_bytes() + b'\r\nOwner notes must survive.\r\n')
        config = self.write('PROJECT_CONFIG.md', configuration_text(dict(chat_language='Spanish', documentation_language='English',
            hld_approval='user', lld_approval='user'), ''))
        pin = self.write('.agents-monitor.json', '{"existing":"pin"}\n')
        before = {name:(self.project/name).read_bytes() for name in ('api.py', 'view.py', 'AGENTS.md', 'PROJECT_CONFIG.md', '.agents-monitor.json')}
        result = self.install()
        record = active_feature(self.project)
        self.assertEqual(record['schema_version'], 2)
        self.assertEqual(record['implementation']['revision'], 1)
        self.assertEqual(result['progress']['phase'], 'needs_approval')
        self.assertTrue(path.read_bytes().endswith(b'\r\nOwner notes must survive.\r\n'))
        for name, content in before.items():
            self.assertEqual((self.project/name).read_bytes(), content)
        self.assertEqual(result['checks_run'], result['model_calls'], 0)
        self.assertFalse((self.project/'MUST_NOT_RUN').exists())

    def test_status_and_dry_run_are_read_only_and_repeated_plan_is_idempotent(self):
        before = self.snapshot()
        result = self.install(dry_run=True)
        self.assertEqual(result['status'], 'planned')
        self.assertEqual(self.snapshot(), before)
        self.install()
        before = self.snapshot()
        self.status()
        self.install()
        self.assertEqual(self.snapshot(), before)

    def test_task_dependencies_and_explicit_reviews_gate_implementation(self):
        self.install()
        with self.assertRaisesRegex(ValueError, 'approval'):
            self.task('task-api', 'in_progress')
        self.approve()
        self.assertEqual(self.status()['ready_tasks'], ['task-api'])
        with self.assertRaisesRegex(ValueError, 'dependencies'):
            self.task('task-view', 'in_progress')
        with self.assertRaisesRegex(ValueError, 'Start the task'):
            self.task('task-api', 'done')
        self.task('task-api', 'in_progress')
        with self.assertRaisesRegex(ValueError, 'evidence'):
            self.task('task-api', 'done')
        self.check('check-api')
        self.task('task-api', 'done')
        self.assertEqual(self.status()['ready_tasks'], ['task-view'])

    def test_delivery_requires_all_tasks_fresh_checks_and_separate_user_acceptance(self):
        self.install()
        self.approve()
        with self.assertRaisesRegex(ValueError, 'Delivery requires'):
            self.approve('delivery')
        self.task('task-api', 'in_progress')
        self.write('api.py', 'Implemented API.\n')
        self.check('check-api')
        self.task('task-api', 'done')
        self.task('task-view', 'in_progress')
        self.write('view.py', 'Implemented UI.\n')
        self.check('check-view')
        self.task('task-view', 'done')
        self.assertEqual(self.status()['phase'], 'needs_verification')
        self.check('check-api')
        self.assertEqual(self.status()['phase'], 'needs_acceptance')
        self.approve('delivery')
        self.assertTrue(self.status()['delivery_accepted'])
        self.assertEqual(self.status()['phase'], 'accepted')
        self.write('api.py', 'Edited after acceptance.\n')
        self.assertFalse(self.status()['delivery_accepted'])
        self.assertEqual(self.status()['phase'], 'needs_verification')

    def test_failed_missing_and_edited_evidence_cannot_complete_a_task(self):
        self.install()
        self.approve()
        self.task('task-api', 'in_progress')
        self.check('check-api', 'failed')
        self.assertEqual(self.status()['phase'], 'blocked')
        with self.assertRaises(ValueError):
            self.task('task-api', 'done')
        self.check('check-api')
        self.write('check-api.log', 'Edited artifact.\n')
        self.assertEqual(self.status()['checks']['check-api'], 'stale')
        self.check('check-api')
        (self.project/'check-api.log').unlink()
        self.assertEqual(self.status()['checks']['check-api'], 'stale')

    def test_plan_changes_require_explicit_revision_and_reset_progress_with_history(self):
        self.complete()
        plan = deepcopy(self.plan)
        plan['summary'] = 'Reviewed expanded scope.'
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, '--revise'):
            self.install(plan)
        self.assertEqual(self.snapshot(), before)
        self.install(plan, revise=True, note='User requested the changed scope.')
        record = active_feature(self.project)['implementation']
        self.assertEqual(record['revision'], 2)
        self.assertEqual(record['approvals'], {})
        self.assertEqual(record['verification'], {})
        self.assertTrue(all(t['state'] == 'pending' for t in record['tasks'].values()))
        self.assertGreater(len(record['events']), 4)
        self.assertTrue(any(self.project.rglob('.agents-monitor-recovery/*/previous')))

    def test_intake_and_governing_policy_changes_invalidate_prior_reviews(self):
        self.install()
        self.approve()
        project_features.feature(self.project, answers_file=self.input_file({'goal':'A corrected observable goal.'}))
        self.assertEqual(self.status()['phase'], 'needs_reconciliation')
        with self.assertRaises(ValueError):
            self.task('task-api', 'in_progress')
        self.install(revise=True, note='Reviewed corrected feature inputs.')
        self.approve()
        self.write('AGENTS.md', 'Changed implementation policy.\n')
        self.assertEqual(self.status()['phase'], 'needs_reconciliation')

    def test_recovery_data_and_line_endings_do_not_change_static_instruction_authority(self):
        self.install()
        self.approve()
        path = self.project/'AGENTS.md'
        path.write_bytes(path.read_bytes().replace(b'\n',b'\r\n'))
        self.assertTrue(self.status()['basis_current'])
        with path.open('ab') as stream:
            stream.write(b'\n<!-- guardian-checkpoint:start -->\nSynthetic recovery data.\n<!-- guardian-checkpoint:end -->\n')
        self.assertTrue(self.status()['basis_current'])

    def test_agents_cannot_claim_user_gates_or_deferred_design_authority(self):
        self.install()
        with self.assertRaisesRegex(ValueError, 'authority'):
            self.approve('scope', authority='agents')
        self.write('PROJECT_CONFIG.md', configuration_text(dict(hld_approval=None, lld_approval='user'), ''))
        self.install(revise=True, note='Reconcile the explicit project policy.')
        with self.assertRaisesRegex(ValueError, 'Resolve the saved'):
            self.approve('hld')

    def test_configured_agent_design_review_requires_confirmed_criteria(self):
        self.write('PROJECT_CONFIG.md', configuration_text(dict(hld_approval='agents', hld_criteria='Independent review with evidence.',
            lld_approval='user'), ''))
        self.install()
        self.approve('hld', authority='agents')
        self.approve('requirements', authority='agents')
        self.assertNotIn('hld', self.status()['pending_approvals'])
        with self.assertRaises(ValueError):
            self.approve('lld', authority='agents')

    def test_review_rejection_and_changed_review_artifacts_reopen_gates(self):
        self.install()
        self.approve()
        self.approve('scope', decision='changes_requested')
        self.assertIn('scope', self.status()['pending_approvals'])
        self.approve('scope')
        self.write('reviews.txt', 'Review transcript was changed.\n')
        self.assertEqual(self.status()['pending_approvals'], list(GATES))

    def test_changed_governing_design_requires_explicit_revision(self):
        self.install()
        self.approve()
        self.write('docs/design/HLD.md', '# Changed governing revision\n')
        self.assertEqual(self.status()['phase'], 'needs_reconciliation')
        with self.assertRaises(ValueError):
            self.task('task-api', 'in_progress')

    def test_pending_agent_criteria_do_not_grant_review_authority(self):
        self.write('PROJECT_CONFIG.md', configuration_text(dict(hld_approval='agents', hld_criteria='Pending', lld_approval='user'), ''))
        self.install()
        with self.assertRaisesRegex(ValueError, 'Resolve the saved'):
            self.approve('hld', authority='agents')

    def test_project_scope_changes_bind_reviews_but_supervision_offer_does_not(self):
        answers = dict(hld_approval='user', lld_approval='user', scope='Original product boundary.', supervision_startup='disabled')
        self.write('PROJECT_CONFIG.md', configuration_text(answers, ''))
        self.install()
        self.approve()
        answers['supervision_startup'] = 'enabled'
        self.write('PROJECT_CONFIG.md', configuration_text(answers, ''))
        self.assertTrue(self.status()['basis_current'])
        answers['scope'] = 'Changed product boundary.'
        self.write('PROJECT_CONFIG.md', configuration_text(answers, ''))
        self.assertFalse(self.status()['basis_current'])

    def test_reopening_a_task_resets_descendants_checks_and_delivery_acceptance(self):
        self.complete()
        self.approve('delivery')
        self.task('task-api', 'pending')
        work = active_feature(self.project)['implementation']
        self.assertTrue(all(t['state'] == 'pending' for t in work['tasks'].values()))
        self.assertEqual(work['verification'], {})
        self.assertNotIn('delivery', work['approvals'])
        self.assertEqual(self.status()['ready_tasks'], ['task-api'])

    def test_new_verification_after_acceptance_requires_fresh_user_acceptance(self):
        self.complete()
        self.approve('delivery')
        self.check('check-api', 'failed')
        self.assertFalse(self.status()['delivery_accepted'])
        self.check('check-api')
        self.assertEqual(self.status()['phase'], 'needs_acceptance')
        self.approve('delivery')
        self.assertTrue(self.status()['delivery_accepted'])

    def test_invalid_dags_paths_checks_and_duplicate_ids_fail_before_writes(self):
        cases = []
        for change in ('cycle','missing','path','duplicate','check','cwd','bad-type','reserved-path'):
            plan = deepcopy(self.plan)
            if change=='cycle': plan['tasks'][0]['depends_on']=['task-view']
            if change=='missing': plan['tasks'][0]['depends_on']=['unknown']
            if change=='path': plan['affected_paths'][0]='../outside.py'
            if change=='duplicate': plan['tasks'][1]['id']='task-api'
            if change=='check': plan['tasks'][1]['check_ids']=['unknown']
            if change=='cwd': plan['checks'][0]['cwd']='missing-directory'
            if change=='bad-type': plan['design_refs'][0]['kind']=[]
            if change=='reserved-path':
                plan['affected_paths'][0]='CON.py'
                plan['tasks'][0]['paths']=['CON.py']
            cases.append(plan)
        before = self.snapshot()
        for plan in cases:
            with self.subTest(plan=plan):
                with self.assertRaises(ValueError):
                    self.install(plan)
                self.assertEqual(self.snapshot(), before)

    @requires_symlinks
    def test_symlinked_source_and_evidence_are_rejected(self):
        outside = self.base/'outside.py'
        outside.write_text('Outside source.\n', encoding='utf-8')
        (self.project/'api.py').unlink()
        (self.project/'api.py').symlink_to(outside)
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, 'symlink'):
            self.install()
        self.assertEqual(self.snapshot(), before)

    def test_crlf_feature_document_can_upgrade_and_track_without_losing_notes(self):
        path = self.project/'docs/features/feature-001.md'
        path.write_bytes(path.read_bytes().replace(b'\n',b'\r\n') + b'\r\nOwner review notes.\r\n')
        self.install()
        self.approve()
        self.assertTrue(path.read_bytes().endswith(b'\r\nOwner review notes.\r\n'))

    def test_concurrent_document_edits_are_preserved(self):
        self.install()
        real_replace = feature_plans.replace_file
        path = self.project/'docs/features/feature-001.md'
        def concurrent(destination, content, previous=None):
            with destination.open('ab') as stream:
                stream.write(b'\nLate owner notes.\n')
            real_replace(destination, content, previous)
        with patch.object(feature_plans, 'replace_file', side_effect=concurrent):
            with self.assertRaisesRegex(ValueError, 'changed'):
                self.approve('scope')
        self.assertIn('Late owner notes.', path.read_text(encoding='utf-8'))
        self.assertEqual(active_feature(self.project)['implementation']['approvals'], {})

    def test_cli_plan_status_and_invalid_flag_combinations(self):
        self.input_file(self.plan)
        command = [sys.executable, str(ROOT/'scripts/agents_monitor.py'), 'feature', str(self.project)]
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        def invoke(args, code=0):
            result = subprocess.run([*command,*args], capture_output=True, text=True, env=environment, timeout=30)
            self.assertEqual(result.returncode, code, result.stdout+result.stderr)
            return json.loads(result.stdout or result.stderr)
        invoke(['--plan',str(self.input)])
        before = self.snapshot()
        self.assertEqual(invoke(['--status'])['progress']['phase'], 'needs_approval')
        invoke(['--task','task-api','--state','in_progress','--note','Attempt before approval'],1)
        invoke(['--state','done'],1)
        invoke(['--status','--refresh'],1)
        self.assertEqual(self.snapshot(), before)

    def test_large_ready_graph_keeps_native_start_prompt_bounded(self):
        ready = ['t' + str(i).zfill(3) + '-' + 'a' * 59 for i in range(100)]
        feature = dict(path='docs/features/feature-001.md', implementation={})
        progress = dict(phase='ready', next_action='Start the next authorized task.', ready_tasks=ready)
        with patch.object(project_start, 'active_feature', return_value=feature), \
                patch('scripts.feature_plan_context.assess', return_value=progress):
            prompt = project_start.startup_prompt(self.project)
        self.assertLess(len(prompt), 4000)
        self.assertIn(ready[0], prompt)
        self.assertNotIn(ready[-1], prompt)
        self.assertIn('complete ready-task list', prompt)


if __name__ == '__main__':
    unittest.main()
