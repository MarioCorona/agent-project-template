# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Existing-code intake, resumable artifacts and native-client handoff without models."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import project_features as features
from scripts.feature_context import ACTIVE, START, END, active_feature, parse_record
from scripts.initialize_project import configuration_text
from scripts.toolkit_distribution import ROOT
from fakes import requires_symlinks


class ProjectFeatureTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.project = self.base / 'existing project'
        self.project.mkdir()
        (self.project / 'app.py').write_text('print("existing")\n')
        self.patch_file = self.base / 'answers.json'
        self.answers = dict(chat_language='Spanish', documentation_language='English',
                            title='Export history', goal='Let the owner download their own history.',
                            acceptance_criteria=['Only the owner can export their visible records.'],
                            scope='One export format; scheduling excluded.', compatibility='Preserve interfaces.',
                            constraints=['No new service.'], verification_checks=['Review authorization cases.'])

    def snapshot(self):
        return {p.relative_to(self.project).as_posix(): p.read_bytes()
                for p in self.project.rglob('*') if p.is_file()}

    def command(self, *args, expected=0, input_text=None):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/agents_monitor.py'), *map(str, args)],
                                cwd=self.base, text=True, capture_output=True, input=input_text,
                                env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), timeout=30)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return json.loads(result.stdout or result.stderr)

    def feature(self, answers=None, expected=0, extra=()):
        args = []
        if answers is not None:
            self.patch_file.write_text(json.dumps(answers))
            args = ['--answers', self.patch_file]
        return self.command('feature', self.project, '--non-interactive', *args, *extra, expected=expected)

    def git(self, *args):
        result = subprocess.run(['git', '-C', str(self.project), *map(str, args)],
                                text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def init_git(self, commit=False):
        self.git('init')
        if commit:
            self.git('add', 'app.py')
            self.git('-c', 'user.name=Fixture Owner', '-c', 'user.email=fixture@example.invalid',
                     'commit', '-m', 'feat(fixture): add existing application')

    def test_uninitialized_intake_preserves_existing_code_and_instructions(self):
        originals = {'AGENTS.md': b'Existing rules\r\n', 'CLAUDE.md': b'Existing Claude rules\n',
                     'README.md': b'Application\n', 'LICENSE': b'Application license\n'}
        for name, body in originals.items():
            (self.project / name).write_bytes(body)
        self.init_git(commit=True)
        (self.project / 'app.py').write_text('print("unfinished user work")\n')
        index = (self.project / '.git/index').read_bytes()
        result = self.feature(expected=2)
        self.assertEqual(result['status'], 'needs_answers')
        self.assertEqual(result['inventory']['baseline'], 'not_run')
        self.assertTrue(result['inventory']['dirty'])
        self.assertEqual((self.project / '.git/index').read_bytes(), index)
        self.assertIn('unfinished user work', (self.project / 'app.py').read_text())
        for name, body in originals.items():
            self.assertEqual((self.project / name).read_bytes(), body)
        self.assertFalse((self.project / 'PROJECT_CONFIG.md').exists())
        self.assertFalse((self.project / '.agents-monitor.json').exists())
        self.assertEqual(active_feature(self.project)['id'], 'feature-001')
        plan = (self.project / result['document']).read_text()
        self.assertIn((ROOT / 'LICENSE').read_text().strip(), plan)
        self.assertIn('- [ ] Read relevant source', plan)
        self.assertEqual(result['model_calls'], result['checks_run'], 0)
        self.assertFalse(result['monitor_started'])
        self.assertEqual(result['project_pin'], 'unchanged')
        ignored = self.git('check-ignore', 'docs/features/feature-001.md', ACTIVE)
        self.assertIn('docs/features/feature-001.md', ignored)
        self.assertNotIn('/app.py', (self.project / '.gitignore').read_text())

    def test_dry_run_leaves_entire_repository_unchanged(self):
        self.init_git(commit=True)
        before = self.snapshot()
        result = self.feature(self.answers, extra=('--dry-run',))
        self.assertEqual(result['status'], 'planned')
        self.assertFalse(result['saved'])
        self.assertEqual(self.snapshot(), before)

    def test_resume_is_idempotent_and_preserves_notes_and_multiple_features(self):
        self.feature(self.answers)
        plan = self.project / 'docs/features/feature-001.md'
        plan.write_bytes(b'Owner preface\r\n' + plan.read_bytes() + b'\nOwner notes with exact bytes\r\n')
        before = self.snapshot()
        result = self.feature()
        self.assertEqual(result['status'], 'draft')
        self.assertEqual(result['questions'], [])
        self.assertEqual(self.snapshot(), before)
        first = plan.read_bytes()
        self.feature({'title': 'Second feature'}, expected=2, extra=('--id', 'second-feature'))
        self.assertEqual(plan.read_bytes(), first)
        self.assertEqual(active_feature(self.project)['id'], 'second-feature')
        self.feature(extra=('--id', 'feature-001'))
        self.assertEqual(active_feature(self.project)['id'], 'feature-001')

    def test_project_preferences_and_pin_remain_unchanged(self):
        config = configuration_text(dict(chat_language='Spanish', documentation_language='French'), '')
        (self.project / 'PROJECT_CONFIG.md').write_text(config)
        pin = b'{"custom": "existing toolkit pin"}\n'
        (self.project / '.agents-monitor.json').write_bytes(pin)
        result = self.feature({'title': 'Feature'}, expected=2)
        self.assertEqual(result['answers']['documentation_language'], 'French')
        self.assertNotIn('chat_language', [q['key'] for q in result['questions']])
        self.assertEqual((self.project / 'PROJECT_CONFIG.md').read_text(), config)
        self.assertEqual((self.project / '.agents-monitor.json').read_bytes(), pin)
        before = self.snapshot()
        error = self.feature({'documentation_language': 'English'}, expected=1)
        self.assertIn('PROJECT_CONFIG.md', error['message'])
        self.assertEqual(self.snapshot(), before)

    def test_interactive_choices_custom_answers_and_deferrals_survive_eof(self):
        result = self.command('feature', self.project, '--interactive', expected=2,
                              input_text='Spanish\nEnglish\n1\nExport history\nOne owner can export\nlater\n1\n2\nPreserve old clients\n2\nNo background jobs; no new service\n')
        self.assertTrue(result['interrupted'])
        self.assertEqual(result['answers']['scope'], 'Limit changes to the accepted feature scope.')
        self.assertEqual(result['answers']['compatibility'], 'Preserve old clients')
        self.assertEqual(result['answers']['constraints'], ['No background jobs', 'no new service'])
        self.assertEqual([q['key'] for q in result['questions']], ['acceptance_criteria', 'verification_checks'])
        resumed = self.feature({'acceptance_criteria': ['Owner receives an export.'], 'verification_checks': ['Run existing checks.']})
        self.assertEqual(resumed['status'], 'draft')
        self.assertEqual(resumed['answers']['title'], 'Export history')

    def test_invalid_interactive_value_is_retried_without_losing_progress(self):
        result = self.command('feature', self.project, '--interactive', expected=2,
                              input_text='yes\nSpanish\nEnglish\n\nValid title\n')
        self.assertTrue(result['interrupted'])
        self.assertEqual(result['answers']['title'], 'Valid title')
        self.assertEqual(result['answers']['chat_language'], 'Spanish')

    def test_refresh_keeps_answers_and_notes_and_replaces_observations(self):
        self.feature(self.answers)
        plan = self.project / 'docs/features/feature-001.md'
        plan.write_text(plan.read_text() + '\nKeep review evidence: initial baseline pending.\n')
        (self.project / 'package.json').write_text(json.dumps({'scripts': {'test': 'exit 42'}}))
        stale = self.feature()
        self.assertEqual(stale['inventory']['manifests'], [])
        refreshed = self.feature(extra=('--refresh',))
        self.assertIn('package.json', refreshed['inventory']['manifests'])
        self.assertEqual(refreshed['answers'], self.answers)
        self.assertIn('Keep review evidence', plan.read_text())

    def test_survey_discovers_candidates_without_running_them_or_reading_ignored_data(self):
        self.init_git()
        (self.project / '.gitignore').write_text('private/\n')
        private = self.project / 'private'
        private.mkdir()
        (private / 'package.json').write_text('{"scripts":{"test":"SECRET"}}')
        (self.project / 'package.json').write_text(json.dumps({'scripts': {'test': 'touch OWNED', 'start': 'run-server'}}))
        result = self.feature(expected=2)
        self.assertEqual(result['inventory']['revision'], None)
        self.assertEqual(result['inventory']['manifests'], ['package.json'])
        self.assertEqual(result['inventory']['verification_candidates'],
                         [dict(source='package.json', script='test', command='touch OWNED', confirmed=False)])
        self.assertFalse((self.project / 'OWNED').exists())

    def test_filesystem_survey_skips_dependency_and_runtime_directories(self):
        for directory in ('node_modules', '.agent-runtime', 'target'):
            folder = self.project / directory
            folder.mkdir()
            (folder / 'package.json').write_text('{}')
        result = self.feature(expected=2, extra=('--dry-run',))
        self.assertEqual(result['inventory']['file_count'], 1)
        self.assertFalse((self.project / 'docs').exists())

    def test_invalid_answer_files_fail_before_any_write(self):
        for value in ({'commit_policy': 'yes'}, {'acceptance_criteria': []}, {'goal': ''},
                      {'constraints': [1]}, {'title': START}, {'chat_language': 'yes'}):
            with self.subTest(value=value):
                before = self.snapshot()
                self.feature(value, expected=1)
                self.assertEqual(self.snapshot(), before)
        self.patch_file.write_text('{"title":"one","title":"two"}')
        self.command('feature', self.project, '--answers', self.patch_file, expected=1)
        self.assertFalse((self.project / 'docs').exists())

    def test_existing_unmanaged_plan_and_corrupt_pointer_are_never_overwritten(self):
        path = self.project / 'docs/features/feature-001.md'
        path.parent.mkdir(parents=True)
        path.write_text('Owner-created plan\n')
        before = self.snapshot()
        self.feature(expected=1)
        self.assertEqual(self.snapshot(), before)
        path.unlink()
        pointer = self.project / ACTIVE
        pointer.parent.mkdir(parents=True)
        pointer.write_text('{"schema_version":1,"id":"../../escape"}')
        before = self.snapshot()
        self.feature(expected=1)
        self.assertEqual(self.snapshot(), before)

    def test_damaged_managed_block_fails_without_replacement(self):
        self.feature(self.answers)
        path = self.project / 'docs/features/feature-001.md'
        path.write_text(path.read_text().replace('"schema_version": 1', '"schema_version": true'))
        before = self.snapshot()
        self.feature(expected=1)
        self.assertEqual(self.snapshot(), before)

    def test_fences_round_trip_without_escaping_the_managed_data(self):
        self.answers['goal'] = 'Display ```json\n{"some":"data"}\n``` and <tag> in the UI.'
        self.feature(self.answers)
        value = active_feature(self.project)
        self.assertEqual(value['answers']['goal'], self.answers['goal'])
        text = (self.project / value['path']).read_text()
        self.assertEqual(text.count(START), 1)
        self.assertEqual(text.count(END), 1)
        self.assertEqual(parse_record(text, value['id'])['answers'], self.answers)

    @requires_symlinks
    def test_symlinked_plan_directory_and_inputs_are_not_followed(self):
        outside = self.base / 'outside'
        outside.mkdir()
        (self.project / 'docs').symlink_to(outside, target_is_directory=True)
        before = self.snapshot()
        self.feature(self.answers, expected=1)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(self.snapshot(), before)

    def test_concurrent_plan_edit_survives_and_does_not_trigger_question_retry(self):
        self.feature(self.answers)
        plan = self.project / 'docs/features/feature-001.md'
        real_replace = features.replace_file
        def concurrent(path, content, previous=None):
            if path == plan:
                path.write_text(path.read_text() + '\nConcurrent owner notes.\n')
            return real_replace(path, content, previous)
        self.patch_file.write_text('{"title":"Updated title"}')
        with patch.object(features, 'replace_file', side_effect=concurrent):
            with self.assertRaisesRegex(ValueError, 'changed'):
                features.feature(self.project, answers_file=self.patch_file)
        self.assertIn('Concurrent owner notes.', plan.read_text())
        self.assertEqual(active_feature(self.project)['answers']['title'], self.answers['title'])

    def test_invalid_ids_missing_directories_and_toolkit_targets_are_rejected(self):
        before = self.snapshot()
        for identifier in ('../escape', 'UPPER', 'a--b', 'a' * 65):
            self.feature(expected=1, extra=('--id', identifier))
        self.command('feature', self.base / 'absent', '--non-interactive', expected=1)
        self.command('feature', ROOT, '--non-interactive', expected=1)
        self.assertEqual(self.snapshot(), before)

    def test_linked_git_worktree_preserves_index_and_records_its_commit(self):
        self.init_git(commit=True)
        linked = self.base / 'linked worktree'
        self.git('worktree', 'add', '-b', 'feature-fixture', linked)
        result = self.command('feature', linked, '--non-interactive', '--dry-run', expected=2)
        self.assertEqual(result['inventory']['revision'], self.git('rev-parse', 'HEAD').strip())
        self.assertTrue(result['inventory']['git'])
        self.assertFalse((linked / 'docs').exists())

    def test_git_environment_isolation_and_fsmonitor_hook_are_respected(self):
        self.init_git(commit=True)
        self.git('config', 'core.fsmonitor', 'a-hook-that-must-not-run')
        with patch.dict(os.environ, GIT_DIR=str(self.base / 'unrelated git'),
                        GIT_WORK_TREE=str(self.base / 'unrelated worktree'),
                        GIT_INDEX_FILE=str(self.base / 'unrelated index')):
            result = features.survey(self.project)
        self.assertEqual(result['revision'], self.git('rev-parse', 'HEAD').strip())
        self.assertFalse((self.base / 'unrelated index').exists())

    def test_repository_timeout_is_structured_and_preserves_project(self):
        before = self.snapshot()
        with patch.object(features.subprocess, 'run', side_effect=subprocess.TimeoutExpired(['git'], 12)):
            with self.assertRaisesRegex(ValueError, 'timed out'):
                features.feature(self.project)
        self.assertEqual(self.snapshot(), before)

    def test_windows_editor_crlf_plan_resumes_and_preserves_owner_notes(self):
        self.feature(self.answers)
        path = self.project / 'docs/features/feature-001.md'
        path.write_bytes(path.read_bytes().replace(b'\n', b'\r\n') + b'\r\nOwner review notes.\r\n')
        result = self.feature({'title': 'Reviewed title'})
        self.assertEqual(result['answers']['title'], 'Reviewed title')
        self.assertTrue(path.read_bytes().endswith(b'\r\nOwner review notes.\r\n'))
        self.assertEqual(active_feature(self.project)['answers']['goal'], self.answers['goal'])


if __name__ == '__main__':
    unittest.main()
