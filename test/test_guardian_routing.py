# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Verify explicit runtime authorization, atomic reservations, and immutable plans."""

import copy
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib
import unittest

from src.guardian import Controller, Policy, SupervisionError
from src.guardian.routing import ROUTED_ROLES, RuntimeRouter, validate_policy
from scripts.validate_adapters import read_frontmatter
from scripts.initialize_project import configuration_text, validate_answers

ROOT = Path(__file__).resolve().parents[1]


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.database = self.root / 'state.sqlite'
        self.controller = Controller(self.database, self.root, Policy(**json.loads((ROOT / 'examples/guardian/policy.json').read_text())), clock=lambda: 100, scope='boot')
        self.addCleanup(lambda: self.controller.close())
        self.router = RuntimeRouter(self.controller)
        self.policy = json.loads((ROOT / 'examples/guardian/routing.json').read_text())
        self.router.configure(self.policy)
        self.assignment = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())

    def assignment_for(self, run):
        return dict(self.assignment, run_id=run, task_id='task-' + run, agent_id='agent-' + run)

    def terminal(self, run):
        self.controller.ingest(dict(v=1, run_id=run, sequence=1, event_type='state', state='INTERRUPTED'), 'agent')

    def test_role_and_task_class_select_authorized_profile(self):
        plan = self.router.reserve(self.assignment, 'complex')
        self.assertEqual(plan['profile_name'], 'deep-review')
        self.assertEqual(plan['requested']['effort'], 'high')
        self.assertIsNone(plan['confirmed'])
        self.assertEqual(plan['runtime_execution'], 'NOT_RUN')
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)

    def test_inherited_settings_do_not_select_a_model(self):
        plan = self.router.reserve(self.assignment)
        self.assertIsNone(plan['requested']['model'])
        self.assertIsNone(plan['requested']['effort'])
        adapter = self.router.render_adapter(self.assignment['run_id'], ROOT)
        fields = tomllib.loads(adapter['content'])
        self.assertNotIn('model', fields)
        self.assertNotIn('model_reasoning_effort', fields)

    def test_runtime_escalation_is_bounded_and_persistent(self):
        self.router.reserve(self.assignment)
        self.terminal(self.assignment['run_id'])
        strong = self.router.reserve(self.assignment_for('r2'), escalate_from=self.assignment['run_id'], profile='deep-review', reason='Concrete unresolved ordering trace')
        self.assertTrue(strong['escalated'])
        self.controller.close()
        self.controller = Controller(self.database, self.root, clock=lambda: 100, scope='boot')
        self.router = RuntimeRouter(self.controller)
        with self.assertRaisesRegex(SupervisionError, 'escalation allowance'):
            self.router.reserve(self.assignment_for('r3'), escalate_from=self.assignment['run_id'], profile='deep-review', reason='Another attempt at the same trace')
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 2)

    def test_running_agent_cannot_be_silently_escalated(self):
        self.router.reserve(self.assignment)
        with self.assertRaisesRegex(SupervisionError, 'Finish or interrupt'):
            self.router.reserve(self.assignment_for('r2'), escalate_from=self.assignment['run_id'], profile='deep-review', reason='Need more reasoning')

    def test_renaming_task_class_cannot_bypass_escalation(self):
        self.router.reserve(self.assignment)
        with self.assertRaisesRegex(SupervisionError, 'explicit escalation'):
            self.router.reserve(self.assignment_for('renamed'), 'complex')
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)

    def test_arbitrary_profile_override_and_cross_work_escalation_fail(self):
        with self.assertRaises(SupervisionError):
            self.router.reserve(self.assignment, profile='deep-review')
        self.router.reserve(self.assignment)
        self.terminal(self.assignment['run_id'])
        assignment = dict(self.assignment_for('other'), work_item_id='other-work', scope_key='other-scope')
        with self.assertRaises(SupervisionError):
            self.router.reserve(assignment, escalate_from=self.assignment['run_id'], profile='deep-review', reason='Different work')
        self.assertEqual(len(self.controller.inspect()['work_items']), 1)

    def test_fallback_requires_observed_failure_and_explicit_permission(self):
        plan = self.router.reserve(self.assignment, unavailable={'standard': 'Host reports requested runtime unavailable'})
        self.assertEqual(plan['profile_name'], 'alternate')
        self.assertEqual(plan['requested']['provider'], 'claude')
        self.assertEqual(len(plan['fallback_chain']), 1)
        self.assertIsNone(plan['confirmed'])
        adapter = self.router.render_adapter(self.assignment['run_id'], ROOT)
        self.assertIn('model: inherit', adapter['content'])

    def test_fallback_cannot_weaken_required_audit_eligibility(self):
        policy = copy.deepcopy(self.policy)
        policy['profiles']['alternate']['audit_eligible'] = False
        self.router.configure(policy)
        with self.assertRaisesRegex(SupervisionError, 'No authorized suitable fallback'):
            self.router.reserve(self.assignment, unavailable={'standard': 'Unavailable'})
        self.assertEqual(self.controller.inspect()['work_items'], [])

    def test_cyclic_unavailable_fallbacks_are_bounded(self):
        policy = copy.deepcopy(self.policy)
        policy['fallbacks']['alternate'] = ['standard']
        self.router.configure(policy)
        with self.assertRaises(SupervisionError):
            self.router.reserve(self.assignment, unavailable={'standard': 'Unavailable', 'alternate': 'Unavailable'})
        self.assertEqual(self.controller.inspect()['work_items'], [])

    def test_policy_update_keeps_plan_history_and_blocks_stale_adapter(self):
        plan = self.router.reserve(self.assignment)
        policy = copy.deepcopy(self.policy)
        policy['profiles']['standard']['effort'] = 'high'
        policy['profiles']['standard']['model'] = 'new-explicit-example-model'
        self.router.configure(policy)
        self.assertEqual(self.router.get_plan(self.assignment['run_id']), plan)
        with self.assertRaisesRegex(SupervisionError, 'stale runtime plan'):
            self.router.render_adapter(self.assignment['run_id'], ROOT)

    def test_explicit_settings_render_without_modifying_shared_templates(self):
        original = (ROOT / 'templates/.codex/agents/lld-auditor.toml').read_bytes()
        plan = self.router.reserve(self.assignment, 'complex')
        rendered = self.router.render_adapter(plan['run_id'], ROOT)
        native = tomllib.loads(rendered['content'])
        self.assertEqual(native['model'], 'example-review-model')
        self.assertEqual(native['model_reasoning_effort'], 'high')
        self.assertEqual((ROOT / 'templates/.codex/agents/lld-auditor.toml').read_bytes(), original)

    def test_guardian_uses_recovery_and_guardian_allowance(self):
        assignment = dict(self.assignment, role='guardian', category='guardian')
        self.router.reserve(assignment)
        packet = self.router.incident_packet(assignment['work_item_id'])
        self.assertEqual(packet['work_item']['guardian_calls'], 1)
        self.assertEqual(packet['model_calls'], 0)
        rendered = self.router.render_adapter(assignment['run_id'], ROOT)
        self.assertEqual(tomllib.loads(rendered['content'])['name'], 'guardian')
        with self.assertRaisesRegex(SupervisionError, 'Guardian-call allowance'):
            self.router.reserve(dict(assignment, run_id='another-guardian'))

    def test_policy_rejects_unknown_routes_and_incomplete_settings(self):
        for mutate in (lambda p: p['routes'].pop('guardian'),
                       lambda p: p['profiles']['standard'].update(model='missing-effort'),
                       lambda p: p['profiles']['standard'].update(audit_eligible=False),
                       lambda p: p['escalations'].update({'deep-review': ['standard']})):
            bad = copy.deepcopy(self.policy); mutate(bad)
            with self.assertRaises(SupervisionError):
                validate_policy(bad)

    def test_atomic_registration_failure_does_not_store_plan(self):
        self.router.reserve(self.assignment)
        with self.assertRaises(SupervisionError):
            self.router.reserve(self.assignment)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM runtime_plans').fetchone()[0], 1)
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)

    def test_concurrent_plans_cannot_overspend_guardian_calls(self):
        def attempt(index):
            controller = Controller(self.database, self.root, clock=lambda: 100, scope='boot')
            try:
                router = RuntimeRouter(controller)
                assignment = dict(self.assignment_for('g' + str(index)), role='guardian', category='guardian')
                router.reserve(assignment)
                return True
            except SupervisionError:
                return False
            finally:
                controller.close()
        with ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(attempt, range(6)))
        self.assertEqual(sum(results), 1)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM runtime_plans').fetchone()[0], 1)

    def test_optional_guardian_wrappers_share_instructions_and_bounded_tools(self):
        base = ROOT / 'templates/guardian'
        codex = tomllib.loads((base / '.codex/agents/guardian.toml').read_text())
        claude, body = read_frontmatter(base / '.claude/agents/guardian.md')
        self.assertEqual(codex['developer_instructions'].strip(), body)
        self.assertEqual(claude['name'], 'guardian')
        self.assertNotIn('Agent', claude['tools'])
        self.assertNotIn('Edit', claude['tools'])

    def test_explicit_claude_settings_use_valid_frontmatter_and_escaping(self):
        policy = copy.deepcopy(self.policy)
        policy['profiles']['deep-review'].update(provider='claude', model='example-"quoted"-model')
        self.router.configure(policy)
        self.router.reserve(self.assignment, 'complex')
        adapter = self.router.render_adapter(self.assignment['run_id'], ROOT)
        path = self.root / 'adapter.md'; path.write_text(adapter['content'])
        fields, body = read_frontmatter(path)
        self.assertEqual(fields['model'], 'example-"quoted"-model')
        self.assertEqual(fields['effort'], 'high')
        self.assertIn('lld-auditor', body)

    def test_invalid_assignment_does_not_create_work_or_a_plan(self):
        with self.assertRaises(SupervisionError):
            self.router.reserve({'role': 'implementer'})
        self.assertEqual(self.controller.inspect()['work_items'], [])

    def test_cli_routing_plan_and_adapter_survive_process_boundaries(self):
        workspace = self.root / 'cli'; workspace.mkdir()
        def command(*args):
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(workspace), *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        command('init', '--policy', str(ROOT / 'examples/guardian/policy.json'))
        command('configure-routing', '--input', str(ROOT / 'examples/guardian/routing.json'))
        plan = command('plan-runtime', '--assignment', str(ROOT / 'examples/guardian/assignment.json'))
        self.assertEqual(command('show-runtime', '--run', plan['run_id']), plan)
        adapter = command('render-adapter', '--run', plan['run_id'])
        self.assertEqual(adapter['runtime_execution'], 'NOT_RUN')
        packet = command('incident-packet', '--work', plan['work_item_id'])
        self.assertEqual(packet['model_calls'], 0)

    def test_authoritative_project_policy_can_be_saved_and_detects_later_drift(self):
        validate_answers({'guardian_routing': self.policy})
        workspace = self.root / 'project'; workspace.mkdir()
        answers = {'native_tools': ['codex', 'claude'], 'guardian_routing': self.policy}
        config = workspace / 'PROJECT_CONFIG.md'
        config.write_text(configuration_text(answers, ''))
        def command(*args, expected=0):
            result = subprocess.run([sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(workspace), *args], capture_output=True, text=True)
            self.assertEqual(result.returncode, expected, result.stderr)
            return json.loads(result.stdout or result.stderr)
        command('init', '--policy', str(ROOT / 'examples/guardian/policy.json'))
        command('configure-routing', '--from-project')
        answers['guardian_routing'] = copy.deepcopy(self.policy)
        answers['guardian_routing']['max_escalations_per_work_item'] = 0
        config.write_text(configuration_text(answers, ''))
        failure = command('plan-runtime', '--assignment', str(ROOT / 'examples/guardian/assignment.json'), expected=1)
        self.assertIn('preferences changed', failure['message'])
        command('configure-routing', '--from-project')
        command('plan-runtime', '--assignment', str(ROOT / 'examples/guardian/assignment.json'))

    def test_project_route_cannot_enable_an_unselected_provider(self):
        workspace = self.root / 'restricted'; workspace.mkdir()
        (workspace / 'PROJECT_CONFIG.md').write_text(configuration_text({'native_tools': ['codex'], 'guardian_routing': self.policy}, ''))
        prefix = [sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(workspace)]
        first = subprocess.run(prefix + ['init', '--policy', str(ROOT / 'examples/guardian/policy.json')], capture_output=True)
        self.assertEqual(first.returncode, 0)
        result = subprocess.run(prefix + ['configure-routing', '--from-project'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn('outside the selected native tools', result.stderr)


if __name__ == '__main__':
    unittest.main()
