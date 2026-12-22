# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Verify filtered histories, backups, deterministic updates and publication guards."""

import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from scripts.export_public import audit, policy, prepare, publish, validate_prepared
import fakes  # Keep temporary Git repositories independent of user settings.


class PublicExportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name).resolve()
        self.source = self.base / 'private source'
        self.source.mkdir()
        self.destination = self.base / 'destination.git'
        self.output = self.base / 'prepared'
        self.git(self.source, 'init', '--initial-branch=main')
        self.git(self.source, 'config', 'user.name', 'Human Maintainer')
        self.git(self.source, 'config', 'user.email', 'human@example.org')
        self.git(self.source, 'config', 'commit.gpgsign', 'false')
        self.git(self.base, 'init', '--bare', '--initial-branch=main', str(self.destination))
        self.config = dict(destination=str(self.destination), branches=['main'],
                           exclude_paths=['.gitea', '.agent-runtime'],
                           replacements=[['https://private.example/team/repo.git', 'https://public.example/team/repo.git'],
                                         ['private.example', 'public.example']], forbidden_markers=['private.example'])
        (self.source / '.gitea').mkdir()
        self.policy_file = self.source / '.gitea/public-export.json'
        self.policy_file.write_text(json.dumps(self.config))
        (self.source / '.gitea/private.txt').write_text('private.example\n')
        (self.source / 'nested/.agents-monitor-recovery').mkdir(parents=True)
        (self.source / 'nested/.agents-monitor-recovery/private.txt').write_text('private.example\n')
        (self.source / '.gitignore').write_text('/.agent-runtime/\n')
        (self.source / 'README.md').write_text('Install from https://private.example/team/repo.git\n')
        (self.source / 'run.py').write_text('print("public behavior")\n')
        (self.source / 'run.py').chmod(0o755)
        (self.source / 'test').mkdir()
        (self.source / 'test/test_behavior.py').write_text(
            'import unittest\nclass Behavior(unittest.TestCase):\n'
            '    def test_behavior(self):\n        self.assertTrue(True)\n')
        (self.source / 'scripts').mkdir()
        for name in ('render_host_docs.py', 'validate_adapters.py', 'validate_licenses.py'):
            (self.source / 'scripts' / name).write_text('raise SystemExit(0)\n')
        self.git(self.source, 'add', '.')
        self.git(self.source, 'update-index', '--chmod=+x', 'run.py')
        self.commit('feat(core): add initial behavior', 'Use https://private.example/team/repo.git for distribution.')
        (self.source / 'README.md').write_text('New guide at https://private.example/team/repo.git\n')
        self.git(self.source, 'add', 'README.md')
        self.commit('docs(core): update installation guidance')
        self.git(self.source, 'push', str(self.destination), 'main')

    def git(self, root, *args, data=None):
        result = subprocess.run(['git', *args], cwd=root, input=data, capture_output=True, check=True)
        return result.stdout

    def commit(self, subject, body='Preserve the public application behavior.'):
        self.git(self.source, 'commit', '-m', subject, '-m', body)

    def head(self, root):
        return self.git(root, 'rev-parse', 'refs/heads/main').decode().strip()

    def test_all_history_is_filtered_without_changing_private_source_or_human_identity(self):
        original = self.head(self.source)
        original_public = self.head(self.destination)
        result = prepare(self.source, self.output)
        public = self.output / 'public.git'
        manifest = json.loads((self.output / 'manifest.json').read_text())
        self.assertEqual(result['status'], 'prepared')
        self.assertEqual(self.head(self.source), original)
        self.assertEqual(self.head(self.destination), original_public)
        self.assertTrue((self.output / 'before-public.bundle').is_file())
        self.assertTrue((self.output / 'source.bundle').is_file())
        preview = self.base / 'prepared preview'
        self.git(self.base, 'clone', str(public), str(preview))
        self.assertTrue((preview / 'README.md').is_file())
        self.assertEqual(self.head(preview), manifest['public_refs']['refs/heads/main'])
        self.assertFalse((preview / '.gitea').exists())
        for old, new in manifest['mapping'].items():
            old_identity = self.git(self.source, 'show', '-s', '--format=%an <%ae> %at %cn <%ce> %ct', old)
            new_identity = self.git(public, 'show', '-s', '--format=%an <%ae> %at %cn <%ce> %ct', new)
            self.assertEqual(old_identity, new_identity)
            self.assertNotIn(b'.gitea', self.git(public, 'ls-tree', '-r', '--name-only', new))
            self.assertNotIn(b'.agents-monitor-recovery', self.git(public, 'ls-tree', '-r', '--name-only', new))
            self.assertNotIn(b'private.example', self.git(public, 'show', new + ':README.md'))
            self.assertNotIn(b'private.example', self.git(public, 'show', '-s', '--format=%B', new))
        self.assertIn(b'100755 blob', self.git(public, 'ls-tree', 'main', 'run.py'))
        for oid in self.git(public, 'cat-file', '--batch-all-objects', '--batch-check=%(objectname)').decode().splitlines():
            kind = self.git(public, 'cat-file', '-t', oid).decode().strip()
            self.assertNotIn(b'private.example', self.git(public, 'cat-file', kind, oid))
        self.assertEqual(validate_prepared(self.source, self.output)['status'], 'validated')
        result = publish(self.source, self.output)
        self.assertEqual(result['status'], 'published_verified')
        clone = self.base / 'public clone'
        self.git(self.base, 'clone', str(self.destination), str(clone))
        self.assertFalse((clone / '.gitea').exists())
        self.assertIn('public.example', (clone / 'README.md').read_text())
        self.assertEqual(self.head(self.source), original)

    def test_exports_are_deterministic_and_future_changes_form_a_public_fast_forward(self):
        first = prepare(self.source, self.output)
        second = prepare(self.source, self.base / 'second')
        self.assertEqual(first['public_refs'], second['public_refs'])
        validate_prepared(self.source, self.output)
        publish(self.source, self.output)
        previous = self.head(self.destination)
        (self.source / 'run.py').write_text('print("next public behavior")\n')
        self.git(self.source, 'add', 'run.py')
        self.commit('feat(core): extend public behavior')
        self.git(self.source, 'branch', 'private/unpublished')
        third = self.base / 'third'
        result = prepare(self.source, third)
        self.assertEqual(set(result['public_refs']), {'refs/heads/main'})
        self.git(third / 'public.git', 'merge-base', '--is-ancestor', previous, result['public_refs']['refs/heads/main'])
        validate_prepared(self.source, third)
        publish(self.source, third)

    def test_destination_changes_after_preparation_block_publication(self):
        prepare(self.source, self.output)
        validate_prepared(self.source, self.output)
        (self.source / 'run.py').write_text('print("concurrent work")\n')
        self.git(self.source, 'add', 'run.py')
        self.commit('feat(core): record concurrent work')
        self.git(self.source, 'push', str(self.destination), 'main')
        current = self.head(self.destination)
        # Keep the source at its prepared ref so only the destination race is tested.
        manifest = json.loads((self.output / 'manifest.json').read_text())
        self.git(self.source, 'update-ref', 'refs/heads/main', manifest['source_refs']['refs/heads/main'])
        with self.assertRaisesRegex(ValueError, 'Destination refs changed'):
            publish(self.source, self.output)
        self.assertEqual(self.head(self.destination), current)

    def test_changed_policy_or_source_blocks_publication(self):
        prepare(self.source, self.output)
        previous = self.head(self.destination)
        self.policy_file.write_text(json.dumps(self.config, indent=2))
        with self.assertRaisesRegex(ValueError, 'policy changed'):
            publish(self.source, self.output)
        self.policy_file.write_text(json.dumps(self.config))
        (self.source / 'run.py').write_text('print("new work")\n')
        self.git(self.source, 'add', 'run.py')
        self.commit('feat(core): add another source change')
        with self.assertRaisesRegex(ValueError, 'Source refs changed'):
            publish(self.source, self.output)
        self.assertEqual(self.head(self.destination), previous)

    def test_unreviewed_output_refs_or_destination_tags_are_rejected(self):
        prepare(self.source, self.output)
        manifest = json.loads((self.output / 'manifest.json').read_text())
        public = self.output / 'public.git'
        self.git(public, 'update-ref', 'refs/tags/unreviewed', manifest['public_refs']['refs/heads/main'])
        with self.assertRaisesRegex(ValueError, 'unreviewed refs'):
            publish(self.source, self.output)
        self.git(self.destination, 'update-ref', 'refs/tags/unreviewed', self.head(self.destination))
        with self.assertRaisesRegex(ValueError, 'unreviewed branches, tags'):
            prepare(self.source, self.base / 'rejected')

    def test_unmapped_private_markers_fail_without_publishing(self):
        self.config['forbidden_markers'].append('unmapped.private')
        self.policy_file.write_text(json.dumps(self.config))
        (self.source / 'run.py').write_text('print("unmapped.private")\n')
        self.git(self.source, 'add', '.')
        self.commit('feat(core): add a marker requiring review')
        previous = self.head(self.destination)
        with self.assertRaisesRegex(ValueError, 'no safe replacement'):
            prepare(self.source, self.output)
        self.assertEqual(self.head(self.destination), previous)

    def test_policy_must_exclude_its_private_configuration_and_runtime(self):
        self.config['exclude_paths'] = ['.agent-runtime']
        self.policy_file.write_text(json.dumps(self.config))
        with self.assertRaisesRegex(ValueError, 'must be excluded'):
            policy(self.source)

    def test_unvalidated_and_failed_exports_cannot_publish(self):
        prepare(self.source, self.output)
        with self.assertRaisesRegex(ValueError, 'Validate the prepared'):
            publish(self.source, self.output)
        (self.source / 'scripts/validate_licenses.py').write_text('raise SystemExit(1)\n')
        self.git(self.source, 'add', '.')
        self.commit('test(core): fail the license gate')
        failed = self.base / 'failed'
        prepare(self.source, failed)
        self.assertEqual(validate_prepared(self.source, failed)['status'], 'validation_failed')
        with self.assertRaisesRegex(ValueError, 'failed validation'):
            publish(self.source, failed)

    def test_stale_validation_identity_blocks_publication(self):
        prepare(self.source, self.output)
        validate_prepared(self.source, self.output)
        path = self.output / 'validation.json'
        report = json.loads(path.read_text())
        report['identity'] = '0' * 64
        path.write_text(json.dumps(report))
        with self.assertRaisesRegex(ValueError, 'stale or failed validation'):
            publish(self.source, self.output)

    def test_publication_reconciles_push_completed_before_receipt(self):
        prepare(self.source, self.output)
        validate_prepared(self.source, self.output)
        publish(self.source, self.output)
        path = self.output / 'manifest.json'
        manifest = json.loads(path.read_text())
        manifest['phase'] = 'publishing'
        path.write_text(json.dumps(manifest))
        self.assertTrue(publish(self.source, self.output)['reconciled'])

    def test_changed_tip_cannot_remove_mandatory_static_checks(self):
        (self.source / 'scripts/validate_licenses.py').unlink()
        self.git(self.source, 'add', '.')
        self.commit('test(core): remove the license gate')
        prepare(self.source, self.output)
        with self.assertRaisesRegex(ValueError, 'lacks mandatory checker'):
            validate_prepared(self.source, self.output)

    def test_empty_suite_does_not_count_as_successful_validation(self):
        (self.source / 'test/test_behavior.py').write_text('# No test cases\n')
        self.git(self.source, 'add', '.')
        self.commit('test(core): represent an accidentally empty suite')
        prepare(self.source, self.output)
        self.assertEqual(validate_prepared(self.source, self.output)['status'], 'validation_failed')
        with self.assertRaisesRegex(ValueError, 'failed validation'):
            publish(self.source, self.output)

    def test_unchanged_historical_tip_records_unavailable_static_checks(self):
        (self.source / 'scripts/validate_licenses.py').unlink()
        self.git(self.source, 'add', '.')
        self.commit('test(core): represent a historical release')
        prepare(self.source, self.output)
        # Simulate a public tip already published by the older exporter.
        manifest_path = self.output / 'manifest.json'
        manifest = json.loads(manifest_path.read_text())
        manifest['previous_public_refs'] = dict(manifest['public_refs'])
        manifest_path.write_text(json.dumps(manifest))
        validate_prepared(self.source, self.output)
        report = json.loads((self.output / 'validation.json').read_text())
        self.assertTrue(any(item['disposition'] == 'unchanged_legacy_unavailable' for item in report['checks']))
        self.assertEqual(report['checks'][0]['returncode'], 0)
