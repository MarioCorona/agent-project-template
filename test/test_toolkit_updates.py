# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Installed update commands against real local remotes, without model calls."""

from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch
from unittest.mock import Mock

from scripts import toolkit_distribution as distribution
from scripts import toolkit_updates as updates
from scripts.file_transactions import writer_lock
import fakes


class ToolkitUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.source = self.base / 'release repository'
        for name, content in distribution.collect(distribution.ROOT).items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.environment = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', GIT_CONFIG_GLOBAL=os.devnull,
                                GIT_CONFIG_NOSYSTEM='1', AGENTS_MONITOR_DATA_DIR=str(self.base / 'isolated data'))
        self.git('init', '--initial-branch=main')
        self.git('config', 'user.name', 'Toolkit Maintainer')
        self.git('config', 'user.email', 'maintainer@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.git('add', '.')
        self.git('commit', '-m', 'feat(toolkit): prepare fixture release')
        self.git('branch', 'release/v' + distribution.VERSION)
        self.repository = self.source.as_uri()
        self.prefix = self.base / 'custom installation'
        self.bin_dir = self.base / 'separate command directory'
        installed = distribution.install(self.prefix, self.bin_dir, source=self.source,
                                         update_repository=self.repository)
        self.command = installed['command']
        self.snapshot = Path(installed['snapshot'])
        self.initial = installed
        self.preferences = b'{\n  "schema_version": 1, "chat_language": "Spanish", "documentation_language": "French"\n}\n'
        (self.prefix / 'preferences.json').write_bytes(self.preferences)

    def git(self, *arguments):
        return subprocess.run(['git', *arguments], cwd=self.source, env=self.environment,
                              capture_output=True, text=True, check=True, timeout=60).stdout.strip()

    def tool(self, *arguments, expected=0, cwd=None):
        result = subprocess.run([self.command, *map(str, arguments)], cwd=cwd or self.base,
                                env=self.environment, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def latest(self, version='9.2.0', declaration=None):
        path = self.source / 'scripts/toolkit_version.py'
        content = path.read_text(encoding='utf-8')
        old = distribution.release_identity(self.source)['version']
        content = content.replace("VERSION = '" + old + "'", "VERSION = '" + (declaration or version) + "'")
        path.write_text(content, encoding='utf-8')
        with (self.source / 'README.md').open('a', encoding='utf-8') as stream:
            stream.write('\nFixture release ' + version + '.\n')
        self.git('add', '.')
        self.git('commit', '-m', 'feat(toolkit): publish fixture ' + version)
        self.git('branch', 'release/v' + version)
        return self.git('rev-parse', 'HEAD')

    def installation(self):
        return ((self.prefix / 'installation.json').read_bytes(), Path(self.command).read_bytes(),
                (self.prefix / 'preferences.json').read_bytes())

    def test_discovers_stable_releases_by_numeric_version_and_ignores_prereleases(self):
        self.latest('9.2.0')
        self.latest('9.10.0')
        self.git('branch', 'release/v99.0.0-rc.1')
        self.git('branch', 'release/v099.0.0')
        before = self.installation()
        result = json.loads(self.tool('check-updates').stdout)
        self.assertEqual(result['status'], 'update_available')
        self.assertEqual(result['latest']['version'], '9.10.0')
        self.assertEqual(result['repository'], self.repository)
        self.assertEqual(self.installation(), before)

    def test_self_update_preserves_preferences_custom_paths_old_snapshot_and_project_pin(self):
        project = self.base / 'consuming project'
        answers = self.base / 'answers.json'
        answers.write_bytes((distribution.ROOT / 'examples/bootstrap-answers.json').read_bytes())
        self.tool('init', project, '--answers', answers, '--non-interactive')
        (project / 'src/app.py').write_text('print("keep application")\n')
        original = {path.relative_to(project): path.read_bytes() for path in project.rglob('*') if path.is_file()}
        self.tool('check-updates', '--notify-on-start')
        preference = (self.prefix / 'update-preferences.json').read_bytes()
        revision = self.latest()
        result = json.loads(self.tool('self-update', cwd=project).stdout)
        self.assertEqual(result['status'], 'updated')
        self.assertEqual(result['version'], '9.2.0')
        self.assertEqual(result['source_revision'], revision)
        self.assertEqual(result['command'], self.command)
        self.assertEqual((self.prefix / 'preferences.json').read_bytes(), self.preferences)
        self.assertEqual((self.prefix / 'update-preferences.json').read_bytes(), preference)
        self.assertEqual({p.relative_to(project): p.read_bytes() for p in project.rglob('*') if p.is_file()}, original)
        self.assertEqual(distribution.describe(self.snapshot)['content_sha256'], self.initial['content_sha256'])
        self.assertEqual(json.loads(self.tool('--version').stdout)['version'], '9.2.0')
        old = subprocess.run([sys.executable, str(self.snapshot / 'scripts/agents_monitor.py'), '--version'],
                             env=self.environment, capture_output=True, text=True, check=True, timeout=60)
        self.assertEqual(json.loads(old.stdout)['content_sha256'], self.initial['content_sha256'])
        before = self.installation()
        self.assertEqual(json.loads(self.tool('self-update').stdout)['status'], 'up_to_date')
        self.assertEqual(self.installation(), before)

    def test_dry_run_queries_without_downloading_or_writing(self):
        self.latest()
        before = {p.relative_to(self.prefix): p.read_bytes() for p in self.prefix.rglob('*') if p.is_file()}
        result = json.loads(self.tool('self-update', '--dry-run').stdout)
        self.assertEqual(result['status'], 'planned')
        self.assertEqual({p.relative_to(self.prefix): p.read_bytes() for p in self.prefix.rglob('*') if p.is_file()}, before)

    def test_network_failure_retains_active_installation_and_preferences(self):
        before = self.installation()
        missing = (self.base / 'missing.git').as_uri()
        for command in ('check-updates', 'self-update'):
            result = self.tool(command, '--repository', missing, expected=1)
            self.assertIn('unavailable', result.stderr)
            self.assertEqual(self.installation(), before)

    def test_wrong_release_declaration_is_rejected_before_activation(self):
        self.latest(declaration='8.0.0')
        before = self.installation()
        result = self.tool('self-update', expected=1)
        self.assertIn('does not match', result.stderr)
        self.assertEqual(self.installation(), before)

    def test_moved_ref_does_not_activate_a_different_commit(self):
        self.latest()
        before = self.installation()
        advertised = [dict(version='9.2.0', ref='release/v9.2.0', revision='0' * 40)]
        with patch.object(updates, 'releases', return_value=advertised):
            with self.assertRaisesRegex(ValueError, 'changed while downloading'):
                updates.self_update(root=self.snapshot)
        self.assertEqual(self.installation(), before)

    def test_failed_marker_activation_rolls_back_our_launcher_and_allows_retry(self):
        self.latest()
        before = self.installation()
        replace = distribution.replace_file
        def fail_marker(path, *arguments, **keywords):
            if path == self.prefix / 'installation.json':
                raise OSError('Synthetic marker activation failure')
            return replace(path, *arguments, **keywords)
        with patch.object(distribution, 'replace_file', side_effect=fail_marker):
            with self.assertRaisesRegex(OSError, 'activation failure'):
                updates.self_update(root=self.snapshot)
        self.assertEqual(self.installation(), before)
        self.assertEqual(json.loads(self.tool('self-update').stdout)['status'], 'updated')

    def test_old_snapshot_command_uses_active_version_and_never_downgrades(self):
        self.latest()
        self.tool('self-update')
        before = self.installation()
        result = updates.self_update(root=self.snapshot)
        self.assertEqual(result['current_version'], '9.2.0')
        self.assertEqual(result['status'], 'up_to_date')
        with self.assertRaisesRegex(ValueError, 'never downgrades'):
            updates.self_update(release=distribution.VERSION, root=self.snapshot)
        self.assertEqual(self.installation(), before)

    def test_edited_launcher_is_preserved(self):
        self.latest()
        Path(self.command).write_bytes(b'custom launcher\n')
        before = self.installation()
        with self.assertRaisesRegex(ValueError, 'launcher changed'):
            updates.self_update(root=self.snapshot)
        self.assertEqual(self.installation(), before)

    def test_notices_are_disabled_by_default_and_settings_need_no_network(self):
        with patch.object(updates, 'releases', side_effect=AssertionError('Unexpected network')), \
                patch.object(updates.subprocess, 'Popen') as spawn:
            updates.startup_notice(root=self.snapshot)
            self.assertFalse(spawn.called)
        self.assertFalse((self.prefix / 'updates').exists())
        self.assertEqual(json.loads(self.tool('check-updates', '--notify-on-start').stdout)['status'], 'configured')
        self.assertTrue(json.loads((self.prefix / 'update-preferences.json').read_text())['notify_on_start'])
        self.tool('check-updates', '--no-notify-on-start')
        self.assertFalse(json.loads((self.prefix / 'update-preferences.json').read_text())['notify_on_start'])
        self.assertEqual((self.prefix / 'preferences.json').read_bytes(), self.preferences)

    def test_cached_notice_is_offline_and_refresh_only_spawns_a_worker(self):
        self.latest()
        self.tool('check-updates', '--notify-on-start')
        self.tool('check-updates')
        stderr = io.StringIO()
        with patch.object(updates, 'releases', side_effect=AssertionError('Foreground network')), \
                patch.object(updates.subprocess, 'Popen') as spawn, redirect_stderr(stderr):
            updates.startup_notice(root=self.snapshot)
            self.assertFalse(spawn.called)
        self.assertIn('9.2.0 is available', stderr.getvalue())
        cache = self.prefix / 'updates/cache.json'
        record = json.loads(cache.read_text())
        record['checked_at'] = time.time() - updates.INTERVAL - 1
        cache.write_text(json.dumps(record))
        with patch.object(updates, 'releases', side_effect=AssertionError('Foreground network')), \
                patch.object(updates.subprocess, 'Popen') as spawn:
            updates.startup_notice(root=self.snapshot)
        self.assertEqual(spawn.call_count, 1)
        self.assertIn('--refresh-startup-cache', spawn.call_args.args[0])

    def test_worker_is_cross_process_throttled_and_offline_failure_backs_off(self):
        self.tool('check-updates', '--notify-on-start')
        with patch.object(updates, 'releases', side_effect=ValueError('offline')) as query:
            updates.refresh_startup_cache(root=self.snapshot)
            updates.refresh_startup_cache(root=self.snapshot)
        self.assertEqual(query.call_count, 1)
        cache = json.loads((self.prefix / 'updates/cache.json').read_text())
        self.assertEqual(cache['status'], 'unavailable')
        cache['checked_at'] -= updates.INTERVAL + 1
        (self.prefix / 'updates/cache.json').write_text(json.dumps(cache))
        with writer_lock(self.prefix / 'updates/notice.lock'), patch.object(updates, 'releases') as query:
            with self.assertRaisesRegex(ValueError, 'Another toolkit writer'):
                updates.refresh_startup_cache(root=self.snapshot)
        self.assertFalse(query.called)

    def test_installed_worker_populates_cache_and_startup_reads_it(self):
        self.latest()
        self.tool('check-updates', '--notify-on-start')
        worker = subprocess.run([sys.executable, str(self.snapshot / 'scripts/toolkit_updates.py'), '--refresh-startup-cache'],
                                cwd=self.base, env=self.environment, capture_output=True, text=True, timeout=60)
        self.assertEqual(worker.returncode, 0, worker.stderr)
        notice = self.tool('check-updates', '--startup')
        self.assertIn('9.2.0 is available', notice.stderr)
        self.assertEqual(notice.stdout, '')

    def test_malformed_cache_can_be_regenerated(self):
        (self.prefix / 'updates').mkdir()
        (self.prefix / 'updates/cache.json').write_text('broken json')
        result = json.loads(self.tool('check-updates').stdout)
        self.assertEqual(result['status'], 'up_to_date')
        self.assertEqual(json.loads((self.prefix / 'updates/cache.json').read_text())['status'], 'checked')

    def test_password_urls_are_rejected_before_git_runs(self):
        with patch.object(updates, 'git') as git:
            with self.assertRaisesRegex(ValueError, 'without embedded'):
                updates.check_updates(repository='https://user:secret@example.invalid/repo.git', root=self.snapshot)
        self.assertFalse(git.called)

    def test_incompatible_installer_generation_is_rejected(self):
        path = self.source / 'scripts/toolkit_version.py'
        path.write_text(path.read_text().replace('COMPATIBILITY_VERSION = 1', 'COMPATIBILITY_VERSION = 2'))
        self.latest()
        before = self.installation()
        result = self.tool('self-update', expected=1)
        self.assertIn('compatibility generation', result.stderr)
        self.assertEqual(self.installation(), before)

    def test_unsupported_python_syntax_is_rejected_before_activation(self):
        (self.source / 'src/guardian/controller.py').write_text('this is not valid Python !!!\n')
        self.latest()
        before = self.installation()
        result = self.tool('self-update', expected=1)
        self.assertIn('unsupported Python syntax', result.stderr)
        self.assertEqual(self.installation(), before)

    def test_concurrent_installation_change_is_not_overwritten(self):
        self.latest()
        original_git = updates.git
        changed = []
        def concurrent(arguments, *args, **kwargs):
            result = original_git(arguments, *args, **kwargs)
            if arguments[0] == 'clone':
                marker = self.prefix / 'installation.json'
                record = json.loads(marker.read_text())
                record['concurrent_note'] = 'preserve this change'
                marker.write_text(json.dumps(record))
                changed.append(marker.read_bytes())
            return result
        with patch.object(updates, 'git', side_effect=concurrent):
            with self.assertRaisesRegex(ValueError, 'changed during self-update'):
                updates.self_update(root=self.snapshot)
        self.assertEqual((self.prefix / 'installation.json').read_bytes(), changed[0])
        self.assertEqual(json.loads(self.tool('--version').stdout)['version'], distribution.VERSION)

    def test_stale_known_update_survives_an_offline_refresh(self):
        self.latest()
        self.tool('check-updates', '--notify-on-start')
        self.tool('check-updates')
        path = self.prefix / 'updates/cache.json'
        cache = json.loads(path.read_text())
        cache['checked_at'] -= 2 * updates.INTERVAL
        path.write_text(json.dumps(cache))
        with patch.object(updates, 'releases', side_effect=ValueError('offline')):
            updates.refresh_startup_cache(root=self.snapshot)
        captured = io.StringIO()
        with patch.object(updates.subprocess, 'Popen') as spawn, redirect_stderr(captured):
            updates.startup_notice(root=self.snapshot)
        self.assertIn('9.2.0 was found by a previous check', captured.getvalue())
        self.assertFalse(spawn.called)

    def test_timed_out_git_request_stops_its_owned_process_and_closes_pipes(self):
        process = Mock()
        process.stdout, process.stderr = io.BytesIO(), io.BytesIO()
        process.communicate.side_effect = subprocess.TimeoutExpired('git', 0.01)
        compat = Mock()
        compat.popen.return_value = process
        with patch.dict(os.environ, GIT_SSH_COMMAND='custom ssh wrapper', GIT_SSH='custom-ssh', GIT_DIR='project-git'), \
                patch.object(updates, 'compatibility', return_value=compat):
            with self.assertRaisesRegex(ValueError, 'timed out'):
                updates.git(['ls-remote', self.repository], self.base, timeout=0.01)
        compat.stop_tree.assert_called_once_with(process)
        self.assertTrue(process.stdout.closed)
        self.assertTrue(process.stderr.closed)
        environment = compat.popen.call_args.kwargs['env']
        self.assertEqual(environment['GIT_SSH_COMMAND'], 'custom ssh wrapper')
        self.assertEqual(environment['GIT_SSH'], 'custom-ssh')
        self.assertNotIn('GIT_DIR', environment)

    def test_project_git_environment_cannot_redirect_update_revision(self):
        revision = self.latest()
        self.environment['GIT_DIR'] = str(self.base / 'unrelated-project.git')
        self.environment['GIT_WORK_TREE'] = str(self.base / 'unrelated work tree')
        self.tool('self-update')
        self.assertEqual(json.loads(self.tool('--version').stdout)['source_revision'], revision)
