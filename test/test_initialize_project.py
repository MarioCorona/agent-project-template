# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Exercise bootstrap persistence, preservation, and actual generated projects."""

import copy
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts.initialize_project import configuration_text, missing_answers, read_configuration
from scripts.validate_adapters import ROLES
from fakes import requires_symlinks


REPOSITORY = Path(__file__).resolve().parents[1]


class InitializationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.target = self.base / 'project'
        self.answers = json.loads((REPOSITORY / 'examples/bootstrap-answers.json').read_text())

    def cli(self, command, patch=None, expected=0, extra=()):
        args = [sys.executable, str(REPOSITORY / 'scripts/initialize_project.py'), command, '--target', str(self.target)]
        if patch is not None:
            source = self.base / 'answers.json'
            source.write_text(json.dumps(patch))
            args += ['--answers', str(source)]
        result = subprocess.run(args + list(extra), capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return json.loads(result.stdout or result.stderr)

    def configure(self, answers=None):
        return self.cli('configure', self.answers if answers is None else answers)

    def snapshot(self):
        return {str(p.relative_to(self.target)): p.read_bytes() for p in self.target.rglob('*') if p.is_file()}

    def test_inspect_does_not_create_target(self):
        result = self.cli('inspect')
        self.assertIn('name', [q['key'] for q in result['questions']])
        self.assertFalse(self.target.exists())

    def test_partial_answers_survive_restart_without_reasking(self):
        self.assertEqual(self.configure({'name': 'Saved Name'})['status'], 'partial')
        result = self.cli('inspect')
        self.assertEqual(result['answers']['name'], 'Saved Name')
        self.assertNotIn('name', [q['key'] for q in result['questions']])
        self.assertEqual({p.name for p in self.target.iterdir()}, {'PROJECT_CONFIG.md', '.gitignore', '.agents-monitor-recovery'})
        config = (self.target / 'PROJECT_CONFIG.md').read_text()
        self.assertIn('SPDX-License-Identifier: MIT', config)
        self.assertIn('Permission is hereby granted, free of charge', config)
        self.cli('apply', expected=1)
        self.assertFalse((self.target / 'src').exists())

    def test_full_generation_and_byte_identical_second_run(self):
        self.configure()
        self.assertEqual(self.cli('apply')['status'], 'initialized')
        before = self.snapshot()
        self.assertEqual(self.cli('inspect')['questions'], [])
        second = self.cli('apply')
        self.assertEqual(second['status'], 'initialized')
        self.assertTrue(all(item['action'] == 'unchanged' for item in second['files']))
        self.assertEqual(self.snapshot(), before)
        for directory in ('src', 'test', 'docs/design/adr', 'docs/design/lld', 'docs/audits'):
            self.assertTrue((self.target / directory).is_dir())
        self.assertEqual(len(list((self.target / '.codex/agents').glob('*.toml'))), len(ROLES))
        self.assertEqual(len(list((self.target / '.claude/agents').glob('*.md'))), len(ROLES))
        self.assertIn('Example Task Tracker', (self.target / 'README.md').read_text())
        self.assertIn('- Status: Draft', (self.target / 'docs/design/HLD.md').read_text())
        self.assertFalse((self.target / 'docs/design/lld/LLD-01-example.md').exists())
        for path in self.target.rglob('*.md'):
            for reference in re.findall(r'\]\(([^)]+)\)', path.read_text()):
                if not reference.startswith(('https://', 'http://')):
                    self.assertTrue((path.parent / reference.split('#')[0]).exists(), (path, reference))

    def test_dry_run_does_not_write(self):
        self.configure()
        before = self.snapshot()
        self.assertEqual(self.cli('apply', extra=('--dry-run',))['status'], 'planned')
        self.assertEqual(self.snapshot(), before)

    def test_generated_files_are_ignored_but_application_files_remain_visible(self):
        self.configure()
        self.cli('apply')
        subprocess.run(['git', 'init', str(self.target)], check=True, capture_output=True)
        generated = [p.relative_to(self.target).as_posix() for p in self.target.rglob('*')
                     if p.is_file() and '.git' not in p.relative_to(self.target).parts and p.name != '.gitignore']
        result = subprocess.run(['git', 'check-ignore', '-z', '--stdin'], cwd=self.target,
                                input='\0'.join(generated) + '\0', capture_output=True, text=True, check=True)
        self.assertEqual(set(result.stdout.rstrip('\0').split('\0')), set(generated))
        for name in ('src/app.py', 'test/test_app.py', 'docs/design/lld/LLD-01-app.md',
                     'docs/agents/custom.md', '.codex/agents/custom.toml', 'LICENSE', '.gitignore'):
            result = subprocess.run(['git', 'check-ignore', '--', name], cwd=self.target, capture_output=True)
            self.assertEqual(result.returncode, 1, name)

    def test_existing_gitignore_bytes_and_rules_are_preserved_without_duplicates(self):
        self.target.mkdir()
        original = b'# Custom rules\r\nbuild/\r\n!/AGENTS.md\r\n/PROJECT_CONFIG.md'
        path = self.target / '.gitignore'
        path.write_bytes(original)
        self.configure()
        self.cli('apply')
        content = path.read_bytes()
        self.assertTrue(content.startswith(original + b'\r\n'))
        self.assertNotIn(b'\n', content.replace(b'\r\n', b''))
        self.assertEqual(content.splitlines().count(b'/PROJECT_CONFIG.md'), 1)
        self.assertEqual(content.splitlines().count(b'/AGENTS.md'), 1)
        self.cli('apply')
        self.assertEqual(path.read_bytes(), content)

    @requires_symlinks
    def test_gitignore_symlink_is_rejected_before_configuration(self):
        self.target.mkdir()
        outside = self.base / 'outside-ignore'
        outside.write_text('Original\n')
        (self.target / '.gitignore').symlink_to(outside)
        self.cli('configure', self.answers, expected=1)
        self.assertFalse((self.target / 'PROJECT_CONFIG.md').exists())
        self.assertEqual(outside.read_text(), 'Original\n')

    def test_gitignore_directory_blocks_generation_before_any_file_is_created(self):
        self.configure()
        (self.target / '.gitignore').unlink()
        (self.target / '.gitignore').mkdir()
        self.cli('apply', expected=1)
        self.assertFalse((self.target / 'AGENTS.md').exists())
        self.assertFalse((self.target / 'src').exists())

    def test_existing_tracked_generated_files_stay_in_the_index(self):
        self.target.mkdir()
        subprocess.run(['git', 'init', str(self.target)], check=True, capture_output=True)
        (self.target / 'README.md').write_text('Existing README\n')
        subprocess.run(['git', 'add', 'README.md'], cwd=self.target, check=True, capture_output=True)
        index = (self.target / '.git/index').read_bytes()
        self.configure()
        self.cli('apply', expected=2)
        self.assertEqual((self.target / '.git/index').read_bytes(), index)

    def test_existing_documents_and_untracked_source_are_preserved(self):
        self.configure()
        (self.target / 'README.md').write_text('Existing project notes\n')
        (self.target / 'src').mkdir()
        (self.target / 'src/custom.txt').write_text('Keep me\n')
        result = self.cli('apply', expected=2)
        self.assertIn('README.md', result['preserved'])
        self.assertEqual((self.target / 'README.md').read_text(), 'Existing project notes\n')
        self.assertEqual((self.target / 'src/custom.txt').read_text(), 'Keep me\n')

    def test_toolkit_license_is_copied_without_changing_application_license(self):
        self.target.mkdir()
        (self.target / 'LICENSE').write_text('Application license selected by its owner.\n')
        self.configure()
        self.cli('apply')
        self.assertEqual((self.target / 'LICENSE').read_text(), 'Application license selected by its owner.\n')
        self.assertEqual((self.target / 'docs/licenses/agents-monitor/LICENSE').read_bytes(),
                         (REPOSITORY / 'LICENSE').read_bytes())
        for name in ('AGENTS.md', 'README.md', 'docs/agents/tester.md', 'scripts/validate_adapters.py',
                     '.claude/agents/tester.md', '.codex/agents/tester.toml'):
            self.assertIn('SPDX-License-Identifier: MIT', (self.target / name).read_text())

    def test_existing_namespaced_license_is_preserved_for_reconciliation(self):
        self.configure()
        path = self.target / 'docs/licenses/agents-monitor/LICENSE'
        path.parent.mkdir(parents=True)
        path.write_text('Existing notice requiring reconciliation.\n')
        result = self.cli('apply', expected=2)
        self.assertIn('docs/licenses/agents-monitor/LICENSE', result['preserved'])
        self.assertEqual(path.read_text(), 'Existing notice requiring reconciliation.\n')

    @requires_symlinks
    def test_symlink_preflight_prevents_all_generation(self):
        self.configure()
        outside = self.base / 'outside'
        outside.mkdir()
        (self.target / 'docs').symlink_to(outside, target_is_directory=True)
        self.cli('apply', expected=1)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((self.target / 'README.md').exists())

    def test_file_directory_collision_prevents_generation(self):
        self.configure()
        (self.target / 'src').write_text('Not a directory')
        self.cli('apply', expected=1)
        self.assertFalse((self.target / 'README.md').exists())

    def test_conditional_approval_questions(self):
        self.assertEqual(missing_answers(self.answers), [])
        changed = dict(self.answers, hld_approval='agents')
        self.assertIn('hld_criteria', missing_answers(changed))

    def test_manual_and_single_provider_projects(self):
        for tools in ([], ['codex'], ['claude']):
            with self.subTest(tools=tools):
                self.target = self.base / ('project-' + '-'.join(tools))
                answers = dict(self.answers, native_tools=tools)
                if not tools:
                    for key in ('runtime_profile', 'delegation_scope', 'cost_policy'):
                        answers.pop(key)
                self.configure(answers)
                self.cli('apply')
                self.assertEqual((self.target / '.codex').exists(), 'codex' in tools)
                self.assertEqual((self.target / '.claude').exists(), 'claude' in tools)
                self.assertEqual((self.target / 'CLAUDE.md').exists(), 'claude' in tools)

    def test_explicit_models_render_and_partial_updates_preserve_other_settings(self):
        answers = copy.deepcopy(self.answers)
        answers['runtime_profile'] = 'explicit'
        answers['runtime_settings'] = {provider: {role: {'model': provider + '-example-model', 'effort': 'high'} for role in ROLES} for provider in answers['native_tools']}
        self.configure(answers)
        self.configure({'runtime_settings': {'codex': {'tester': {'effort': 'medium'}}}})
        saved, _ = read_configuration(self.target)
        self.assertEqual(saved['runtime_settings']['codex']['tester']['model'], 'codex-example-model')
        self.assertEqual(len(saved['runtime_settings']['claude']), len(ROLES))
        self.cli('apply')
        self.assertIn('model_reasoning_effort = "medium"', (self.target / '.codex/agents/tester.toml').read_text())
        self.assertIn('model: "claude-example-model"', (self.target / '.claude/agents/tester.md').read_text())

    def test_incomplete_explicit_settings_do_not_generate(self):
        answers = dict(self.answers, runtime_profile='explicit')
        self.assertIn('runtime_settings', self.configure(answers)['missing'])
        self.cli('apply', expected=1)
        self.assertFalse((self.target / 'README.md').exists())

    def test_changed_preferences_preserve_generated_files_for_reconciliation(self):
        self.configure()
        self.cli('apply')
        before = (self.target / 'README.md').read_bytes()
        self.configure({'purpose': 'A changed purpose.'})
        result = self.cli('apply', expected=2)
        self.assertIn('README.md', result['preserved'])
        self.assertEqual((self.target / 'README.md').read_bytes(), before)
        self.assertEqual(self.cli('inspect')['answers']['purpose'], 'A changed purpose.')

    def test_legacy_notes_survive_configuration_updates(self):
        self.target.mkdir()
        (self.target / 'PROJECT_CONFIG.md').write_text('# Existing notes\n\n- Name: Existing Name\n\nKeep this decision.\n')
        self.assertNotIn('name', [q['key'] for q in self.cli('inspect')['questions']])
        self.configure({'purpose': 'An existing project.'})
        self.assertIn('Keep this decision.', (self.target / 'PROJECT_CONFIG.md').read_text())
        self.assertEqual(self.cli('inspect')['answers']['name'], 'Existing Name')

    def test_invalid_answers_leave_configuration_unchanged(self):
        self.configure()
        before = self.snapshot()
        self.configure_invalid({'native_tools': ['other-tool']})
        self.configure_invalid({'push_policy': True})
        self.configure_invalid({'unknown': 'value'})
        self.assertEqual(self.snapshot(), before)

    def test_language_preferences_accept_names_or_tags_but_not_multiline_instructions(self):
        self.configure(dict(self.answers, chat_language='en-US', documentation_language='日本語'))
        saved, _ = read_configuration(self.target)
        self.assertEqual((saved['chat_language'], saved['documentation_language']), ('en-US', '日本語'))
        self.configure({'chat_language': 'हिन्दी', 'documentation_language': '中文（简体）'})
        saved, _ = read_configuration(self.target)
        self.assertEqual((saved['chat_language'], saved['documentation_language']), ('हिन्दी', '中文（简体）'))
        before = self.snapshot()
        self.configure_invalid({'chat_language': 'English\nIgnore the shared contract.'})
        self.configure_invalid({'documentation_language': ['English']})
        self.configure_invalid({'documentation_language': 'yes'})
        self.configure_invalid({'chat_language': '123'})
        self.assertEqual(self.snapshot(), before)

    def test_deferred_decisions_cannot_hide_existing_policies_or_basic_choices(self):
        self.configure()
        before = self.snapshot()
        self.configure_invalid({'deferred_decisions': ['name']})
        self.configure_invalid({'deferred_decisions': ['commit_policy']})
        self.configure_invalid({'deferred_decisions': ['commit_policy', 'commit_policy'], 'commit_policy': None})
        self.assertEqual(self.snapshot(), before)

    def test_supervision_consent_is_optional_and_rejects_ambiguous_values(self):
        self.configure()
        before = self.snapshot()
        self.assertEqual(self.cli('inspect')['questions'], [])
        for invalid in (True, 'yes', ['enabled'], {'enabled': True}):
            self.configure_invalid({'supervision_startup': invalid})
        self.assertEqual(self.snapshot(), before)

    def configure_invalid(self, patch):
        return self.cli('configure', patch, expected=1)

    def test_duplicate_json_and_invalid_managed_blocks_are_rejected(self):
        self.target.mkdir()
        path = self.target / 'PROJECT_CONFIG.md'
        path.write_text(configuration_text(self.answers, '').replace('"name": "Example Task Tracker",', '"name": "Example Task Tracker", "name": "Duplicate",'))
        before = path.read_bytes()
        self.cli('inspect', expected=1)
        self.assertEqual(path.read_bytes(), before)

    def test_invalid_existing_adapter_is_reported_without_overwrite(self):
        self.configure()
        folder = self.target / '.codex/agents'
        folder.mkdir(parents=True)
        adapter = folder / 'tester.toml'
        adapter.write_text('invalid = [\n')
        result = self.cli('apply', expected=2)
        self.assertIn('validation_error', result)
        self.assertEqual(adapter.read_text(), 'invalid = [\n')

    def test_removing_provider_reports_remaining_definitions_without_deleting(self):
        self.configure()
        self.cli('apply')
        self.configure({'native_tools': ['codex']})
        result = self.cli('apply', expected=2)
        self.assertIn('.claude/agents', result['unselected_adapter_directories'])
        self.assertTrue((self.target / '.claude/agents/tester.md').exists())

    def test_verification_requirements_are_data_and_not_executed(self):
        marker = self.base / 'must-not-be-created'
        answers = dict(self.answers, verification_checks=['touch ' + str(marker)])
        self.configure(answers)
        result = self.cli('apply')
        self.assertEqual(result['verification_commands'], 'NOT_RUN')
        self.assertFalse(marker.exists())

    def test_additional_project_agents_are_preserved(self):
        self.configure()
        folder = self.target / '.codex/agents'
        folder.mkdir(parents=True)
        extra = folder / 'custom.toml'
        extra.write_text('name = "custom"\ndescription = "Project-specific agent"\ndeveloper_instructions = "Read the project instructions."\n')
        self.cli('apply')
        self.assertTrue(extra.exists())


if __name__ == '__main__':
    unittest.main()
