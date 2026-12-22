# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Exercise installed commands independently of the downloaded checkout."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts.initialize_project import missing_answers, read_configuration
from scripts.toolkit_distribution import ROOT, collect
from fakes import requires_symlinks


class ToolkitInstallationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.source = self.base / 'download'
        for relative, content in collect(ROOT).items():
            path = self.source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.prefix = self.base / 'installed toolkit'
        self.bin = self.base / 'command bin'
        self.project = self.base / 'new project'
        self.answers = json.loads((ROOT / 'examples/bootstrap-answers.json').read_text())
        self.answer_file = self.base / 'answers.json'
        self.answer_file.write_text(json.dumps(self.answers))
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')

    def run_command(self, args, expected=0, input_text=None):
        result = subprocess.run(args, input=input_text, capture_output=True, text=True,
                                cwd=self.base, env=self.env, timeout=15)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def install(self, expected=0, extra=(), languages=True, input_text=None):
        language_args = ['--chat-language', 'English', '--documentation-language', 'English'] if languages else []
        result = self.run_command([sys.executable, str(self.source / 'scripts/install.py'),
            '--prefix', str(self.prefix), '--bin-dir', str(self.bin), *language_args, *extra], expected, input_text)
        value = json.loads(result.stdout if result.stdout else result.stderr)
        if expected == 0:
            self.installed = value
        return value

    def tool(self, *args, expected=0, input_text=None):
        return self.run_command([self.installed['command'], *map(str, args)], expected, input_text)

    def initialize(self, expected=0, extra=()):
        result = self.tool('init', self.project, '--answers', self.answer_file,
                           '--non-interactive', *extra, expected=expected)
        return json.loads(result.stdout or result.stderr)

    def snapshot(self):
        return {p.relative_to(self.project).as_posix(): p.read_bytes()
                for p in self.project.rglob('*') if p.is_file()}

    def test_installed_command_survives_moving_download_and_initializes_empty_project(self):
        installed = self.install()
        self.source.rename(self.base / 'download-moved')
        version = json.loads(self.tool('--version').stdout)
        self.assertEqual(version['content_sha256'], installed['content_sha256'])
        self.assertEqual((Path(installed['snapshot']) / 'LICENSE').read_bytes(), (ROOT / 'LICENSE').read_bytes())
        audit = self.run_command([sys.executable, str(Path(installed['snapshot']) / 'scripts/validate_licenses.py')])
        self.assertIn('PASS', audit.stdout)
        result = self.initialize()
        self.assertEqual(result['status'], 'initialized')
        self.assertEqual(result['model_calls'], 0)
        self.assertFalse(result['monitor_started'])
        self.assertTrue((self.project / 'AGENTS.md').is_file())
        self.assertNotIn('Commit and push changes when appropriate', (self.project / 'AGENTS.md').read_text())
        self.assertTrue((self.project / 'docs/design/HLD.md').is_file())
        self.assertIn('Status: Draft', (self.project / 'docs/design/HLD.md').read_text())
        self.assertFalse((self.project / '.agent-runtime').exists())
        record = json.loads((self.project / '.agents-monitor.json').read_text())
        self.assertEqual(record['toolkit']['content_sha256'], installed['content_sha256'])
        self.run_command(['git', 'init', str(self.project)])
        ignored = self.run_command(['git', '-C', str(self.project), 'check-ignore',
                                   'AGENTS.md', 'PROJECT_CONFIG.md', '.agents-monitor.json',
                                   'docs/design/HLD.md'])
        self.assertEqual(set(ignored.stdout.splitlines()),
                         {'AGENTS.md', 'PROJECT_CONFIG.md', '.agents-monitor.json', 'docs/design/HLD.md'})
        check = self.run_command([sys.executable, str(self.project / 'scripts/validate_adapters.py'),
            '--project', str(self.project), '--providers', 'codex', 'claude'])
        self.assertIn('PASS', check.stdout)

    def test_existing_project_keeps_instructions_source_and_saved_preferences(self):
        self.install()
        self.project.mkdir()
        (self.project / 'README.md').write_text('Existing project readme.\n')
        (self.project / 'AGENTS.md').write_text('Existing project instructions.\n')
        (self.project / 'PROJECT_CONFIG.md').write_text('# Saved notes\n\n- Name: Existing Name\n\nKeep this note.\n')
        (self.project / 'src').mkdir()
        (self.project / 'src/custom.txt').write_text('Existing source.\n')
        self.answer_file.write_text(json.dumps({k: v for k, v in self.answers.items() if k != 'name'}))
        result = self.initialize(expected=2)
        self.assertEqual(result['status'], 'needs_reconciliation')
        self.assertIn('AGENTS.md', result['preserved'])
        self.assertIn('README.md', result['preserved'])
        self.assertEqual((self.project / 'README.md').read_text(), 'Existing project readme.\n')
        self.assertEqual((self.project / 'AGENTS.md').read_text(), 'Existing project instructions.\n')
        self.assertEqual((self.project / 'src/custom.txt').read_text(), 'Existing source.\n')
        saved, notes = read_configuration(self.project)
        self.assertEqual(saved['name'], 'Existing Name')
        self.assertIn('Keep this note.', notes)

    def test_reinstall_and_repeated_initialization_are_idempotent(self):
        first = self.install()
        self.initialize()
        before = self.snapshot()
        second = self.install()
        self.assertEqual(first['content_sha256'], second['content_sha256'])
        self.assertEqual(len(list((self.prefix / 'versions').iterdir())), 1)
        result = self.initialize()
        self.assertTrue(all(item['action'] == 'unchanged' for item in result['files']))
        self.assertEqual(self.snapshot(), before)

    def test_init_dry_run_saves_neither_configuration_nor_generated_files(self):
        self.install()
        result = self.initialize(extra=('--dry-run',))
        self.assertEqual(result['status'], 'planned')
        self.assertFalse(self.project.exists())

    def test_install_dry_run_creates_no_installation(self):
        result = self.install(extra=('--dry-run',))
        self.assertEqual(result['status'], 'planned')
        self.assertFalse(self.prefix.exists())
        self.assertFalse(self.bin.exists())

    def test_first_installation_without_language_choices_returns_two_questions(self):
        result = self.install(expected=2, languages=False, extra=('--non-interactive',))
        self.assertEqual([q['key'] for q in result['questions']], ['chat_language', 'documentation_language'])
        self.assertTrue(all(q['default'] == 'English' for q in result['questions']))
        self.assertFalse(self.prefix.exists())
        self.assertFalse(self.bin.exists())

    def test_installer_collects_independent_choices_and_reinstall_preserves_them(self):
        result = self.install(languages=False, extra=('--interactive',), input_text='Spanish\nFrench\n')
        self.assertEqual(result['language_preferences'], {'chat_language': 'Spanish', 'documentation_language': 'French'})
        saved = (self.prefix / 'preferences.json').read_bytes()
        again = self.install(languages=False, extra=('--non-interactive',))
        self.assertEqual(again['language_preferences'], result['language_preferences'])
        self.assertEqual((self.prefix / 'preferences.json').read_bytes(), saved)
        inspected = json.loads(self.tool('init', self.project, '--non-interactive', expected=2).stdout)
        self.assertEqual([(q['key'], q.get('default')) for q in inspected['questions'][:2]],
                         [('chat_language', 'Spanish'), ('documentation_language', 'French')])
        self.assertFalse(self.project.exists())

    def test_installer_enter_confirms_english_defaults(self):
        result = self.install(languages=False, extra=('--interactive',), input_text='\n\n')
        self.assertEqual(result['language_preferences'], {'chat_language': 'English', 'documentation_language': 'English'})

    def test_installer_partial_choices_survive_eof(self):
        self.install(expected=2, languages=False, extra=('--interactive',), input_text='Spanish\n')
        saved = json.loads((self.prefix / 'preferences.json').read_text())
        self.assertEqual(saved, {'schema_version': 1, 'chat_language': 'Spanish'})
        result = self.install(languages=False, extra=('--interactive',), input_text='English\n')
        self.assertEqual(result['language_preferences'], {'chat_language': 'Spanish', 'documentation_language': 'English'})

    def test_installer_language_dry_run_saves_no_preferences(self):
        result = self.install(languages=False, extra=('--interactive', '--dry-run'), input_text='Spanish\nFrench\n')
        self.assertEqual(result['status'], 'planned')
        self.assertFalse(self.prefix.exists())
        self.assertFalse(self.bin.exists())

    def test_project_overrides_installation_defaults_without_changing_them(self):
        self.install(languages=False, extra=('--interactive',), input_text='Spanish\nFrench\n')
        saved = (self.prefix / 'preferences.json').read_bytes()
        self.answers.update(chat_language='English', documentation_language='Spanish', purpose='Gestionar tareas del equipo.')
        self.answer_file.write_text(json.dumps(self.answers, ensure_ascii=False))
        self.initialize()
        answers, _ = read_configuration(self.project)
        self.assertEqual(answers['chat_language'], 'English')
        self.assertEqual(answers['documentation_language'], 'Spanish')
        self.assertEqual(answers['purpose'], 'Gestionar tareas del equipo.')
        self.assertIn('Use English for chat and Spanish for project-authored documentation',
                      (self.project / 'AGENTS.md').read_text())
        self.assertIn('Gestionar tareas del equipo.', (self.project / 'README.md').read_text())
        self.assertEqual((self.prefix / 'preferences.json').read_bytes(), saved)
        self.assertEqual((self.project / 'docs/licenses/agents-monitor/LICENSE').read_bytes(), (ROOT / 'LICENSE').read_bytes())

    def test_legacy_project_requests_only_missing_languages_and_preserves_other_answers(self):
        self.install()
        legacy = {k: v for k, v in self.answers.items() if k not in {'chat_language', 'documentation_language'}}
        self.answer_file.write_text(json.dumps(legacy))
        result = self.initialize(expected=2)
        self.assertEqual([q['key'] for q in result['questions']], ['chat_language', 'documentation_language'])
        self.assertEqual(read_configuration(self.project)[0], legacy)
        result = self.tool('init', self.project, '--chat-language', 'French', '--documentation-language', 'Portuguese', '--non-interactive')
        self.assertEqual(json.loads(result.stdout)['status'], 'initialized')
        self.assertEqual(read_configuration(self.project)[0], dict(legacy, chat_language='French', documentation_language='Portuguese'))

    def test_changing_one_project_language_preserves_the_other_and_existing_instructions(self):
        self.install()
        self.answers.update(chat_language='Spanish', documentation_language='French')
        self.answer_file.write_text(json.dumps(self.answers))
        self.initialize()
        original = (self.project / 'AGENTS.md').read_bytes()
        result = self.tool('init', self.project, '--chat-language', 'German', '--non-interactive', expected=2)
        self.assertIn('AGENTS.md', json.loads(result.stdout)['preserved'])
        saved = read_configuration(self.project)[0]
        self.assertEqual((saved['chat_language'], saved['documentation_language']), ('German', 'French'))
        self.assertEqual((self.project / 'AGENTS.md').read_bytes(), original)

    def test_noninteractive_init_returns_questions_without_creating_project(self):
        self.install()
        result = json.loads(self.tool('init', self.project, '--non-interactive', expected=2).stdout)
        self.assertEqual(result['status'], 'needs_answers')
        self.assertIn('name', [item['key'] for item in result['questions']])
        self.assertFalse(self.project.exists())

    def test_partial_answers_survive_process_restart_and_are_not_asked_again(self):
        self.install()
        self.answer_file.write_text(json.dumps({'name': 'Saved Name'}))
        self.initialize(expected=2)
        result = json.loads(self.tool('init', self.project, '--non-interactive', expected=2).stdout)
        self.assertEqual(result['answers']['name'], 'Saved Name')
        self.assertNotIn('name', [item['key'] for item in result['questions']])
        self.assertEqual({p.name for p in self.project.iterdir()}, {'PROJECT_CONFIG.md', '.gitignore'})

    def test_terminal_wizard_collects_conditional_questions_and_generates_project(self):
        self.install()
        answers = {}
        lines = []
        while missing_answers(answers):
            key = missing_answers(answers)[0]
            value = self.answers[key]
            lines.append(json.dumps(value) if isinstance(value, (list, dict)) else value)
            answers[key] = value
        result = self.tool('init', self.project, '--interactive', '--advanced', input_text='\n'.join(lines) + '\n')
        self.assertEqual(json.loads(result.stdout)['status'], 'initialized')
        self.assertIn('Initialization plan:', result.stderr)
        self.assertIn('lld_criteria:', result.stderr)
        self.assertEqual(read_configuration(self.project)[0], self.answers)

    def test_terminal_eof_retains_valid_answers_for_resume(self):
        self.install()
        result = self.tool('init', self.project, '--interactive', input_text='English\nEnglish\nSaved Name\n', expected=2)
        self.assertTrue(json.loads(result.stdout)['interrupted'])
        self.assertEqual(read_configuration(self.project)[0],
                         {'chat_language': 'English', 'documentation_language': 'English', 'name': 'Saved Name'})
        self.answer_file.write_text(json.dumps({k: v for k, v in self.answers.items() if k != 'name'}))
        self.initialize()
        self.assertEqual(read_configuration(self.project)[0]['name'], 'Saved Name')

    def test_quick_wizard_uses_numbered_options_and_defers_policies_without_authority(self):
        self.install()
        result = self.tool('init', self.project, '--interactive',
                           input_text='1\n2\nHarness\nExplore a new project.\n1\n')
        report = json.loads(result.stdout)
        answers, _ = read_configuration(self.project)
        self.assertEqual(report['status'], 'initialized')
        self.assertEqual((answers['chat_language'], answers['documentation_language']), ('English', 'Spanish'))
        self.assertEqual(answers['native_tools'], ['codex'])
        self.assertEqual(missing_answers(answers), [])
        self.assertIn('scope', missing_answers(answers, include_deferred=True))
        for key in ('hld_approval', 'lld_approval', 'verification_checks', 'commit_policy', 'push_policy',
                    'delegation_scope', 'cost_policy', 'runtime_profile'):
            self.assertIn(key, report['deferred_decisions'])
            self.assertIsNone(answers[key])
            self.assertNotIn(key + ':', result.stderr)
        self.assertFalse((self.project / '.codex').exists())
        self.assertIn('Pending decision', (self.project / 'docs/design/HLD.md').read_text())
        self.assertIn('grant no authority', (self.project / 'AGENTS.md').read_text())
        repeated = self.tool('init', self.project, '--non-interactive')
        self.assertEqual(json.loads(repeated.stdout)['deferred_decisions'], report['deferred_decisions'])

    def test_custom_tool_selection_and_resolving_one_deferred_decision(self):
        self.install()
        self.tool('init', self.project, '--interactive',
                  input_text='English\nEnglish\nHarness\nExplore.\n5\n["claude"]\n')
        answers, _ = read_configuration(self.project)
        self.assertEqual(answers['native_tools'], ['claude'])
        # Answer files resolve prior deferrals without silently replacing project docs.
        self.answer_file.write_text(json.dumps({'verification_checks': ['Run agreed checks.']}))
        self.initialize(expected=2)
        answers, _ = read_configuration(self.project)
        self.assertNotIn('verification_checks', answers['deferred_decisions'])
        self.assertIsNone(answers['commit_policy'])

    def test_quick_setup_dry_run_saves_no_answers_ignore_rules_or_policies(self):
        self.install()
        result = self.tool('init', self.project, '--interactive', '--dry-run',
                           input_text='\n\nHarness\nExplore.\n4\n')
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'planned')
        self.assertIn('commit_policy', report['deferred_decisions'])
        self.assertFalse(self.project.exists())

    def test_advanced_setup_revisits_deferred_decisions_and_installs_confirmed_adapters(self):
        self.install()
        self.tool('init', self.project, '--interactive', input_text='\n\nHarness\nExplore.\n1\n')
        pending = self.tool('init', self.project, '--advanced', '--non-interactive', expected=2)
        report = json.loads(pending.stdout)
        keys = [q['key'] for q in report['questions']]
        self.assertIn('commit_policy', keys)
        self.assertNotIn('name', keys)
        commit = next(q for q in report['questions'] if q['key'] == 'commit_policy')
        self.assertTrue(any(option.get('action') == 'defer' for option in commit['options']))
        result = self.tool('init', self.project, '--advanced', '--non-interactive',
                           '--answers', self.answer_file, expected=2)
        answers, _ = read_configuration(self.project)
        self.assertEqual(answers['deferred_decisions'], [])
        self.assertTrue((self.project / '.codex/agents/implementer.toml').exists())
        self.assertEqual(answers['commit_policy'], self.answers['commit_policy'])
        self.assertEqual(json.loads(result.stdout)['status'], 'needs_reconciliation')

    def test_advanced_wizard_can_defer_every_optional_decision_and_finish(self):
        self.install()
        from scripts.initialize_project import BASIC_FIELDS
        answers = {key: self.answers[key] for key in BASIC_FIELDS}
        self.answer_file.write_text(json.dumps(answers))
        result = self.tool('init', self.project, '--answers', self.answer_file, '--advanced', '--interactive',
                           input_text='later\n' * 30)
        saved, _ = read_configuration(self.project)
        self.assertEqual(json.loads(result.stdout)['status'], 'initialized')
        self.assertIn('commit_policy', saved['deferred_decisions'])
        self.assertIsNone(saved['commit_policy'])

    def test_language_options_reject_confirmation_and_repair_legacy_yes_preference(self):
        self.install()
        path = self.prefix / 'preferences.json'
        path.write_text(json.dumps(dict(schema_version=1, chat_language='English', documentation_language='yes')))
        result = self.install(languages=False, extra=('--interactive',), input_text='yes\n6\nen-US\n')
        self.assertEqual(result['language_preferences'], {'chat_language': 'English', 'documentation_language': 'en-US'})
        self.assertEqual(json.loads(path.read_text())['documentation_language'], 'en-US')

    def test_advanced_custom_commit_policy_and_plain_text_verification_check(self):
        self.install()
        self.answer_file.write_text(json.dumps({key: value for key, value in self.answers.items()
                                               if key not in {'verification_checks', 'commit_policy'}}))
        result = self.tool('init', self.project, '--advanced', '--interactive', '--answers', self.answer_file,
                           input_text='1\nRun the agreed test suite.\n4\nOnly commit when I say ship.\n')
        self.assertEqual(json.loads(result.stdout)['status'], 'initialized')
        answers, _ = read_configuration(self.project)
        self.assertEqual(answers['verification_checks'], ['Run the agreed test suite.'])
        self.assertEqual(answers['commit_policy'], 'Only commit when I say ship.')
        self.assertFalse((self.project / '.git').exists())

    def test_quick_setup_does_not_discard_partially_supplied_runtime_settings(self):
        self.install()
        partial = dict(self.answers, runtime_profile='explicit',
                       runtime_settings={'codex': {'implementer': {'model': 'confirmed-model'}}})
        self.answer_file.write_text(json.dumps(partial))
        result = self.initialize(expected=2)
        self.assertEqual([question['key'] for question in result['questions']], ['runtime_settings'])
        saved, _ = read_configuration(self.project)
        self.assertEqual(saved['runtime_settings'], partial['runtime_settings'])
        self.assertNotIn('runtime_settings', saved.get('deferred_decisions', []))

    def test_unrelated_command_is_not_overwritten(self):
        self.bin.mkdir()
        launcher = self.bin / ('agents-monitor.cmd' if os.name == 'nt' else 'agents-monitor')
        launcher.write_text('Unrelated user command.\n')
        self.install(expected=1)
        self.assertEqual(launcher.read_text(), 'Unrelated user command.\n')
        self.assertFalse(self.prefix.exists())

    def test_user_edits_to_installed_launcher_are_preserved(self):
        self.install()
        launcher = Path(self.installed['command'])
        launcher.write_text('User-edited launcher.\n')
        record = (self.prefix / 'installation.json').read_bytes()
        self.install(expected=1)
        self.assertEqual(launcher.read_text(), 'User-edited launcher.\n')
        self.assertEqual((self.prefix / 'installation.json').read_bytes(), record)

    def test_changed_installed_snapshot_is_detected_before_initialization(self):
        self.install()
        (Path(self.installed['snapshot']) / 'templates/AGENTS.md').write_text('Changed template.\n')
        result = self.tool('init', self.project, '--answers', self.answer_file, '--non-interactive', expected=1)
        self.assertIn('snapshot has changed', result.stderr)
        self.assertFalse(self.project.exists())
        self.install(expected=1)

    def test_new_toolkit_snapshot_keeps_old_version_and_project_pin(self):
        first = self.install()
        self.initialize()
        before = self.snapshot()
        (self.source / 'README.md').write_text('New toolkit release.\n')
        second = self.install()
        self.assertNotEqual(first['content_sha256'], second['content_sha256'])
        self.assertEqual(len(list((self.prefix / 'versions').iterdir())), 2)
        result = self.tool('init', self.project, '--answers', self.answer_file, '--non-interactive', expected=1)
        self.assertIn('pinned to another toolkit', result.stderr)
        self.assertEqual(self.snapshot(), before)
        result = self.run_command([sys.executable, str(Path(first['snapshot']) / 'scripts/agents_monitor.py'),
            'init', str(self.project), '--non-interactive'])
        self.assertEqual(json.loads(result.stdout)['status'], 'initialized')

    def test_toolkit_source_cannot_be_initialized_as_a_consuming_project(self):
        result = self.run_command([sys.executable, str(self.source / 'scripts/agents_monitor.py'),
            'init', str(self.source), '--answers', str(self.answer_file), '--non-interactive'], expected=1)
        self.assertIn('toolkit itself', result.stderr)
        self.assertFalse((self.source / 'PROJECT_CONFIG.md').exists())

    def test_installed_command_also_rejects_a_separate_toolkit_checkout(self):
        self.install()
        result = self.tool('init', self.source, '--answers', self.answer_file, '--non-interactive', expected=1)
        self.assertIn('toolkit checkout', result.stderr)
        self.assertFalse((self.source / 'PROJECT_CONFIG.md').exists())

    def test_guardian_help_works_from_installed_shared_engine_without_a_ledger(self):
        self.install()
        result = self.tool('guardian', '--help')
        self.assertIn('configure-compaction', result.stdout)
        self.assertFalse((self.base / '.agent-runtime').exists())

    @requires_symlinks
    def test_symlinked_install_destination_is_rejected_before_writes(self):
        outside = self.base / 'outside'
        outside.mkdir()
        self.prefix.symlink_to(outside, target_is_directory=True)
        self.install(expected=1)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse(self.bin.exists())

    @requires_symlinks
    def test_symlinked_project_destination_is_rejected_before_generation(self):
        self.install()
        outside = self.base / 'outside'
        outside.mkdir()
        self.project.mkdir()
        (self.project / 'docs').symlink_to(outside, target_is_directory=True)
        self.initialize(expected=1)
        self.assertEqual(list(self.project.iterdir()), [self.project / 'docs'])
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
