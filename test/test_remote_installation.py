# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Exercise a standalone one-command download/install through real Git and shells."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts.toolkit_distribution import DEFAULT_REPOSITORY, REPOSITORIES, ROOT, RELEASE_REF, bootstrap_command, collect, describe, repository_sources, source_repository
import fakes  # Establish hermetic Git configuration for these subprocess fixtures.


class RemoteInstallationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.source = self.base / 'source repository'
        for relative, content in collect(ROOT).items():
            path = self.source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.git('init', '--initial-branch=main', str(self.source), cwd=self.base)
        self.git('add', '.')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'Toolkit fixture')
        self.revision = self.git('rev-parse', 'HEAD').strip()
        self.git('branch', RELEASE_REF)
        self.repository = self.source.as_uri()
        self.prefix = self.base / 'installed toolkit'
        self.bin = self.base / 'command bin'
        self.downloads = self.base / 'downloads'
        self.downloads.mkdir()
        self.env = dict(os.environ, TMPDIR=str(self.downloads), TEMP=str(self.downloads),
                        TMP=str(self.downloads), PYTHONDONTWRITEBYTECODE='1')
        self.shell = 'powershell' if os.name == 'nt' else 'posix'

    def git(self, *args, cwd=None):
        result = subprocess.run(['git', *args], cwd=cwd or self.source,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def command(self, **options):
        values = dict(repository=self.repository, prefix=str(self.prefix), bin_dir=str(self.bin), shell=self.shell,
                      chat_language='English', documentation_language='English', non_interactive=True)
        values.update(options)
        return bootstrap_command(**values)

    def execute(self, command, expected=0):
        if os.name == 'nt':
            host = shutil.which('pwsh') or shutil.which('powershell')
            if host is None or shutil.which('py') is None:
                self.skipTest('PowerShell and the Windows Python launcher are required')
            args = [host, '-NoProfile', '-NonInteractive', '-Command', command]
        else:
            args = ['/bin/sh', '-c', command]
        result = subprocess.run(args, cwd=self.base, env=self.env,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def test_one_command_clones_installs_and_leaves_no_download_directory(self):
        result = self.execute(self.command())
        installed = json.loads(result.stdout)
        self.assertEqual(installed['status'], 'installed')
        self.assertEqual(installed['source_revision'], self.revision)
        self.assertEqual(installed['model_calls'], 0)
        self.assertFalse(installed['monitor_started'])
        self.assertEqual(installed['language_preferences'], {'chat_language': 'English', 'documentation_language': 'English'})
        self.assertEqual(list(self.downloads.iterdir()), [])
        self.source.rename(self.base / 'source-moved')
        check = subprocess.run([installed['command'], '--version'], cwd=self.base,
                               capture_output=True, text=True, timeout=10)
        self.assertEqual(check.returncode, 0, check.stderr)
        self.assertEqual(json.loads(check.stdout)['content_sha256'], installed['content_sha256'])

    def test_printing_command_performs_no_download_or_install(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/install.py'), '--print-command',
            '--repository', self.repository, '--prefix', str(self.prefix), '--bin-dir', str(self.bin),
            '--shell', self.shell, '--chat-language', 'English', '--documentation-language', 'English',
            '--non-interactive'], env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), self.command())
        self.assertFalse(self.prefix.exists())
        self.assertFalse(self.bin.exists())
        self.assertEqual(list(self.downloads.iterdir()), [])

    def test_default_download_and_documented_commands_use_the_public_https_domain(self):
        url = 'https://github.com/MarioCorona/agent-project-template.git'
        self.assertEqual(DEFAULT_REPOSITORY, url)
        for shell in ('posix', 'powershell', 'cmd'):
            command = bootstrap_command(shell=shell)
            self.assertIn(url, command)
            self.assertNotIn('.nord', command)
            self.assertIn(command, (ROOT / 'docs/installation.md').read_text())
        self.assertIn(bootstrap_command(), (ROOT / 'README.md').read_text())

    def test_command_generator_detects_public_origin_without_exposing_credentials(self):
        cases = (
            ('git@github.com:MarioCorona/agent-project-template.git', 'github'),
            ('https://example-user:example-secret@github.com/MarioCorona/agent-project-template.git', 'github'),
            ('ssh://git@forge.example/team/toolkit.git', 'github'),
            ('git@private.example:private/project.git', 'github'),
            ('https://github.com/another-user/unrelated.git', 'github'),
        )
        for origin, host in cases:
            with self.subTest(origin=origin):
                self.git('config', 'remote.origin.url', origin)
                result = subprocess.run([sys.executable, str(self.source / 'scripts/install.py'), '--print-command'],
                                        capture_output=True, text=True, env=self.env, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(REPOSITORIES[host], result.stdout)
                self.assertNotIn('example-secret', result.stdout)
                self.assertNotIn('private.example', result.stdout)
                self.assertEqual(source_repository(self.source), REPOSITORIES[host])
        self.assertFalse(self.prefix.exists())

    def test_source_host_survives_installation_without_checkout_metadata(self):
        self.git('config', 'remote.origin.url', REPOSITORIES['github'])
        result = subprocess.run([sys.executable, str(self.source / 'scripts/install.py'),
                                 '--prefix', str(self.prefix), '--bin-dir', str(self.bin),
                                 '--chat-language', 'English', '--documentation-language', 'English', '--non-interactive'],
                                capture_output=True, text=True, env=self.env, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        installed = json.loads(result.stdout)
        snapshot = Path(installed['snapshot'])
        self.assertFalse((snapshot / '.git').exists())
        self.assertEqual(describe(snapshot)['source_repository'], REPOSITORIES['github'])
        result = subprocess.run([sys.executable, str(snapshot / 'scripts/install.py'), '--print-command'],
                                capture_output=True, text=True, env=self.env, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(REPOSITORIES['github'], result.stdout)
        github_digest = describe(self.source)['content_sha256']
        self.git('config', 'remote.origin.url', 'git@forge.example:team/toolkit.git')
        self.assertEqual(describe(self.source)['content_sha256'], github_digest)
        marker = snapshot / 'TOOLKIT.json'
        old_record = json.loads(marker.read_text())
        old_record.pop('source_repository')
        marker.write_text(json.dumps(old_record))
        self.assertEqual(source_repository(snapshot), DEFAULT_REPOSITORY)

    def test_explicit_host_overrides_origin_and_rejects_conflicting_arguments(self):
        private = self.source / '.gitea/distribution.json'
        private.parent.mkdir()
        private.write_text(json.dumps({'gitea': 'https://forge.example/team/toolkit.git'}))
        self.git('config', 'remote.origin.url', REPOSITORIES['github'])
        args = [sys.executable, str(self.source / 'scripts/install.py')]
        result = subprocess.run(args + ['--print-command', '--host', 'gitea'], capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('https://forge.example/team/toolkit.git', result.stdout)
        for extra in (['--host', 'github'], ['--print-command', '--host', 'github', '--repository', self.repository]):
            result = subprocess.run(args + extra, capture_output=True, text=True, env=self.env)
            self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.prefix.exists())

    def test_generated_host_views_match_commands_and_preserve_relative_links(self):
        from scripts.render_host_docs import render
        import re
        views = render(ROOT)
        for relative, content in views.items():
            self.assertEqual((ROOT / relative).read_bytes(), content.encode('utf-8'), relative)
            for target in re.findall(r'\]\(([^)]+)\)', content):
                if not target.startswith(('https://', 'http://', 'mailto:', '#')):
                    self.assertTrue((ROOT / relative).parent.joinpath(target.split('#')[0]).exists(), (relative, target))
        for shell in ('posix', 'powershell', 'cmd'):
            command = bootstrap_command(repository=REPOSITORIES['github'], shell=shell)
            self.assertIn(command, views['docs/installation-github.md'])
        self.assertIn(bootstrap_command(repository=REPOSITORIES['github']), views['.github/README.md'])
        sources = repository_sources(ROOT)
        if 'gitea' in sources:
            self.assertIn(bootstrap_command(repository=sources['gitea']), views['.gitea/README.md'])
            self.assertIn('.gitea/installation.md', views)
        else:
            self.assertNotIn('.gitea/README.md', views)
        self.assertIn('../docs/installation-github.md', views['.github/README.md'])

    def test_private_source_alias_is_explicit_and_survives_private_installation(self):
        private = self.source / '.gitea/distribution.json'
        private.parent.mkdir()
        private.write_text(json.dumps({'gitea': 'https://forge.example/team/toolkit.git'}))
        self.git('config', 'remote.origin.url', 'git@forge.example:team/toolkit.git')
        self.assertEqual(source_repository(self.source), 'https://forge.example/team/toolkit.git')
        result = subprocess.run([sys.executable, str(self.source / 'scripts/install.py'),
                                 '--prefix', str(self.prefix), '--bin-dir', str(self.bin),
                                 '--chat-language', 'English', '--documentation-language', 'English', '--non-interactive'],
                                capture_output=True, text=True, env=self.env, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        snapshot = Path(json.loads(result.stdout)['snapshot'])
        self.assertFalse((snapshot / '.gitea').exists())
        self.assertEqual(repository_sources(snapshot)['gitea'], 'https://forge.example/team/toolkit.git')
        self.assertEqual(source_repository(snapshot), 'https://forge.example/team/toolkit.git')

    def test_branch_or_tag_is_honored_and_revision_is_recorded(self):
        self.git('tag', 'stable')
        with (self.source / 'README.md').open('a') as output:
            output.write('\nNew main-only content.\n')
        self.git('add', 'README.md')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-m', 'Next release')
        installed = json.loads(self.execute(self.command(ref='stable')).stdout)
        self.assertEqual(installed['source_revision'], self.revision)
        self.assertNotIn('New main-only content.', (Path(installed['snapshot']) / 'README.md').read_text())

    def test_dry_run_downloads_but_creates_no_persistent_installation(self):
        installed = json.loads(self.execute(self.command(dry_run=True)).stdout)
        self.assertEqual(installed['status'], 'planned')
        self.assertFalse(self.prefix.exists())
        self.assertFalse(self.bin.exists())
        self.assertEqual(list(self.downloads.iterdir()), [])

    def test_unattended_bootstrap_requires_language_choices_before_installing(self):
        result = self.execute(self.command(chat_language=None, documentation_language=None), expected=1)
        self.assertEqual(json.loads(result.stdout)['status'], 'needs_answers')
        self.assertFalse(self.prefix.exists())
        self.assertFalse(self.bin.exists())
        self.assertEqual(list(self.downloads.iterdir()), [])

    def test_failed_download_never_calls_installer_and_cleans_temporary_directory(self):
        self.prefix.mkdir()
        sentinel = self.prefix / 'existing.txt'
        sentinel.write_text('Existing installation data.')
        self.execute(self.command(repository=(self.base / 'missing').as_uri()), expected=1)
        self.assertEqual(sentinel.read_text(), 'Existing installation data.')
        self.assertEqual(list(self.prefix.iterdir()), [sentinel])
        self.assertFalse(self.bin.exists())
        self.assertEqual(list(self.downloads.iterdir()), [])

    def test_failed_install_preserves_existing_user_command_and_cleans_download(self):
        self.bin.mkdir()
        launcher = self.bin / ('agents-monitor.cmd' if os.name == 'nt' else 'agents-monitor')
        launcher.write_text('Unrelated user command.')
        self.execute(self.command(), expected=1)
        self.assertEqual(launcher.read_text(), 'Unrelated user command.')
        self.assertFalse(self.prefix.exists())
        self.assertEqual(list(self.downloads.iterdir()), [])

    @unittest.skipIf(os.name == 'nt', 'These filename characters are not supported on Windows')
    def test_shell_metacharacters_in_paths_are_literal_data(self):
        self.prefix = self.base / 'literal $(touch unintended) `touch other` \' " $name'
        installed = json.loads(self.execute(self.command()).stdout)
        self.assertEqual(Path(installed['prefix']), self.prefix)
        self.assertFalse((self.base / 'unintended').exists())
        self.assertFalse((self.base / 'other').exists())

    @unittest.skipIf(os.name == 'nt', 'These filename characters are not supported on Windows')
    def test_powershell_payload_preserves_quoted_paths_without_native_double_quotes(self):
        self.prefix = self.base / 'literal ` $name \' "'
        command = self.command(shell='powershell')
        self.assertTrue(command.startswith('py -3 -c "') and command.endswith('"'))
        encoded = command[len('py -3 -c "'):-1]
        self.assertNotIn('"', encoded)
        program = encoded.replace('`$', '$').replace('``', '`')
        result = subprocess.run([sys.executable, '-c', program], cwd=self.base, env=self.env,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(json.loads(result.stdout)['prefix']), self.prefix)

    def test_invalid_bootstrap_inputs_are_rejected_without_installation(self):
        for options in ({'repository': '-option'}, {'ref': '-branch'}, {'ref': ''},
                        {'repository': 'bad\nurl'}, {'prefix': 'bad\rpath'}, {'shell': 'unknown'}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.command(**options)
        self.assertFalse(self.prefix.exists())
        self.assertFalse(self.bin.exists())

    def test_cmd_bootstrap_preserves_paths_and_installs_with_python(self):
        self.prefix = self.base / 'literal %PATH% !name! ^ & (toolkit)'
        command = self.command(shell='cmd')
        self.assertTrue(command.startswith('python -c "') and command.endswith('"'))
        program = command[len('python -c "'):-1]
        for character in '\"%!^':
            self.assertNotIn(character, program)
        if os.name == 'nt':
            host = subprocess.list2cmdline([os.environ.get('COMSPEC', 'cmd.exe')])
            args = host + ' /d /v:on /s /c "' + command + '"'
        else:
            # Linux can validate the exact Python payload, but cannot run cmd.exe.
            args = [sys.executable, '-c', program]
        result = subprocess.run(args, cwd=self.base, env=self.env,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        installed = json.loads(result.stdout)
        self.assertEqual(Path(installed['prefix']), self.prefix)
        self.assertEqual(installed['source_revision'], self.revision)
        self.assertEqual(list(self.downloads.iterdir()), [])

    def test_remote_flags_require_print_command(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/install.py'), '--repository', self.repository],
                                env=self.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 1)
        self.assertIn('require --print-command', result.stderr)


if __name__ == '__main__':
    unittest.main()
