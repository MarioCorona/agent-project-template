# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Mutation-role integration, legacy policy preservation and isolated fake launches."""

import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import unittest

from fakes import fake_executable
from scripts.initialize_project import missing_answers, render_files
from scripts.validate_adapters import ROLES as ADAPTER_ROLES, read_frontmatter, validate
from src.guardian import Controller, Policy, SupervisionError
from src.guardian.compaction import Compaction, validate_policy as validate_compaction
from src.guardian.launcher import Launcher
from src.guardian.routing import RuntimeRouter, validate_policy as validate_routing


ROOT = Path(__file__).resolve().parents[1]
ROLE = 'mutation-tester'


class MutationTesterTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.policy = Policy(**json.loads((ROOT / 'examples/guardian/policy.json').read_text()))
        self.controller = Controller(self.root / 'state.sqlite', self.root, self.policy)
        self.addCleanup(self.controller.close)
        self.router = RuntimeRouter(self.controller)
        self.routing = json.loads((ROOT / 'examples/guardian/routing.json').read_text())
        self.assignment = dict(
            json.loads((ROOT / 'examples/guardian/assignment.json').read_text()),
            role=ROLE, category='review', agent_id='mutation-reviewer',
            acceptance_criteria=['Report independently reviewed; no required gap remains.'],
        )

    def generated_project(self):
        answers = json.loads((ROOT / 'examples/bootstrap-answers.json').read_text())
        files = render_files(answers)
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8')
        (self.root / 'PROJECT_CONFIG.md').write_text('Synthetic fixture; no model calls.\n')
        return files

    def test_initializer_installs_diagnostic_role_with_inherited_bounded_adapters(self):
        files = self.generated_project()
        self.assertIn('docs/agents/mutation-tester.md', files)
        native = tomllib.loads(files['.codex/agents/mutation-tester.toml'])
        self.assertNotIn('model', native)
        self.assertNotIn('model_reasoning_effort', native)
        claude, body = read_frontmatter(self.root / '.claude/agents/mutation-tester.md')
        self.assertEqual(claude['model'], 'inherit')
        self.assertNotIn('effort', claude)
        self.assertNotIn('Edit', claude['tools'].split(', '))
        self.assertNotIn('Agent', claude['tools'].split(', '))
        self.assertEqual(native['developer_instructions'].strip(), body)
        self.assertEqual(validate(self.root, self.root / 'docs/agents', project=True), len(ADAPTER_ROLES) * 2)

    def test_missing_mutation_wrapper_is_rejected(self):
        self.generated_project()
        (self.root / '.codex/agents/mutation-tester.toml').unlink()
        with self.assertRaisesRegex(ValueError, 'expected every required role'):
            validate(self.root, self.root / 'docs/agents', project=True)

    def test_claude_diagnostic_role_cannot_acquire_edit_by_template_drift(self):
        self.generated_project()
        path = self.root / '.claude/agents/mutation-tester.md'
        path.write_text(path.read_text().replace('tools: Read,', 'tools: Edit, Read,'))
        with self.assertRaisesRegex(ValueError, 'unexpected Claude tool surface'):
            validate(self.root, self.root / 'docs/agents', project=True)

    def test_old_explicit_settings_need_new_pair_without_losing_old_choices(self):
        answers = json.loads((ROOT / 'examples/bootstrap-answers.json').read_text())
        answers['runtime_profile'] = 'explicit'
        answers['runtime_settings'] = {
            provider: {role: {'model': provider + '-existing-model', 'effort': 'medium'}
                       for role in ADAPTER_ROLES - {ROLE}}
            for provider in answers['native_tools']
        }
        original = copy.deepcopy(answers['runtime_settings'])
        self.assertIn('runtime_settings', missing_answers(answers))
        for provider in answers['native_tools']:
            answers['runtime_settings'][provider][ROLE] = {'model': provider + '-review-model', 'effort': 'high'}
        self.assertEqual(missing_answers(answers), [])
        for provider, roles in original.items():
            for role, value in roles.items():
                self.assertEqual(answers['runtime_settings'][provider][role], value)
        rendered = render_files(answers)
        self.assertIn('model = "codex-review-model"', rendered['.codex/agents/mutation-tester.toml'])

    def test_legacy_routing_still_plans_existing_roles(self):
        del self.routing['routes'][ROLE]
        before = copy.deepcopy(self.routing)
        self.router.configure(self.routing)
        existing = dict(self.assignment, role='tester', category='work')
        plan = self.router.reserve(existing)
        self.assertEqual(plan['requested']['model'], None)
        self.assertEqual(self.routing, before)

    def test_missing_optional_route_refuses_before_any_reservation(self):
        del self.routing['routes'][ROLE]
        self.router.configure(self.routing)
        with self.assertRaisesRegex(SupervisionError, 'explicit route'):
            self.router.reserve(self.assignment)
        self.assertEqual(self.controller.inspect()['work_items'], [])
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM runtime_plans').fetchone()[0], 0)

    def test_mutation_route_requires_review_eligible_profile_even_in_work_category(self):
        policy = copy.deepcopy(self.routing)
        policy['profiles']['not-review'] = dict(policy['profiles']['standard'], audit_eligible=False)
        policy['routes'][ROLE]['default'] = 'not-review'
        with self.assertRaisesRegex(SupervisionError, 'eligible profile'):
            validate_routing(policy)
        self.router.configure(self.routing)
        self.routing['profiles']['alternate']['audit_eligible'] = False
        self.router.configure(self.routing)
        with self.assertRaisesRegex(SupervisionError, 'No authorized suitable fallback'):
            self.router.reserve(dict(self.assignment, category='work'), unavailable={'standard': 'Observed unavailability'})
        self.assertEqual(self.controller.inspect()['work_items'], [])

    def test_review_reservation_and_both_explicit_adapters_preserve_templates(self):
        originals = {
            provider: (ROOT / 'templates' / directory / 'agents' / filename).read_bytes()
            for provider, directory, filename in (
                ('codex', '.codex', 'mutation-tester.toml'), ('claude', '.claude', 'mutation-tester.md'))
        }
        for provider in ('codex', 'claude'):
            self.routing['profiles']['standard'].update(provider=provider, model='verified-example-' + provider, effort='high')
            self.router.configure(self.routing)
            assignment = dict(self.assignment, run_id='mutation-' + provider, work_item_id='work-' + provider, scope_key='scope-' + provider)
            plan = self.router.reserve(assignment)
            self.assertEqual(self.controller.run(assignment['run_id'])['category'], 'review')
            self.assertIsNone(plan['confirmed'])
            adapter = self.router.render_adapter(assignment['run_id'], ROOT)
            if provider == 'codex':
                self.assertEqual(tomllib.loads(adapter['content'])['model_reasoning_effort'], 'high')
            else:
                output = self.root / 'rendered.md'; output.write_text(adapter['content'])
                fields, _ = read_frontmatter(output)
                self.assertEqual(fields['effort'], 'high')
                self.assertNotIn('Edit', fields['tools'].split(', '))
            self.controller.ingest(dict(v=1, run_id=assignment['run_id'], sequence=1, event_type='state', state='INTERRUPTED'), 'agent')
        self.assertEqual((ROOT / 'templates/.codex/agents/mutation-tester.toml').read_bytes(), originals['codex'])
        self.assertEqual((ROOT / 'templates/.claude/agents/mutation-tester.md').read_bytes(), originals['claude'])

    def test_legacy_compaction_keeps_existing_roles_and_requires_optional_threshold(self):
        policy = json.loads((ROOT / 'examples/guardian/compaction-policy.json').read_text())
        del policy['occupied_percent'][ROLE]
        original = copy.deepcopy(policy)
        compactor = Compaction(self.controller)
        compactor.configure(policy)
        self.assertEqual(compactor.native_plan('tester', 'codex', 200000)['threshold_tokens'], 150000)
        with self.assertRaisesRegex(SupervisionError, 'explicit compaction threshold'):
            compactor.native_plan(ROLE, 'codex', 200000)
        with self.assertRaisesRegex(SupervisionError, 'explicit compaction threshold'):
            compactor.request('mutation-context', ROLE, 'not-started', 1, 150000, 200000, True)
        self.assertEqual(policy, original)
        policy['occupied_percent'][ROLE] = 75
        compactor.configure(policy)
        self.assertEqual(compactor.native_plan(ROLE, 'codex', 200000)['threshold_tokens'], 150000)

    def test_optional_policy_compatibility_does_not_accept_unknown_roles(self):
        self.routing['routes']['invented-role'] = {'default': 'standard'}
        with self.assertRaises(SupervisionError):
            validate_routing(self.routing)
        policy = json.loads((ROOT / 'examples/guardian/compaction-policy.json').read_text())
        policy['occupied_percent']['invented-role'] = 75
        with self.assertRaises(SupervisionError):
            validate_compaction(policy)

    def test_fake_report_launch_keeps_source_untouched_and_requires_verified_acceptance(self):
        self.generated_project()
        source = self.root / 'source.py'; source.write_bytes(b'original source\n')
        tests = self.root / 'tests.py'; tests.write_bytes(b'original tests\n')
        self.router.configure(self.routing)
        self.router.reserve(self.assignment)
        executable = fake_executable(self.root / 'fake-mutation-cli',
            'import json,sys\n'
            'packet=json.load(sys.stdin)\n'
            'assert packet["final_evidence_paths"]==["docs/mutation-report.md"]\n'
            'open("docs/mutation-report.md","w").write("Synthetic report; no actual mutation campaign.")\n'
            'print(json.dumps({"type":"turn.completed"}))\n')
        result = Launcher(self.controller, ROOT).execute(
            self.assignment['run_id'], 'Produce only the synthetic diagnostic report.',
            executable, evidence_paths=['docs/mutation-report.md'])
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertEqual(source.read_bytes(), b'original source\n')
        self.assertEqual(tests.read_bytes(), b'original tests\n')
        self.assertEqual(self.controller.run(self.assignment['run_id'])['accepted'], 0)
        with self.assertRaises(SupervisionError):
            self.controller.accept_completion(self.assignment['run_id'], 'coordinator', self.assignment['acceptance_criteria'])
        self.controller.confirm_progress(self.assignment['run_id'], result['final_evidence_sequence'], 'synthetic-report-inspected', 'coordinator')
        accepted = self.controller.accept_completion(self.assignment['run_id'], 'coordinator', self.assignment['acceptance_criteria'])
        self.assertTrue(accepted['handoff_accepted'])
        self.assertFalse(accepted['design_approved'])


if __name__ == '__main__':
    unittest.main()
