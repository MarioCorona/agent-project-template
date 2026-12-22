# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Role thresholds, preserved sources, bounded recovery, and native CLI arguments."""

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.guardian import Controller, Policy, SupervisionError
from src.guardian.compaction import Compaction, validate_policy
from src.guardian.launcher import Launcher, command_for
from src.guardian.monitor import Monitor
from src.guardian.routing import RuntimeRouter
from fakes import fake_executable, requires_symlinks

ROOT = Path(__file__).resolve().parents[1]


class CompactionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.controller = Controller(self.root / 'state.sqlite', self.root,
            Policy(**json.loads((ROOT / 'examples/guardian/policy.json').read_text())))
        self.addCleanup(self.controller.close)
        self.compactor = Compaction(self.controller)
        self.policy = json.loads((ROOT / 'examples/guardian/compaction-policy.json').read_text())
        self.compactor.configure(self.policy)
        self.assignment = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())
        self.router = RuntimeRouter(self.controller)
        self.router.configure(json.loads((ROOT / 'examples/guardian/routing.json').read_text()))
        self.router.reserve(self.assignment)
        self.handoff_path = self.root / 'docs/handoff.json'
        self.handoff_path.parent.mkdir()
        self.payload = json.loads((ROOT / 'examples/guardian/compaction-handoff.json').read_text())
        self.handoff_path.write_text(json.dumps(self.payload))

    def request(self, sequence=1, used=150000, safe=True, handoff='docs/handoff.json', session='context-1'):
        return self.compactor.request(session, 'lld-auditor', self.assignment['run_id'], sequence, used, 200000, safe, handoff)

    def confirm(self, request, sequence=2, used=100000, revalidated=True):
        return self.compactor.confirm(request['session'], request['pending']['request_id'], sequence, used, revalidated)

    def test_coordinator_and_specialist_native_thresholds(self):
        specialist = self.compactor.native_plan('lld-auditor', 'codex', 200000)
        coordinator = self.compactor.native_plan('coordinator', 'codex', 200000)
        self.assertEqual(specialist['threshold_tokens'], 150000)
        self.assertEqual(coordinator['threshold_tokens'], 140000)
        self.assertIn('model_auto_compact_token_limit_scope="total"', specialist['native_args'])
        self.assertIsNone(specialist['confirmed'])

    def test_guardian_keeps_fresh_incident_context_without_requested_native_threshold(self):
        plan = self.compactor.native_plan('guardian', 'codex')
        self.assertEqual(plan['mode'], 'FRESH_INCIDENT_CONTEXT')
        self.assertEqual(plan['native_args'], [])

    def test_unknown_window_and_unsupported_claude_sizes_are_not_guessed(self):
        for capacity in (None, True, 0):
            with self.subTest(capacity=capacity), self.assertRaises(SupervisionError):
                self.compactor.native_plan('tester', 'codex', capacity)
        with self.assertRaisesRegex(SupervisionError, '100000'):
            self.compactor.native_plan('tester', 'claude', 100000)
        self.assertEqual(self.compactor.native_plan('tester', 'claude', 200000)['native_args'], ['--autocompact', '150000'])

    def test_safe_point_and_saved_handoff_are_required(self):
        self.assertEqual(self.request(used=100000)['action'], 'NOT_DUE')
        self.assertEqual(self.request(sequence=2, safe=False)['action'], 'WAIT_FOR_SAFE_POINT')
        self.assertEqual(self.request(sequence=3, handoff=None)['action'], 'SAVE_HANDOFF')
        result = self.request(sequence=4)
        self.assertEqual(result['action'], 'COMPACT')
        self.assertEqual(result['attempts'], 1)
        self.assertEqual(result['pending']['handoff_ref']['sha256'], hashlib.sha256(self.handoff_path.read_bytes()).hexdigest())

    def test_host_confirmation_preserves_work_and_acceptance_counters(self):
        before = dict(self.controller.run(self.assignment['run_id']))
        result = self.confirm(self.request())
        self.assertEqual(result['action'], 'CONTINUE')
        self.assertTrue(result['evidence_revalidated'])
        self.assertEqual(dict(self.controller.run(self.assignment['run_id'])), before)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM progress').fetchone()[0], 0)

    def test_duplicate_requests_and_unknown_confirmation_do_not_consume_attempts(self):
        self.request()
        self.assertEqual(self.request()['action'], 'IGNORED')
        result = self.request(sequence=2)
        self.assertEqual(result['action'], 'WAIT_FOR_HOST_CONFIRMATION')
        self.assertEqual(result['attempts'], 1)
        with self.assertRaises(SupervisionError):
            self.compactor.confirm('context-1', 'unknown-request', 3, 100000, True)

    def test_poor_recovery_or_unvalidated_sources_require_checkpoint(self):
        for used, revalidated in [(145000, True), (100000, False)]:
            session = 'coordinator-' + str(used)
            payload = dict(self.payload, role='coordinator', run_id=None)
            self.handoff_path.write_text(json.dumps(payload))
            request = self.compactor.request(session, 'coordinator', None, 1, 140000, 200000, True, 'docs/handoff.json')
            result = self.compactor.confirm(session, request['pending']['request_id'], 2, used, revalidated)
            self.assertEqual(result['action'], 'CHECKPOINT')
            self.assertTrue(result['blocked'])
            self.compactor.checkpoints.set_meta('context_observation', dict(session='replacement-' + session,
                epoch=self.controller.scope, received=self.controller.now(), remaining_percent=90))
            self.compactor.retire(session, reconciled=True)

    def test_coordinator_failure_blocks_work_until_a_reconciled_fresh_context(self):
        self.payload.update(role='coordinator', run_id=None)
        self.handoff_path.write_text(json.dumps(self.payload))
        request = self.compactor.request('coordinator-context', 'coordinator', None, 1, 140000, 200000, True, 'docs/handoff.json')
        self.compactor.confirm('coordinator-context', request['pending']['request_id'], 2, 139000, True)
        self.assertFalse(Monitor(self.controller).status()['admission'])
        with self.assertRaises(SupervisionError):
            self.compactor.retire('coordinator-context', reconciled=False)
        self.compactor.checkpoints.set_meta('context_observation', dict(session='replacement', epoch=self.controller.scope,
            received=self.controller.now(), remaining_percent=90))
        receipt = self.compactor.retire('coordinator-context', reconciled=True)
        self.assertEqual(receipt['attempts_preserved'], 1)
        self.assertTrue(Monitor(self.controller).status()['admission'])
        with self.assertRaisesRegex(SupervisionError, 'Retired'):
            self.compactor.request('coordinator-context', 'coordinator', None, 3, 140000, 200000, True, 'docs/handoff.json')

    def test_changed_handoff_or_referenced_evidence_invalidates_confirmation(self):
        reference = self.root / 'contract.txt'
        reference.write_text('Governing contract v1')
        self.payload['evidence_refs'] = self.controller.snapshot_evidence(['contract.txt'])
        self.handoff_path.write_text(json.dumps(self.payload))
        request = self.request()
        reference.write_text('Governing contract v2')
        self.assertEqual(self.confirm(request)['action'], 'CHECKPOINT')

    def test_session_renaming_cannot_reset_assignment_allowance(self):
        self.request()
        with self.assertRaisesRegex(SupervisionError, 'Renaming'):
            self.request(session='renamed-context')

    def test_two_effective_compactions_are_bounded_before_a_third_request(self):
        self.confirm(self.request(), sequence=2)
        self.confirm(self.request(sequence=3), sequence=4)
        self.assertEqual(self.request(sequence=5, used=100000)['action'], 'NOT_DUE')
        result = self.request(sequence=6)
        self.assertEqual(result['action'], 'CHECKPOINT')
        self.assertEqual(result['attempts'], 2)

    def test_checkpoint_threshold_takes_priority_over_pending_compaction(self):
        request = self.request()
        self.assertEqual(self.request(sequence=2, used=160000)['action'], 'CHECKPOINT')
        self.assertEqual(self.confirm(request, sequence=3)['action'], 'CHECKPOINT')
        # Preserve the project before launching another role into the same incident.
        self.assertFalse(Monitor(self.controller).status()['admission'])
        self.assertTrue(Monitor(self.controller).status()['stop_active'])

    def test_changed_policy_preserves_attempts_and_requires_reconciliation(self):
        self.confirm(self.request())
        changed = copy.deepcopy(self.policy)
        changed['occupied_percent']['lld-auditor'] = 72
        self.compactor.configure(changed)
        result = self.request(sequence=3)
        self.assertEqual(result['action'], 'CHECKPOINT')
        self.assertEqual(result['attempts'], 1)

    def test_handoff_cannot_cross_role_or_run_identity(self):
        self.payload['role'] = 'implementer'
        self.handoff_path.write_text(json.dumps(self.payload))
        with self.assertRaisesRegex(SupervisionError, 'role and run'):
            self.request()

    def test_stale_governing_revision_cannot_survive_as_a_valid_handoff(self):
        self.payload['governing_revisions']['target'] = 'stale-target-revision'
        self.handoff_path.write_text(json.dumps(self.payload))
        with self.assertRaisesRegex(SupervisionError, 'target revision'):
            self.request()

    def test_assigned_dependencies_must_survive_in_the_handoff(self):
        assignment = dict(self.assignment, run_id='dependent-run', task_id='dependent-task',
                          dependency_revisions={'HLD': 'approved-hld-v2'})
        self.router.reserve(assignment)
        self.payload['run_id'] = assignment['run_id']
        self.handoff_path.write_text(json.dumps(self.payload))
        with self.assertRaisesRegex(SupervisionError, 'dependency revision'):
            self.compactor.request('dependent-context', 'lld-auditor', assignment['run_id'],
                                   1, 150000, 200000, True, 'docs/handoff.json')
        self.payload['governing_revisions']['dependency:HLD'] = 'approved-hld-v2'
        self.handoff_path.write_text(json.dumps(self.payload))
        result = self.compactor.request('dependent-context', 'lld-auditor', assignment['run_id'],
                                        1, 150000, 200000, True, 'docs/handoff.json')
        self.assertEqual(result['action'], 'COMPACT')
        self.assertEqual(result['attempts'], 1)

    def test_conflicting_claude_environment_is_rejected_before_execution(self):
        routing = json.loads((ROOT / 'examples/guardian/routing.json').read_text())
        routing['profiles']['standard']['provider'] = 'claude'
        self.router.configure(routing)
        assignment = dict(self.assignment, run_id='claude-run')
        self.router.reserve(assignment)
        self.payload['run_id'] = 'claude-run'
        self.handoff_path.write_text(json.dumps(self.payload))
        with patch.dict('os.environ', {'CLAUDE_CODE_AUTO_COMPACT_WINDOW': '200000'}):
            with self.assertRaisesRegex(SupervisionError, 'environment'):
                Launcher(self.controller, ROOT).execute('claude-run', 'Synthetic task', str(self.root / 'never-called'),
                    context_window_tokens=200000, compaction_handoff='docs/handoff.json')
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0)

    @requires_symlinks
    def test_handoff_symlinks_and_duplicate_keys_are_rejected(self):
        self.handoff_path.unlink()
        self.handoff_path.symlink_to(ROOT / 'examples/guardian/compaction-handoff.json')
        with self.assertRaisesRegex(SupervisionError, 'Symlink'):
            self.request()
        self.handoff_path.unlink()
        self.handoff_path.write_text('{"v":1,"v":1}')
        with self.assertRaisesRegex(SupervisionError, 'Duplicate'):
            self.request()

    def test_policy_prevents_compaction_at_or_after_checkpoint(self):
        invalid = copy.deepcopy(self.policy)
        invalid['occupied_percent']['tester'] = 80
        with self.assertRaises(SupervisionError):
            validate_policy(invalid)
        from scripts.initialize_project import validate_answers
        validate_answers({'guardian_compaction': self.policy})

    def test_actual_fake_cli_receives_native_threshold_and_saved_handoff(self):
        for name in ('AGENTS.md', 'PROJECT_CONFIG.md', 'docs/agents/README.md', 'docs/agents/lld-auditor.md', 'docs/agents/runtime-policy.md', 'docs/documentation-rules.md'):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('Synthetic instructions; no model calls.\n')
        executable = fake_executable(self.root / 'fake-codex', 'import sys,json\nassert "model_auto_compact_token_limit=150000" in sys.argv\ndata=json.load(sys.stdin)\nassert data["compaction"]["preserved_handoff"]["handoff_ref"]["path"]=="docs/handoff.json"\nprint(\'{"type":"turn.completed"}\')\n')
        result = Launcher(self.controller, ROOT).execute(self.assignment['run_id'], 'Synthetic role task', executable, context_window_tokens=200000, compaction_handoff='docs/handoff.json')
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertIsNone(result['compaction']['confirmed'])
        self.assertEqual(result['compaction']['mode'], 'NATIVE_REQUESTED')

    def test_missing_handoff_prevents_execution_claim(self):
        # Required instruction files are checked after compaction preflight.
        with self.assertRaisesRegex(SupervisionError, 'handoff'):
            Launcher(self.controller, ROOT).execute(self.assignment['run_id'], 'Synthetic task', context_window_tokens=200000)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0)

    def test_claude_command_preserves_task_scoped_settings(self):
        compaction = self.compactor.native_plan('tester', 'claude', 200000)
        plan = {'requested': {'provider': 'claude', 'model': None, 'effort': None}}
        adapter = {'content': '---\ntools: Read, Bash\n---\nAssigned role'}
        command = command_for(plan, adapter, '/fake/claude', compaction)
        self.assertEqual(command[-2:], ['--autocompact', '150000'])
        self.assertNotIn('--model', command)

    def test_public_cli_exports_coordinator_plan_without_launching(self):
        workspace = self.root / 'cli-project'
        workspace.mkdir()
        command = [sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(workspace)]
        for args in [('init', '--policy', str(ROOT / 'examples/guardian/policy.json')),
                     ('configure-compaction', '--input', str(ROOT / 'examples/guardian/compaction-policy.json')),
                     ('plan-compaction', '--role', 'coordinator', '--provider', 'codex', '--context-window-tokens', '200000')]:
            result = subprocess.run(command + list(args), capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['threshold_tokens'], 140000)
        handoff = workspace / 'handoff.json'
        handoff.write_text(json.dumps(dict(self.payload, role='coordinator', run_id=None)))
        def invoke(*args):
            response = subprocess.run(command + list(args), capture_output=True, text=True, timeout=5)
            self.assertEqual(response.returncode, 0, response.stderr)
            return json.loads(response.stdout)
        requested = invoke('request-compaction', '--context-session', 'cli-context', '--role', 'coordinator',
                           '--sequence', '1', '--used-tokens', '140000', '--context-window-tokens', '200000',
                           '--safe-point', '--handoff', 'handoff.json')
        self.assertEqual(requested['action'], 'COMPACT')
        confirmed = invoke('confirm-compaction', '--context-session', 'cli-context',
                           '--request', requested['pending']['request_id'], '--sequence', '2',
                           '--used-tokens', '100000', '--revalidated')
        self.assertEqual(confirmed['action'], 'CONTINUE')
        saved = invoke('inspect-compaction', '--context-session', 'cli-context')
        self.assertEqual(saved['attempts'], 1)
        self.assertIsNone(saved['pending'])


if __name__ == '__main__':
    unittest.main()
