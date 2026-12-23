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
from scripts.toolkit_distribution import ROOT, VERSION, collect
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
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                        AGENTS_MONITOR_DATA_DIR=str(self.base / 'isolated user data'))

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
        self.assertEqual({p.name for p in self.project.iterdir()}, {'PROJECT_CONFIG.md', '.gitignore', '.agents-monitor-recovery'})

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

    def prepare_update(self, legacy=False):
        first = self.install()
        self.initialize()
        if legacy:
            path = self.project / '.agents-monitor.json'
            record = json.loads(path.read_text())
            record.pop('generated_files')
            path.write_text(json.dumps(record, indent=2) + '\n')
        for name in ('templates/AGENTS.md', 'agents/README.md'):
            with (self.source / name).open('a') as stream:
                stream.write('\nNew toolkit guidance.\n')
        second = self.install()
        return first, second

    def test_update_preserves_configuration_app_files_and_customizations_without_upstream_changes(self):
        first, second = self.prepare_update()
        configuration = (self.project / 'PROJECT_CONFIG.md').read_bytes()
        (self.project / 'README.md').write_text('My application README\n')
        (self.project / 'src/app.py').write_text('My application source\n')
        result = json.loads(self.tool('update', self.project).stdout)
        self.assertEqual(result['status'], 'updated')
        self.assertEqual((self.project / 'PROJECT_CONFIG.md').read_bytes(), configuration)
        self.assertEqual((self.project / 'README.md').read_text(), 'My application README\n')
        self.assertEqual((self.project / 'src/app.py').read_text(), 'My application source\n')
        self.assertIn('New toolkit guidance.', (self.project / 'AGENTS.md').read_text())
        self.assertEqual(json.loads((self.project / '.agents-monitor.json').read_text())['toolkit']['content_sha256'], second['content_sha256'])
        backup = Path(result['backup'])
        self.assertNotIn('New toolkit guidance.', (backup / 'AGENTS.md').read_text())
        self.assertEqual(json.loads((backup / '.agents-monitor.json').read_text())['toolkit']['content_sha256'], first['content_sha256'])
        self.assertEqual(json.loads((backup / 'manifest.json').read_text())['phase'], 'completed')
        before = self.snapshot()
        self.assertEqual(json.loads(self.tool('update', self.project).stdout)['status'], 'up_to_date')
        self.assertEqual(self.snapshot(), before)

    def test_update_dry_run_reports_changes_without_saving_files_backup_or_version(self):
        self.prepare_update()
        before = self.snapshot()
        result = json.loads(self.tool('update', self.project, '--dry-run').stdout)
        self.assertEqual(result['status'], 'planned')
        self.assertIn({'path': 'AGENTS.md', 'action': 'update'}, result['files'])
        self.assertEqual(self.snapshot(), before)

    def test_update_conflicts_abort_every_write_and_keep_old_pin(self):
        self.prepare_update()
        with (self.project / 'AGENTS.md').open('a') as stream:
            stream.write('\nMy own instructions.\n')
        before = self.snapshot()
        result = json.loads(self.tool('update', self.project, expected=2).stdout)
        self.assertEqual(result['conflicts'], ['AGENTS.md'])
        self.assertEqual(result['status'], 'needs_reconciliation')
        self.assertEqual(self.snapshot(), before)

    def test_update_legacy_project_reconstructs_verified_older_snapshot(self):
        self.prepare_update(legacy=True)
        result = json.loads(self.tool('update', self.project).stdout)
        self.assertEqual(result['status'], 'updated')
        self.assertEqual(result['baseline'], 'verified_older_snapshot')
        self.assertIn('generated_files', json.loads((self.project / '.agents-monitor.json').read_text()))

    def test_update_legacy_missing_snapshot_requires_explicit_original_location(self):
        first, _ = self.prepare_update(legacy=True)
        moved = self.base / 'older snapshot'
        Path(first['snapshot']).rename(moved)
        before = self.snapshot()
        result = json.loads(self.tool('update', self.project, expected=2).stdout)
        self.assertEqual(result['baseline'], 'missing_snapshot')
        self.assertEqual(self.snapshot(), before)
        result = json.loads(self.tool('update', self.project, '--from-snapshot', moved).stdout)
        self.assertEqual(result['status'], 'updated')

    def test_update_legacy_modified_snapshot_is_rejected_before_project_writes(self):
        first, _ = self.prepare_update(legacy=True)
        (Path(first['snapshot']) / 'README.md').write_text('Edited snapshot\n')
        before = self.snapshot()
        result = self.tool('update', self.project, expected=1)
        self.assertIn('snapshot has changed', result.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_update_locally_deleted_managed_files_conflict(self):
        self.prepare_update()
        (self.project / 'AGENTS.md').unlink()
        before = self.snapshot()
        result = json.loads(self.tool('update', self.project, expected=2).stdout)
        self.assertIn('AGENTS.md', result['conflicts'])
        self.assertEqual(self.snapshot(), before)

    def test_update_can_explicitly_keep_a_reviewed_conflicting_local_file(self):
        _, second = self.prepare_update()
        path = self.project / 'AGENTS.md'
        content = path.read_text() + '\nMy own instructions.\n'
        path.write_text(content)
        result = json.loads(self.tool('update', self.project, '--keep', 'AGENTS.md').stdout)
        self.assertEqual(result['status'], 'updated')
        self.assertEqual(result['kept'], ['AGENTS.md'])
        self.assertEqual(path.read_text(), content)
        self.assertEqual(json.loads((self.project / '.agents-monitor.json').read_text())['toolkit']['content_sha256'], second['content_sha256'])
        self.assertEqual(json.loads(self.tool('update', self.project).stdout)['status'], 'up_to_date')

    def test_update_does_not_accept_unknown_keep_paths(self):
        self.prepare_update()
        before = self.snapshot()
        self.tool('update', self.project, '--keep', '../outside', expected=1)
        self.assertEqual(self.snapshot(), before)

    def test_update_with_recorded_baseline_does_not_require_older_snapshot(self):
        first, _ = self.prepare_update()
        import shutil
        shutil.rmtree(first['snapshot'])
        self.assertEqual(json.loads(self.tool('update', self.project).stdout)['status'], 'updated')

    def test_update_adds_new_generated_files_and_their_ignore_entries(self):
        self.prepare_update()
        path = self.source / 'scripts/initialize_project.py'
        source = path.read_text()
        source = source.replace('    return files\n', "    files['docs/new-toolkit-guide.md'] = 'New guide.\\n'\n    return files\n")
        path.write_text(source)
        self.install()
        result = json.loads(self.tool('update', self.project).stdout)
        self.assertEqual(result['status'], 'updated')
        self.assertEqual((self.project / 'docs/new-toolkit-guide.md').read_text(), 'New guide.\n')
        self.assertIn('/docs/new-toolkit-guide.md', (self.project / '.gitignore').read_text())

    def test_update_interrupted_write_keeps_old_pin_backup_and_can_retry(self):
        from unittest.mock import patch
        from scripts import project_update
        from scripts import initialize_project
        from scripts.toolkit_distribution import describe, replace_file
        first, second = self.prepare_update()
        original_record = (self.project / '.agents-monitor.json').read_bytes()
        calls = []
        def interrupted(path, content, previous=None):
            calls.append(path)
            if len(calls) == 2:
                raise OSError('Synthetic interrupted write')
            return replace_file(path, content, previous)
        with patch.object(project_update, 'describe', return_value=describe(second['snapshot'])), \
                patch.object(initialize_project, 'REPOSITORY', Path(second['snapshot'])), \
                patch.object(project_update, 'replace_file', side_effect=interrupted):
            result = project_update.update(self.project)
        self.assertEqual(result['status'], 'needs_reconciliation')
        self.assertIn('Synthetic interrupted write', result['error'])
        self.assertEqual((self.project / '.agents-monitor.json').read_bytes(), original_record)
        self.assertEqual((Path(result['backup']) / '.agents-monitor.json').read_bytes(), original_record)
        retry = json.loads(self.tool('update', self.project).stdout)
        self.assertEqual(retry['status'], 'updated')
        self.assertEqual(retry['from_toolkit']['content_sha256'], first['content_sha256'])

    @requires_symlinks
    def test_update_rejects_symlinked_destinations_before_any_write(self):
        self.prepare_update()
        outside = self.base / 'outside'
        path = self.project / 'AGENTS.md'
        path.rename(outside)
        path.symlink_to(outside)
        before = outside.read_bytes()
        self.tool('update', self.project, expected=1)
        self.assertEqual(outside.read_bytes(), before)
        self.assertFalse((self.project / '.agent-runtime').exists())

    def test_update_does_not_change_git_index_or_start_runtime(self):
        self.prepare_update()
        self.run_command(['git', 'init', str(self.project)])
        self.run_command(['git', '-C', str(self.project), 'add', '.gitignore'])
        index = (self.project / '.git/index').read_bytes()
        result = json.loads(self.tool('update', self.project).stdout)
        self.assertEqual((self.project / '.git/index').read_bytes(), index)
        self.assertFalse(result['monitor_started'])
        self.assertEqual(result['model_calls'], 0)
        self.assertFalse((self.project / '.agent-runtime/guardian').exists())

    def test_update_without_record_or_in_toolkit_is_rejected(self):
        self.install()
        self.tool('update', self.project, expected=1)
        self.assertFalse(self.project.exists())
        self.tool('update', self.source, expected=1)

    def test_update_validates_preserved_custom_adapters_before_any_write(self):
        self.prepare_update()
        (self.project / '.codex/agents/tester.toml').write_text('Not a valid adapter\n')
        before = self.snapshot()
        result = json.loads(self.tool('update', self.project, expected=2).stdout)
        self.assertIn('validation_error', result)
        self.assertEqual(self.snapshot(), before)

    def fake_provider(self, provider, exit_code=0):
        from fakes import fake_executable
        directory = self.base / 'provider tools'
        directory.mkdir(exist_ok=True)
        body = ('import json,os,sys\n'
                'print(json.dumps(dict(argv=sys.argv[1:],cwd=os.getcwd(),configuration_exists=os.path.isfile("PROJECT_CONFIG.md"))))\n'
                f'sys.exit({exit_code})\n')
        if os.name == 'nt':
            path = directory / (provider + '.py')
            path.write_text(body)
            (directory / (provider + '.cmd')).write_text(
                '@echo off\n"' + sys.executable + '" "%~dp0' + provider + '.py" %*\nexit /b %errorlevel%\n')
        else:
            fake_executable(directory / provider, body)
        self.env['PATH'] = str(directory) + os.pathsep + self.env.get('PATH', '')

    def test_start_opens_both_clients_with_continuation_prompt_and_project_cwd(self):
        self.install()
        self.initialize()
        before = self.snapshot()
        for provider in ('codex', 'claude'):
            self.fake_provider(provider)
            result = json.loads(self.tool('start', provider, '--target', self.project).stdout)
            self.assertEqual(Path(result['cwd']), self.project)
            self.assertTrue(result['configuration_exists'])
            self.assertEqual(len(result['argv']), 1)
            prompt = result['argv'][0]
            for name in ('AGENTS.md', 'PROJECT_CONFIG.md', 'RESUME.md', 'Deferred', 'one necessary question'):
                self.assertIn(name, prompt)
            self.assertNotIn('--dangerously', prompt)
        self.assertEqual(self.snapshot(), before)

    def test_start_dry_run_does_not_launch_client_or_change_project(self):
        self.install()
        self.initialize()
        self.fake_provider('codex', exit_code=7)
        before = self.snapshot()
        result = json.loads(self.tool('start', 'codex', '--target', self.project, '--dry-run').stdout)
        self.assertEqual(result['status'], 'planned')
        self.assertEqual(result['model_calls'], 0)
        self.assertEqual(self.snapshot(), before)

    def test_project_start_script_survives_project_move_and_has_no_toolkit_import_dependency(self):
        self.install()
        self.initialize()
        self.fake_provider('codex')
        moved = self.base / 'moved project'
        self.project.rename(moved)
        result = self.run_command([sys.executable, moved / 'scripts/start_agent.py', 'codex'])
        self.assertEqual(Path(json.loads(result.stdout)['cwd']), moved)

    def test_start_preserves_client_exit_code_and_skips_project_path_wrappers(self):
        self.install()
        self.initialize()
        self.fake_provider('codex', exit_code=7)
        local = self.project / ('codex.cmd' if os.name == 'nt' else 'codex')
        local.write_text('Not the provider executable\n')
        local.chmod(0o700)
        self.env['PATH'] = str(self.project) + os.pathsep + self.env['PATH']
        result = self.tool('start', 'codex', '--target', self.project, expected=7)
        self.assertEqual(Path(json.loads(result.stdout)['cwd']), self.project)

    def test_start_requires_selected_provider_and_available_cli(self):
        self.install()
        self.answers['native_tools'] = []
        self.answer_file.write_text(json.dumps(self.answers))
        self.initialize()
        self.fake_provider('codex')
        self.assertIn('not selected', self.tool('start', 'codex', '--target', self.project, expected=1).stderr)
        self.answers['native_tools'] = ['codex']
        self.answer_file.write_text(json.dumps(self.answers))
        self.initialize()
        self.env['PATH'] = str(self.base / 'missing-providers')
        self.assertIn('available on PATH', self.tool('start', 'codex', '--target', self.project, expected=1).stderr)

    def test_start_shortcuts_are_generated_and_ignored(self):
        self.install()
        self.initialize()
        for provider in ('codex', 'claude'):
            path = self.project / f'start-{provider}.cmd'
            self.assertIn(b'py -3 "%~dp0scripts\\start_agent.py"', path.read_bytes())
            self.assertIn('/' + path.name, (self.project / '.gitignore').read_text())
        if os.name == 'nt':
            import shutil
            if shutil.which('py'):
                self.fake_provider('codex')
                result = self.run_command([self.project / 'start-codex.cmd'])
                self.assertEqual(Path(json.loads(result.stdout)['cwd']), self.project)

    def prepare_feature(self):
        self.answer_file.write_text(json.dumps(dict(chat_language='English', documentation_language='English',
            title='Existing-code feature', goal='Expose the requested behavior.', acceptance_criteria=['The owner sees the result.'],
            scope='Only this behavior.', compatibility='Preserve existing data.', constraints=['No additional service.'],
            verification_checks=['Run the agreed regression checks.'])))
        return json.loads(self.tool('feature', self.project, '--answers', self.answer_file, '--non-interactive').stdout)

    def test_installed_feature_handoff_opens_both_simulated_clients_without_initialization(self):
        self.install()
        self.source.rename(self.base / 'removed download')
        self.project.mkdir()
        source = self.project / 'application.py'
        source.write_text('User code must remain intact.\n')
        result = self.prepare_feature()
        self.assertEqual(result['status'], 'draft')
        before = self.snapshot()
        for provider in ('codex', 'claude'):
            self.fake_provider(provider)
            opened = json.loads(self.tool('start', provider, '--target', self.project).stdout)
            self.assertEqual(Path(opened['cwd']), self.project)
            self.assertEqual(len(opened['argv']), 1)
            prompt = opened['argv'][0]
            self.assertIn('docs/features/feature-001.md', prompt)
            self.assertIn('not toolkit initialization', prompt)
            self.assertIn('does not approve scope', prompt)
            self.assertFalse(opened['configuration_exists'])
            self.assertNotIn('Would you like to start the monitor', prompt)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(source.read_text(), 'User code must remain intact.\n')

    def test_feature_handoff_preserves_initialized_preferences_and_pin(self):
        self.install()
        self.initialize()
        original = {name: (self.project / name).read_bytes()
                    for name in ('PROJECT_CONFIG.md', '.agents-monitor.json', 'AGENTS.md', 'CLAUDE.md')}
        self.prepare_feature()
        self.fake_provider('codex')
        planned = json.loads(self.tool('start', 'codex', '--target', self.project, '--dry-run').stdout)
        self.assertIn('docs/features/feature-001.md', planned['command'][1])
        self.assertIn('After initializing your session context', planned['command'][1])
        for name, content in original.items():
            self.assertEqual((self.project / name).read_bytes(), content)

    def test_portable_feature_handoff_survives_project_move_without_installed_modules(self):
        self.install()
        self.initialize()
        self.prepare_feature()
        self.fake_provider('codex')
        moved = self.base / 'moved feature project'
        self.project.rename(moved)
        self.source.rename(self.base / 'download gone')
        Path(self.installed['prefix']).rename(self.base / 'installation gone')
        result = self.run_command([sys.executable, moved / 'scripts/start_agent.py', 'codex', '--dry-run'])
        planned = json.loads(result.stdout)
        self.assertEqual(Path(planned['cwd']), moved)
        self.assertIn('docs/features/feature-001.md', planned['command'][1])

    def test_uninitialized_feature_start_requires_confirmed_languages(self):
        self.install()
        self.project.mkdir()
        self.tool('feature', self.project, '--non-interactive', expected=2)
        self.fake_provider('codex')
        result = self.tool('start', 'codex', '--target', self.project, expected=1)
        self.assertIn('Confirm the feature chat_language', result.stderr)

    def prepare_implementation_plan(self):
        self.prepare_feature()
        (self.project / 'feature.py').write_text('Existing feature source.\n', encoding='utf-8')
        plan = dict(summary='Implement a bounded feature.', affected_paths=['feature.py'], design_refs=[],
            checks=[dict(id='verify-feature', description='Verify the observable feature.', command=None, cwd='.')],
            tasks=[dict(id='implement-feature', title='Implement and verify the feature.', depends_on=[], paths=['feature.py'],
                        acceptance_criteria=['The owner sees the requested result.'], check_ids=['verify-feature'])])
        self.answer_file.write_text(json.dumps(plan), encoding='utf-8')
        return json.loads(self.tool('feature', self.project, '--plan', self.answer_file).stdout)

    def test_installed_plan_start_resumes_pending_review_in_both_simulated_clients(self):
        self.install()
        self.project.mkdir()
        self.prepare_implementation_plan()
        self.source.rename(self.base / 'download removed')
        before = self.snapshot()
        for provider in ('codex', 'claude'):
            self.fake_provider(provider)
            opened = json.loads(self.tool('start', provider, '--target', self.project).stdout)
            self.assertEqual(len(opened['argv']), 1)
            self.assertIn('Observed phase: needs_approval', opened['argv'][0])
            self.assertIn('not independently authenticated', opened['argv'][0])
            self.assertNotIn('Observed phase: accepted', opened['argv'][0])
        self.assertEqual(self.snapshot(), before)

    def test_portable_implementation_plan_survives_move_without_shared_installation(self):
        self.install()
        self.initialize()
        self.prepare_implementation_plan()
        original_pin = (self.project / '.agents-monitor.json').read_bytes()
        self.fake_provider('codex')
        moved = self.base / 'moved tracked project'
        self.project.rename(moved)
        Path(self.installed['prefix']).rename(self.base / 'installation removed')
        result = self.run_command([sys.executable, moved / 'scripts/start_agent.py', 'codex', '--dry-run'])
        opened = json.loads(result.stdout)
        self.assertIn('Observed phase: needs_approval', opened['command'][1])
        self.assertEqual((moved / '.agents-monitor.json').read_bytes(), original_pin)

    def test_start_offers_supervision_after_context_initialization_without_starting_services(self):
        self.install()
        self.initialize()
        self.fake_provider('codex')
        before = self.snapshot()
        for provider in ('codex', 'claude'):
            self.fake_provider(provider)
            result = json.loads(self.tool('start', provider, '--target', self.project).stdout)
            prompt = result['argv'][0]
            self.assertIn('After initializing your session context', prompt)
            self.assertIn('Would you like to start the monitor and guardian workflow?', prompt)
            self.assertIn('Wait for an explicit answer', prompt)
            self.assertIn('Later', prompt)
            self.assertIn('not automatically adopted', prompt)
            self.assertIn('report setup pending', prompt)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.project / '.agent-runtime').exists())
        self.assertTrue((self.project / 'docs/supervision-startup.md').is_file())
        self.assertIn('/docs/supervision-startup.md', (self.project / '.gitignore').read_text())

    def test_saved_supervision_preferences_control_offer_without_launch_side_effects(self):
        self.install()
        self.initialize()
        self.fake_provider('codex')
        for choice in ('enabled', 'disabled', 'later', 'ask'):
            with self.subTest(choice=choice):
                self.answer_file.write_text(json.dumps({'supervision_startup': choice}))
                self.initialize()
                saved, _ = read_configuration(self.project)
                self.assertEqual(saved['supervision_startup'], choice)
                self.assertEqual(saved['chat_language'], self.answers['chat_language'])
                result = json.loads(self.tool('start', 'codex', '--target', self.project).stdout)
                prompt = result['argv'][0]
                self.assertEqual('Would you like to start the monitor and guardian workflow?' in prompt,
                                 choice in {'later', 'ask'})
                if choice == 'enabled':
                    self.assertIn('Check prerequisites', prompt)
                elif choice == 'disabled':
                    self.assertIn('Do not launch supervision', prompt)
                elif choice == 'ask':
                    self.assertIn('Yes (this session)', prompt)
                    self.assertIn('Retain answers.supervision_startup=ask', prompt)
                self.assertFalse((self.project / '.agent-runtime').exists())

    def test_project_update_preserves_supervision_choice_and_other_configuration_bytes(self):
        self.answers['supervision_startup'] = 'disabled'
        self.answer_file.write_text(json.dumps(self.answers))
        self.prepare_update()
        configuration = (self.project / 'PROJECT_CONFIG.md').read_bytes()
        result = json.loads(self.tool('update', self.project).stdout)
        self.assertEqual(result['status'], 'updated')
        self.assertEqual((self.project / 'PROJECT_CONFIG.md').read_bytes(), configuration)
        self.fake_provider('codex')
        started = json.loads(self.tool('start', 'codex', '--target', self.project).stdout)
        self.assertIn('The project opted out', started['argv'][0])
        self.assertFalse((self.project / '.agent-runtime/guardian').exists())

    def test_update_requires_reconciliation_of_retired_provider_adapters(self):
        self.prepare_update()
        from scripts.initialize_project import configuration_text
        answers, text = read_configuration(self.project)
        answers['native_tools'] = ['claude']
        (self.project / 'PROJECT_CONFIG.md').write_text(configuration_text(answers, text))
        before = self.snapshot()
        result = json.loads(self.tool('update', self.project, expected=2).stdout)
        self.assertIn('.codex/agents/tester.toml', result['conflicts'])
        self.assertEqual(self.snapshot(), before)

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


    def test_release_identity_retains_exact_content_pin(self):
        installed = self.install()
        version = json.loads(self.tool('--version').stdout)
        self.assertEqual(version['version'], VERSION)
        self.assertEqual(version['compatibility_version'], 1)
        self.assertEqual(version['content_sha256'], installed['content_sha256'])
        self.initialize()
        self.assertEqual(json.loads((self.project / '.agents-monitor.json').read_text())['toolkit']['version'], VERSION)

    def test_legacy_migration_verifies_an_older_human_release(self):
        declaration = self.source / 'scripts/toolkit_version.py'
        current = declaration.read_text()
        declaration.write_text(current.replace("VERSION = '" + VERSION + "'", "VERSION = '0.9.0'"))
        first = self.install()
        self.initialize()
        path = self.project / '.agents-monitor.json'
        record = json.loads(path.read_text())
        record.pop('generated_files')
        path.write_text(json.dumps(record))
        declaration.write_text(current)
        second = self.install()
        self.assertEqual(first['version'], '0.9.0')
        self.assertEqual(second['version'], VERSION)
        result = json.loads(self.tool('update', self.project).stdout)
        self.assertEqual(result['status'], 'updated')
        self.assertEqual(result['baseline'], 'verified_older_snapshot')

    def test_diagnostics_observe_without_creating_ledger_or_changing_project(self):
        self.install()
        self.initialize()
        before = self.snapshot()
        result = json.loads(self.tool('status', self.project).stdout)
        self.assertFalse(result['watcher']['running'])
        self.assertFalse(result['guardian']['initialized'])
        self.assertFalse(result['interactive_session_supervised'])
        report = json.loads(self.tool('doctor', self.project, expected=2).stdout)
        self.assertEqual(report['status'], 'needs_attention')
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.project / '.agent-runtime').exists())

    def configure_supervision(self):
        self.install()
        self.initialize()
        self.tool('guardian', '--workspace', self.project, 'init', '--policy', ROOT / 'examples/guardian/policy.json')
        binding = json.loads((ROOT / 'examples/guardian/monitor-binding.json').read_text())
        binding.update(registry=str(self.base / 'quota.sqlite'), provider='external', auto_checkpoint=False)
        path = self.base / 'binding.json'
        path.write_text(json.dumps(binding))
        self.tool('guardian', '--workspace', self.project, 'configure-monitor', '--input', path)

    def test_owned_monitor_starts_reports_heartbeat_rejects_duplicates_and_stops(self):
        self.configure_supervision()
        self.addCleanup(lambda: self.tool('supervision', 'stop', '--target', self.project))
        result = json.loads(self.tool('supervision', 'start', '--target', self.project, '--session-consent').stdout)
        self.assertEqual(result['status'], 'started')
        self.assertTrue(result['watcher']['running'])
        token = result['watcher']['token']
        result = json.loads(self.tool('supervision', 'start', '--target', self.project, '--session-consent').stdout)
        self.assertEqual(result['status'], 'already_running')
        self.assertEqual(result['watcher']['token'], token)
        result = json.loads(self.tool('status', self.project).stdout)
        self.assertTrue(result['guardian']['configured'])
        self.assertFalse(result['watcher']['monitor']['admission'])
        self.assertFalse(result['interactive_session_supervised'])
        stopped = json.loads(self.tool('supervision', 'stop', '--target', self.project).stdout)
        self.assertEqual(stopped['status'], 'stopped')
        self.assertFalse(stopped['watcher']['running'])

    def test_supervision_requires_consent_and_explicit_prerequisites(self):
        self.install()
        self.initialize()
        result = self.tool('supervision', 'start', '--target', self.project, expected=1)
        self.assertIn('consent', result.stderr)
        result = self.tool('supervision', 'start', '--target', self.project, '--session-consent', expected=1)
        self.assertIn('explicit monitor binding', result.stderr)
        self.assertFalse((self.project / '.agent-runtime').exists())

    def test_portable_profile_roundtrip_preserves_languages_without_authority(self):
        self.install()
        self.answers.update(chat_language='Spanish', documentation_language='French', supervision_startup='enabled')
        self.answer_file.write_text(json.dumps(self.answers))
        self.initialize()
        profile = self.base / 'profile.json'
        self.tool('export-config', self.project, '--output', profile)
        data = json.loads(profile.read_text())
        self.assertEqual(data['answers']['chat_language'], 'Spanish')
        for name in ('commit_policy', 'push_policy', 'delegation_scope', 'guardian_routing', 'supervision_startup'):
            self.assertNotIn(name, data['answers'])
        target = self.base / 'second machine project'
        self.tool('import-config', target, '--input', profile, '--dry-run')
        self.assertFalse(target.exists())
        result = json.loads(self.tool('import-config', target, '--input', profile).stdout)
        self.assertEqual(result['status'], 'initialized')
        answers, _ = read_configuration(target)
        self.assertEqual(answers['documentation_language'], 'French')
        self.assertIsNone(answers.get('supervision_startup'))
        self.assertIsNone(answers.get('push_policy'))
        before = (target / 'PROJECT_CONFIG.md').read_bytes()
        self.tool('import-config', target, '--input', profile, expected=1)
        self.assertEqual((target / 'PROJECT_CONFIG.md').read_bytes(), before)

    def test_import_rejects_embedded_authority(self):
        self.install()
        profile = self.base / 'profile.json'
        profile.write_text(json.dumps(dict(schema_version=1, kind='agents-monitor-preferences', toolkit_version='1.0.0',
                                          answers=dict(chat_language='English', push_policy='Always'))))
        self.tool('import-config', self.project, '--input', profile, expected=1)
        self.assertFalse(self.project.exists())

    def test_recovery_lists_and_restores_original_while_retaining_current_file(self):
        from scripts.file_transactions import replace_file
        self.install()
        self.initialize()
        path = self.project / 'README.md'
        original = path.read_bytes()
        replace_file(path, b'Updated instructions', original)
        report = json.loads(self.tool('recovery', 'list', '--target', self.project).stdout)
        entry = next(item['entry'] for item in report['entries'] if item['path'] == 'README.md')
        self.tool('recovery', 'restore', '--target', self.project, '--entry', entry, '--dry-run')
        self.assertEqual(path.read_bytes(), b'Updated instructions')
        self.tool('recovery', 'restore', '--target', self.project, '--entry', entry)
        self.assertEqual(path.read_bytes(), original)
        self.assertIn(b'Updated instructions', [p.read_bytes() for p in
                      (self.project / '.agents-monitor-recovery').glob('*/previous')])
        self.tool('recovery', 'restore', '--target', self.project, '--entry', '../outside', expected=1)

    def test_stale_heartbeat_does_not_establish_running_supervision(self):
        import time
        from src.guardian import compat
        self.install()
        self.initialize()
        runtime = self.project / '.agent-runtime/supervision'
        runtime.mkdir(parents=True)
        (runtime / 'service.json').write_text(json.dumps(dict(schema_version=1, token='f'*32, pid=os.getpid(),
            boot=compat.boot_identifier(), state='running', heartbeat=time.monotonic()-60)))
        result = json.loads(self.tool('status', self.project).stdout)
        self.assertEqual(result['watcher']['state'], 'stale')
        self.assertFalse(result['watcher']['running'])
        result = json.loads(self.tool('supervision', 'stop', '--target', self.project).stdout)
        self.assertEqual(result['status'], 'not_running')

    def test_fresh_reused_pid_without_owner_lock_is_not_running(self):
        import time
        from src.guardian import compat
        self.install()
        self.initialize()
        runtime = self.project / '.agent-runtime/supervision'
        runtime.mkdir(parents=True)
        (runtime / 'service.json').write_text(json.dumps(dict(schema_version=1, token='e'*32, pid=os.getpid(),
            boot=compat.boot_identifier(), state='running', heartbeat=time.monotonic())), encoding='utf-8')
        before = self.snapshot()
        result = json.loads(self.tool('status', self.project).stdout)
        self.assertFalse(result['watcher']['running'])
        self.assertTrue(result['watcher']['pid_visible'])
        self.assertFalse(result['watcher']['owner_lock_held'])
        self.assertEqual(self.snapshot(), before)

    def test_owned_heartbeat_remains_visible_when_pid_is_not_visible(self):
        from unittest.mock import patch
        import time
        from scripts import project_operations
        from scripts.file_transactions import writer_lock
        self.project.mkdir()
        runtime = self.project / '.agent-runtime/supervision'
        runtime.mkdir(parents=True)
        token = 'd'*32
        owner = 'owner-' + token + '.lock'
        (runtime / 'service.json').write_text(json.dumps(dict(schema_version=1, token=token, pid=os.getpid(),
            boot=project_operations.compat.boot_identifier(), state='running', heartbeat=time.monotonic(), owner_lock=owner)), encoding='utf-8')
        with writer_lock(runtime / owner), patch.object(project_operations.compat, 'process_exists', return_value=False):
            result = project_operations.watcher(self.project)
            self.assertTrue(result['running'])
            self.assertFalse(result['pid_visible'])
            self.assertTrue(result['owner_lock_held'])
        self.assertFalse(project_operations.watcher(self.project)['running'])

    def test_refresh_quota_surfaces_failed_poll_and_preserves_closed_gate(self):
        self.configure_supervision()
        result = json.loads(self.tool('guardian', '--workspace', self.project, 'refresh-quota', expected=2).stdout)
        self.assertEqual(result['stage'], 'UNKNOWN')
        self.assertFalse(result['admission'])
        self.assertIn('fresh observations', result['poll_error'])


    def test_cached_update_notice_reaches_native_start_without_project_changes(self):
        import time
        self.install()
        self.initialize()
        self.fake_provider('codex')
        self.tool('check-updates', '--notify-on-start')
        repository = json.loads((self.prefix / 'installation.json').read_text())['update_repository']
        (self.prefix / 'updates').mkdir()
        (self.prefix / 'updates/cache.json').write_text(json.dumps(dict(schema_version=1, checked_at=time.time(),
            status='checked', repository=repository,
            releases=[dict(version='99.0.0', ref='release/v99.0.0', revision='0'*40)])))
        before = self.snapshot()
        result = self.tool('start', 'codex', '--target', self.project)
        self.assertIn('99.0.0 is available', result.stderr)
        self.assertEqual(len(json.loads(result.stdout)['argv']), 1)
        self.assertEqual(self.snapshot(), before)
        preview = self.tool('start', 'codex', '--target', self.project, '--dry-run')
        self.assertNotIn('is available', preview.stderr)

    def test_portable_starter_uses_the_cached_notice_cli_contract(self):
        self.install()
        self.initialize()
        self.fake_provider('codex')
        self.fake_provider('agents-monitor')
        folder = self.base / 'provider tools'
        script = folder / ('agents-monitor.py' if os.name == 'nt' else 'agents-monitor')
        body = ('import sys\nassert sys.argv[1:]==["check-updates","--startup"]\n'
                'print("Cached toolkit update is available", file=sys.stderr)\n')
        script.write_text(('' if os.name == 'nt' else '#!' + sys.executable + '\n') + body)
        script.chmod(0o700)
        before = self.snapshot()
        result = self.run_command([sys.executable, self.project / 'scripts/start_agent.py', 'codex'])
        self.assertIn('Cached toolkit update is available', result.stderr)
        self.assertEqual(len(json.loads(result.stdout)['argv']), 1)
        self.assertEqual(self.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
