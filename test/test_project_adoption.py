# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Installed CLI enrollment of manual tooling with opaque project-owned policy."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import project_update
from scripts.project_configuration import START, END
from scripts.toolkit_distribution import ROOT, collect, install


class ProjectAdoptionTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.project = self.base / 'legacy project'
        self.project.mkdir()
        self.answers = dict(native_tools=['codex', 'claude'], runtime_profile='inherit',
                            measurement_policy='Preserve the exact project policy.',
                            custom_authority={'allowance': 17, 'approved': False})
        self.config = ('Project-owned notes.\r\n' + START + '\r\n```json\r\n' +
                       json.dumps(dict(schema_version=1, answers=self.answers)) + '\r\n```\r\n' + END + '\r\n').encode()
        (self.project / 'PROJECT_CONFIG.md').write_bytes(self.config)
        (self.project / 'AGENTS.md').write_bytes(b'Project-owned instructions.\n')
        (self.project / 'CLAUDE.md').write_bytes(b'Project-owned bridge.\n')
        (self.project / 'README.md').write_bytes(b'Application README.\n')
        (self.project / 'docs/design').mkdir(parents=True)
        (self.project / 'docs/design/HLD.md').write_bytes(b'Approved project design.\n')
        self.environment = dict(os.environ, AGENTS_MONITOR_DATA_DIR=str(self.base / 'installed'),
                                PYTHONDONTWRITEBYTECODE='1')
        self.installed = install(self.base / 'installed', self.base / 'bin')

    def cli(self, *arguments, expected=0):
        result = subprocess.run([self.installed['command'], *map(str, arguments)],
                                capture_output=True, text=True, env=self.environment, timeout=30)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return json.loads(result.stdout or result.stderr)

    def snapshot(self):
        return {str(path.relative_to(self.project)): path.read_bytes()
                for path in self.project.rglob('*') if path.is_file()}

    def test_dry_run_reports_custom_keys_and_writes_nothing(self):
        before = self.snapshot()
        result = self.cli('adopt', self.project, '--dry-run')
        self.assertEqual(result['status'], 'planned')
        self.assertEqual(result['preserved_custom_keys'], ['custom_authority', 'measurement_policy'])
        self.assertIsNone(result['from_toolkit'])
        self.assertEqual(self.snapshot(), before)

    def test_enrollment_preserves_configuration_and_project_documents_then_update_is_noop(self):
        before = self.snapshot()
        result = self.cli('adopt', self.project)
        self.assertEqual(result['status'], 'adopted')
        for name, body in before.items():
            self.assertEqual((self.project / name).read_bytes(), body)
        record = json.loads((self.project / '.agents-monitor.json').read_text())
        self.assertEqual(record['mode'], 'adopted')
        self.assertEqual(record['schema_version'], 2)
        self.assertNotIn('AGENTS.md', record['generated_files'])
        self.assertNotIn('docs/design/HLD.md', record['generated_files'])
        self.assertTrue((self.project / '.codex/agents/code-reviewer.toml').is_file())
        self.assertEqual(self.cli('update', self.project)['status'], 'up_to_date')
        self.assertEqual(self.cli('status', self.project)['status'], 'observed')
        self.assertEqual((self.project / 'PROJECT_CONFIG.md').read_bytes(), self.config)

    def test_preserved_custom_role_is_not_mislabeled_as_upstream_baseline(self):
        path = self.project / 'docs/agents/tester.md'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'Customized tester instructions.\n')
        self.cli('adopt', self.project)
        record = json.loads((self.project / '.agents-monitor.json').read_text())
        self.assertNotEqual(record['generated_files']['docs/agents/tester.md'],
                            hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(self.cli('update', self.project)['status'], 'up_to_date')
        self.assertEqual(path.read_bytes(), b'Customized tester instructions.\n')

    def test_changed_upstream_and_local_role_require_reconciliation(self):
        self.cli('adopt', self.project)
        path = self.project / 'docs/agents/tester.md'
        path.write_bytes(b'Local change.\n')
        before = self.snapshot()
        original = project_update.bootstrap.render_shared_files
        def revised(answers):
            files = original(answers)
            files['docs/agents/tester.md'] += '\nUpstream behavior change.\n'
            return files
        with patch.object(project_update.bootstrap, 'render_shared_files', side_effect=revised):
            result = project_update.update(self.project)
        self.assertEqual(result['status'], 'needs_reconciliation')
        self.assertIn('docs/agents/tester.md', result['conflicts'])
        self.assertEqual(self.snapshot(), before)

    def test_invalid_preserved_adapter_stops_before_any_write(self):
        path = self.project / '.codex/agents/tester.toml'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'invalid TOML [\n')
        before = self.snapshot()
        result = self.cli('adopt', self.project, expected=2)
        self.assertEqual(result['status'], 'needs_reconciliation')
        self.assertEqual(self.snapshot(), before)

    def test_missing_runtime_choice_is_reported_without_inventing_settings(self):
        config = self.config.replace(b'"runtime_profile": "inherit"', b'"runtime_profile": null')
        (self.project / 'PROJECT_CONFIG.md').write_bytes(config)
        before = self.snapshot()
        result = self.cli('adopt', self.project, expected=2)
        self.assertEqual([q['key'] for q in result['questions']], ['runtime_profile'])
        self.assertEqual(self.snapshot(), before)

    def test_adopt_cannot_replace_an_existing_record(self):
        self.cli('adopt', self.project)
        before = self.snapshot()
        result = self.cli('adopt', self.project, expected=1)
        self.assertIn('already has a toolkit record', result['message'])
        self.assertEqual(self.snapshot(), before)

    def test_later_installed_snapshot_updates_shared_files_only(self):
        self.cli('adopt', self.project)
        old_pin = (self.project / '.agents-monitor.json').read_bytes()
        source = self.base / 'next download'
        for name, body in collect(ROOT).items():
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        changed = source / 'agents/tester.md'
        changed.write_bytes(changed.read_bytes() + b'\nNew upstream test ownership guidance.\n')
        installed = install(self.base / 'installed', self.base / 'bin', source=source)
        self.assertNotEqual(installed['content_sha256'], self.installed['content_sha256'])
        self.assertEqual((self.project / '.agents-monitor.json').read_bytes(), old_pin)
        result = self.cli('update', self.project)
        self.assertEqual(result['status'], 'updated')
        self.assertEqual((self.project / 'docs/agents/tester.md').read_bytes(), changed.read_bytes())
        self.assertEqual((self.project / 'AGENTS.md').read_bytes(), b'Project-owned instructions.\n')
        self.assertEqual((self.project / 'docs/design/HLD.md').read_bytes(), b'Approved project design.\n')
        self.assertEqual((self.project / 'PROJECT_CONFIG.md').read_bytes(), self.config)
        self.assertEqual(self.cli('update', self.project)['status'], 'up_to_date')

    def test_interrupted_enrollment_leaves_no_false_record_and_can_resume(self):
        original = project_update.replace_file
        def interrupted(path, *args, **kwargs):
            if path.name == '.agents-monitor.json':
                raise OSError('Synthetic interruption before enrollment publication')
            return original(path, *args, **kwargs)
        with patch.object(project_update, 'replace_file', side_effect=interrupted):
            result = project_update.update(self.project, adopt=True)
        self.assertEqual(result['status'], 'needs_reconciliation')
        self.assertFalse((self.project / '.agents-monitor.json').exists())
        self.assertEqual((self.project / 'PROJECT_CONFIG.md').read_bytes(), self.config)
        self.assertEqual(self.cli('adopt', self.project)['status'], 'adopted')

    def test_retired_provider_adapter_requires_reconciliation(self):
        self.cli('adopt', self.project)
        (self.project / 'PROJECT_CONFIG.md').write_bytes(
            self.config.replace(b'["codex", "claude"]', b'["codex"]'))
        before = self.snapshot()
        result = self.cli('update', self.project, expected=2)
        self.assertIn('.claude/agents/code-reviewer.md', result['conflicts'])
        self.assertEqual(self.snapshot(), before)

    def test_adopted_mode_cannot_be_smuggled_into_a_legacy_schema1_record(self):
        self.cli('adopt', self.project)
        path = self.project / '.agents-monitor.json'
        record = json.loads(path.read_text())
        record['schema_version'] = 1
        path.write_text(json.dumps(record), encoding='utf-8')
        before = self.snapshot()
        result = self.cli('update', self.project, expected=1)
        self.assertIn('Invalid existing project toolkit record', result['message'])
        self.assertEqual(self.snapshot(), before)

    def test_provider_selection_typo_is_reported_without_defaulting_tools(self):
        (self.project / 'PROJECT_CONFIG.md').write_bytes(
            self.config.replace(b'"native_tools"', b'"native_tool"'))
        before = self.snapshot()
        result = self.cli('adopt', self.project, expected=2)
        self.assertEqual([q['key'] for q in result['questions']], ['native_tools'])
        self.assertEqual(self.snapshot(), before)

    def test_manual_handoffs_still_require_existing_project_instructions(self):
        (self.project / 'PROJECT_CONFIG.md').write_bytes(
            self.config.replace(b'["codex", "claude"]', b'[]'))
        (self.project / 'AGENTS.md').unlink()
        before = self.snapshot()
        result = self.cli('adopt', self.project, expected=1)
        self.assertIn('requires existing AGENTS.md', result['message'])
        self.assertEqual(self.snapshot(), before)

    def test_symlinked_generated_destination_is_rejected_without_writes(self):
        path = self.project / 'docs/agents'
        elsewhere = self.base / 'elsewhere'
        elsewhere.mkdir()
        try:
            path.symlink_to(elsewhere, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest('Symlinks unavailable')
        result = self.cli('adopt', self.project, expected=1)
        self.assertIn('symlink', result['message'].lower())
        self.assertEqual(list(elsewhere.iterdir()), [])
        self.assertFalse((self.project / '.agents-monitor.json').exists())
