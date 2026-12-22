# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Mechanical preservation, shared gates, and real temporary Git remote checks."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch

from src.guardian import Controller, Policy, SupervisionError
from src.guardian.checkpoint import Checkpoints, START, END, atomic_write
from src.guardian.monitor import Monitor
from src.guardian.quota import QuotaRegistry
from src.guardian.launcher import Launcher
from src.guardian.routing import RuntimeRouter
from fakes import fake_executable, process_alive, requires_symlinks

ROOT = Path(__file__).resolve().parents[1]


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / 'project'
        self.root.mkdir()
        self.remote = self.base / 'remote.git'
        self.git('init', '--initial-branch=main')
        self.git('config', 'user.name', 'Synthetic Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        subprocess.run(['git', 'init', '--bare', '--initial-branch=main', str(self.remote)], check=True, capture_output=True)
        self.git('remote', 'add', 'origin', str(self.remote))
        for name in ('AGENTS.md', 'CLAUDE.md', 'PROJECT_CONFIG.md', 'docs/agents/README.md', 'docs/agents/runtime-policy.md', 'docs/agents/lld-auditor.md', 'docs/documentation-rules.md', 'src/work.py', 'src/unrelated.py'):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('Existing project instructions or synthetic source.\n')
        (self.root / '.gitignore').write_text('.agent-runtime/\n')
        self.git('add', '.')
        self.git('commit', '-m', 'test: initialize synthetic project')
        self.controller = Controller(self.root / '.agent-runtime/guardian/state.sqlite', self.root,
            Policy(**json.loads((ROOT / 'examples/guardian/policy.json').read_text())))
        self.addCleanup(self.controller.close)
        self.checkpoints = Checkpoints(self.controller)
        self.policy = json.loads((ROOT / 'examples/guardian/monitor-policy.json').read_text())
        self.settings = dict(v=1, registry=str(self.base / 'account.sqlite'), account_scope='synthetic-account',
            provider='external', policy=self.policy, auto_checkpoint=True, drain_seconds=0,
            git=dict(commit=True, push=True, remote='origin', branch='main'))
        self.monitor = Monitor(self.controller)
        self.monitor.configure(self.settings)
        self.record = dict(v=1, task='Implement the assigned parser', phase='Implementation incomplete',
            unfinished='Boundary handling and required tests remain incomplete.', next_action='Add the missing boundary check, then run the required tests.',
            validation='NOT RUN: required parser tests.', owned_paths=['src/work.py'])
        self.checkpoints.save_work(self.record)

    def git(self, *args, check=True):
        return subprocess.run(['git', *args], cwd=self.root, check=check, capture_output=True, text=True)

    def sample(self, sequence=1, used=20):
        return dict(v=1, sequence=sequence, exhausted=False, windows=[dict(bucket='codex', duration_minutes=10080,
            resets_at=int(time.time()) + 604800, used_percent=used)])

    def observe(self, sequence=1, used=20):
        registry = self.monitor.registry()
        try:
            return registry.observe(self.sample(sequence, used))
        finally:
            registry.close()

    def test_checkpoint_preserves_both_entry_points_and_verifies_remote(self):
        original = (self.root / 'AGENTS.md').read_text()
        (self.root / 'src/work.py').write_text('Incomplete owned implementation\n')
        (self.root / 'src/unrelated.py').write_text('Unrelated user changes\n')
        result = self.checkpoints.preserve({'stage': 'CHECKPOINT', 'reason': 'synthetic quota'})
        self.assertEqual(result['phase'], 'PUSHED', result)
        self.assertTrue(result['push_verified'])
        self.assertTrue((self.root / 'AGENTS.md').read_text().startswith(original))
        for name in ('AGENTS.md', 'CLAUDE.md'):
            content = (self.root / name).read_text()
            self.assertIn(result['checkpoint_id'], content)
            self.assertIn(self.record['next_action'], content)
            self.assertEqual(content.count(START), 1)
        committed = self.git('show', 'HEAD:src/unrelated.py').stdout
        self.assertNotIn('Unrelated user changes', committed)
        remote = self.git('ls-remote', 'origin', 'refs/heads/main').stdout.split()[0]
        self.assertEqual(remote, result['commit'])
        self.assertNotIn('.agent-runtime', self.git('ls-tree', '-r', '--name-only', 'HEAD').stdout)
        again = self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        self.assertEqual(again['commit'], result['commit'])
        self.assertEqual((self.root / 'AGENTS.md').read_text().count(START), 1)

    def test_failed_push_retains_commit_and_retries_without_another_commit(self):
        self.git('remote', 'set-url', 'origin', str(self.base / 'missing.git'))
        result = self.checkpoints.preserve({'stage': 'EMERGENCY'})
        self.assertEqual(result['phase'], 'COMMITTED')
        self.assertFalse(result['push_verified'])
        self.assertIsNotNone(result['error'])
        saved = result['commit']
        self.git('remote', 'set-url', 'origin', str(self.remote))
        retried = self.checkpoints.preserve({'stage': 'EMERGENCY'})
        self.assertEqual(retried['phase'], 'PUSHED', retried)
        self.assertEqual(saved, retried['commit'])

    def test_ignored_instruction_bridges_stay_local_while_work_and_resume_are_pushed(self):
        self.git('rm', '--cached', 'AGENTS.md', 'CLAUDE.md')
        with (self.root / '.gitignore').open('a') as stream:
            stream.write('/AGENTS.md\n/CLAUDE.md\n')
        self.git('add', '.gitignore')
        self.git('commit', '-m', 'test: keep toolkit instructions local')
        (self.root / 'src/work.py').write_text('Preserve my changes\n')
        result = self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        self.assertEqual(result['phase'], 'PUSHED', result)
        tracked = self.git('ls-tree', '-r', '--name-only', 'HEAD').stdout.splitlines()
        self.assertNotIn('AGENTS.md', tracked)
        self.assertNotIn('CLAUDE.md', tracked)
        self.assertIn('docs/operations/guardian/RESUME.md', tracked)
        self.assertEqual(self.git('show', 'HEAD:src/work.py').stdout, 'Preserve my changes\n')
        self.assertIn(result['checkpoint_id'], (self.root / 'AGENTS.md').read_text())

    def test_ignored_owned_work_blocks_commit_without_force_adding(self):
        (self.root / 'src/new.py').write_text('Untracked owned work\n')
        with (self.root / '.gitignore').open('a') as stream:
            stream.write('/src/new.py\n')
        self.record['owned_paths'].append('src/new.py')
        self.checkpoints.save_work(self.record)
        before = self.git('rev-parse', 'HEAD').stdout
        result = self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        self.assertEqual(result['phase'], 'FILES_SAVED', result)
        self.assertIn('ignored', result['error'])
        self.assertEqual(self.git('rev-parse', 'HEAD').stdout, before)
        self.assertEqual(self.git('diff', '--cached', '--name-only').stdout, '')

    def test_automatic_push_failure_does_not_retry_each_monitor_tick(self):
        self.git('remote', 'set-url', 'origin', str(self.base / 'missing.git'))
        self.observe(used=95)
        first = self.monitor.checkpoint_if_safe()
        self.assertEqual(first['phase'], 'COMMITTED')
        self.assertIsNotNone(first['error'])
        self.git('remote', 'set-url', 'origin', str(self.remote))
        with patch.object(self.monitor.checkpoints, 'preserve', side_effect=AssertionError('Automatic retry is forbidden')):
            again = self.monitor.checkpoint_if_safe()
        self.assertEqual(first, again)

    def test_cli_observation_drives_saved_state_and_verified_push(self):
        sample = self.base / 'observation.json'
        sample.write_text(json.dumps(self.sample(used=95)))
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(self.root),
            'observe-quota', '--input', str(sample), '--fresh'], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = json.loads(result.stdout)
        self.assertEqual(result['checkpoint']['phase'], 'PUSHED', result)
        self.assertTrue(result['checkpoint']['push_verified'])
        self.assertFalse(Monitor(self.controller).status()['admission'])

    def test_project_policy_is_optional_and_validated_in_saved_preferences(self):
        from scripts.initialize_project import validate_answers
        validate_answers({'guardian_monitor': self.policy})
        with self.assertRaises(ValueError):
            validate_answers({'guardian_monitor': {'v': 999}})

    def test_existing_staged_work_is_preserved_and_blocks_checkpoint_commit(self):
        (self.root / 'src/unrelated.py').write_text('Staged user work')
        self.git('add', 'src/unrelated.py')
        staged = self.git('diff', '--cached').stdout
        head = self.git('rev-parse', 'HEAD').stdout
        result = self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        self.assertEqual(result['phase'], 'FILES_SAVED')
        self.assertIn('staged changes', result['error'])
        self.assertEqual(staged, self.git('diff', '--cached').stdout)
        self.assertEqual(head, self.git('rev-parse', 'HEAD').stdout)
        self.assertTrue((self.root / 'docs/operations/guardian/RESUME.md').is_file())

    def test_git_authority_and_branch_are_enforced(self):
        self.settings['git']['branch'] = 'different-branch'
        self.monitor.configure(self.settings)
        result = self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        self.assertEqual(result['phase'], 'FILES_SAVED')
        self.assertIn('branch', result['error'])

    def test_file_only_checkpoint_without_git_authority(self):
        self.settings['git'].update(commit=False, push=False)
        self.monitor.configure(self.settings)
        head = self.git('rev-parse', 'HEAD').stdout
        result = self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        self.assertEqual(result['phase'], 'FILES_SAVED')
        self.assertIsNone(result['commit'])
        self.assertEqual(head, self.git('rev-parse', 'HEAD').stdout)

    def test_partial_multi_file_write_can_be_reconciled(self):
        writes = 0
        def interrupted(path, content):
            nonlocal writes
            if path.name == 'CLAUDE.md' and writes == 0:
                writes += 1
                raise OSError('Synthetic interrupted write')
            return atomic_write(path, content)
        with patch('src.guardian.checkpoint.atomic_write', side_effect=interrupted):
            partial = self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        self.assertEqual(partial['phase'], 'PREPARED')
        result = self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        self.assertEqual(result['phase'], 'PUSHED', result)
        self.assertEqual(partial['checkpoint_id'], result['checkpoint_id'])

    def test_recovery_never_overwrites_a_new_user_edit(self):
        def interrupted(path, content):
            if path.name == 'CLAUDE.md':
                raise OSError('Synthetic interrupted write')
            return atomic_write(path, content)
        with patch('src.guardian.checkpoint.atomic_write', side_effect=interrupted):
            self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        (self.root / 'AGENTS.md').write_text('New user instructions after interruption\n')
        result = self.checkpoints.preserve({'stage': 'CHECKPOINT'})
        self.assertIn('changed during recovery', result['error'])
        self.assertEqual((self.root / 'AGENTS.md').read_text(), 'New user instructions after interruption\n')

    def test_malformed_instruction_blocks_are_not_overwritten(self):
        (self.root / 'CLAUDE.md').write_text(START + '\nmissing end marker')
        with self.assertRaisesRegex(SupervisionError, 'Malformed'):
            self.checkpoints.preserve({'stage': 'CHECKPOINT'})

    @requires_symlinks
    def test_symlinked_instruction_files_are_not_overwritten(self):
        (self.root / 'CLAUDE.md').unlink()
        (self.root / 'CLAUDE.md').symlink_to(self.root / 'AGENTS.md')
        with self.assertRaisesRegex(SupervisionError, 'symlink'):
            self.checkpoints.preserve({'stage': 'CHECKPOINT'})

    def test_fallback_handoff_does_not_invent_semantic_progress(self):
        self.controller.db.execute("DELETE FROM metadata WHERE key='resume_record'")
        self.settings['git'].update(commit=False, push=False)
        self.monitor.configure(self.settings)
        result = self.checkpoints.preserve({'stage': 'EMERGENCY'})
        text = (self.root / 'AGENTS.md').read_text()
        self.assertIn('No coordinator semantic handoff', text)
        self.assertIn('Unknown; no passing checks inferred', text)
        self.assertEqual(result['model_calls'], 0)

    def test_quota_and_context_gates_are_independent(self):
        self.observe()
        self.assertTrue(self.monitor.status()['admission'])
        result = self.monitor.context('conversation-1', 1, 8)
        self.assertEqual(result['stage'], 'EMERGENCY')
        self.assertEqual(result['quota']['stage'], 'NORMAL')
        self.assertFalse(result['admission'])
        self.assertEqual(self.monitor.context('conversation-1', 1, 90)['status'], 'ignored')
        self.monitor.context('conversation-2', 1, 90)
        self.assertFalse(self.monitor.status()['admission'])
        self.assertTrue(self.monitor.resume_context('conversation-2')['admission'])

    def test_project_reconciliation_is_required_after_telemetry_recovers(self):
        self.observe()
        self.checkpoints.set_meta('checkpoint_requested', {'reason': 'stale telemetry'})
        self.assertFalse(self.monitor.status()['admission'])
        with self.assertRaises(SupervisionError):
            self.monitor.resume_project(False)
        self.assertTrue(self.monitor.resume_project(True)['admission'])

    def test_missing_registry_is_not_silently_recreated_or_admitted(self):
        self.observe()
        Path(self.settings['registry']).unlink()
        status = self.monitor.status()
        self.assertFalse(status['admission'])
        self.assertTrue(status['stop_active'])
        self.assertEqual(status['quota']['reason'], 'quota_registry_unavailable')
        self.assertFalse(Path(self.settings['registry']).exists())

    def test_low_quota_blocks_reservations_without_resetting_counters(self):
        self.observe(used=95)
        assignment = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())
        with self.assertRaisesRegex(SupervisionError, 'admission'):
            self.controller.register(assignment)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM work').fetchone()[0], 0)

    def test_codex_quota_binding_cannot_protect_an_unrelated_claude_plan(self):
        self.settings['provider'] = 'codex'
        self.monitor.configure(self.settings)
        self.observe()
        router = RuntimeRouter(self.controller)
        routing = json.loads((ROOT / 'examples/guardian/routing.json').read_text())
        routing['profiles']['standard']['provider'] = 'claude'
        router.configure(routing)
        assignment = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())
        with self.assertRaisesRegex(SupervisionError, 'provider'):
            router.reserve(assignment)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM work').fetchone()[0], 0)

    def test_active_fake_model_is_stopped_then_state_is_saved(self):
        self.settings['git'].update(commit=False, push=False)
        self.monitor.configure(self.settings)
        self.observe()
        router = RuntimeRouter(self.controller)
        router.configure(json.loads((ROOT / 'examples/guardian/routing.json').read_text()))
        assignment = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())
        router.reserve(assignment)
        executable = fake_executable(self.base / 'fake-codex', 'import time\ntime.sleep(10)\n')
        errors = []
        def drain_quota():
            try:
                time.sleep(0.2)
                registry = QuotaRegistry(self.settings['registry'], self.settings['account_scope'], self.policy)
                try:
                    registry.observe(self.sample(2, 95))
                finally:
                    registry.close()
            except BaseException as error:
                errors.append(error)
        thread = threading.Thread(target=drain_quota)
        thread.start()
        started = time.monotonic()
        result = Launcher(self.controller, ROOT).execute(assignment['run_id'], 'Synthetic waiting operation', executable)
        thread.join(timeout=2)
        self.assertFalse(errors, errors)
        self.assertLess(time.monotonic() - started, 4)
        self.assertEqual(result['state'], 'INTERRUPTED')
        self.assertEqual(result['reason'], 'quota_or_context_checkpoint')
        self.assertEqual(result['checkpoint']['phase'], 'FILES_SAVED')
        self.assertEqual(self.controller.run(assignment['run_id'])['accepted'], 0)
        self.assertIn(self.record['next_action'], (self.root / 'CLAUDE.md').read_text())
        self.assertFalse(process_alive(result['pid']))


if __name__ == '__main__':
    unittest.main()
