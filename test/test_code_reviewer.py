# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Independent reviewer discovery, policy compatibility and bounded launches."""

import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fakes import fake_executable
from scripts.initialize_project import missing_answers, render_files
from scripts.validate_adapters import ROLES, validate
from src.guardian import Controller, Policy, SupervisionError
from src.guardian.compaction import Compaction
from src.guardian.launcher import Launcher
from src.guardian.routing import RuntimeRouter, validate_policy

ROOT = Path(__file__).resolve().parents[1]
ROLE = 'code-reviewer'


class CodeReviewerTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        policy = Policy(**json.loads((ROOT / 'examples/guardian/policy.json').read_text()))
        self.controller = Controller(self.root / 'state.sqlite', self.root, policy)
        self.addCleanup(self.controller.close)
        self.router = RuntimeRouter(self.controller)
        self.routing = json.loads((ROOT / 'examples/guardian/routing.json').read_text())
        self.assignment = dict(json.loads((ROOT / 'examples/guardian/assignment.json').read_text()),
                               role=ROLE, category='review', agent_id='independent-reviewer')

    def generate(self):
        answers = json.loads((ROOT / 'examples/bootstrap-answers.json').read_text())
        for name, content in render_files(answers).items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8')
        (self.root / 'PROJECT_CONFIG.md').write_text('Synthetic fixture.\n', encoding='utf-8')

    def test_generated_projects_resolve_reviewer_and_workflow_for_both_providers(self):
        self.generate()
        self.assertTrue((self.root / 'docs/git-workflow.md').is_file())
        self.assertTrue((self.root / 'docs/agents/code-reviewer.md').is_file())
        self.assertEqual(validate(self.root, self.root / 'docs/agents', project=True), len(ROLES) * 2)
        (self.root / '.codex/agents/code-reviewer.toml').unlink()
        with self.assertRaisesRegex(ValueError, 'expected every required role'):
            validate(self.root, self.root / 'docs/agents', project=True)

    def test_reviewer_adapter_cannot_silently_gain_edit_tool(self):
        self.generate()
        path = self.root / '.claude/agents/code-reviewer.md'
        path.write_text(path.read_text().replace('tools: Read,', 'tools: Edit, Read,'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'unexpected Claude tool surface'):
            validate(self.root, self.root / 'docs/agents', project=True)

    def test_legacy_runtime_choices_require_explicit_new_role_without_mutation(self):
        answers = json.loads((ROOT / 'examples/bootstrap-answers.json').read_text())
        answers['runtime_profile'] = 'explicit'
        answers['runtime_settings'] = {
            provider: {role: {'model': 'saved-model', 'effort': 'high'} for role in ROLES - {ROLE}}
            for provider in answers['native_tools']}
        before = copy.deepcopy(answers)
        self.assertIn('runtime_settings', missing_answers(answers))
        self.assertEqual(answers, before)

    def test_legacy_routes_preserved_and_missing_reviewer_route_reserves_nothing(self):
        del self.routing['routes'][ROLE]
        del self.routing['routes']['mutation-tester']
        before = copy.deepcopy(self.routing)
        self.router.configure(self.routing)
        self.assertEqual(self.routing, before)
        with self.assertRaisesRegex(SupervisionError, 'explicit route'):
            self.router.reserve(self.assignment)
        self.assertEqual(self.controller.inspect()['work_items'], [])
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM runtime_plans').fetchone()[0], 0)

    def test_non_review_profile_cannot_route_reviewer(self):
        self.routing['profiles']['standard']['audit_eligible'] = False
        with self.assertRaisesRegex(SupervisionError, 'eligible profile'):
            validate_policy(self.routing)

    def test_legacy_compaction_does_not_invent_reviewer_threshold(self):
        policy = json.loads((ROOT / 'examples/guardian/compaction-policy.json').read_text())
        del policy['occupied_percent'][ROLE]
        del policy['occupied_percent']['mutation-tester']
        before = copy.deepcopy(policy)
        compactor = Compaction(self.controller)
        compactor.configure(policy)
        self.assertEqual(compactor.native_plan('tester', 'codex', 200000)['threshold_tokens'], 150000)
        with self.assertRaisesRegex(SupervisionError, 'explicit compaction threshold'):
            compactor.native_plan(ROLE, 'codex', 200000)
        self.assertEqual(policy, before)

    def test_simulated_reviewer_runs_in_review_category_without_approval_or_repairs(self):
        self.generate()
        source = self.root / 'source.py'
        source.write_bytes(b'original source\n')
        self.router.configure(self.routing)
        self.router.reserve(self.assignment)
        self.assertEqual(self.controller.run(self.assignment['run_id'])['category'], 'review')
        executable = fake_executable(self.root / 'fake-review-cli',
            'import json,sys\n'
            'packet=json.load(sys.stdin)\n'
            'assert packet["final_evidence_paths"]==["docs/review.md"]\n'
            'open("docs/review.md","w").write("Synthetic review; not a real PASS.")\n'
            'print(json.dumps({"type":"turn.completed"}))\n')
        result = Launcher(self.controller, ROOT).execute(
            self.assignment['run_id'], 'Write the assigned synthetic review only.',
            executable, evidence_paths=['docs/review.md'])
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertEqual(source.read_bytes(), b'original source\n')
        self.assertEqual(self.controller.run(self.assignment['run_id'])['accepted'], 0)
        with self.assertRaises(SupervisionError):
            self.controller.accept_completion(self.assignment['run_id'], 'coordinator', self.assignment['acceptance_criteria'])
