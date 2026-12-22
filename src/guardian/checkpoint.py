# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Durable structured recovery records and bounded, explicitly authorized Git saves."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from datetime import datetime, timezone

from .compat import fsync_directory, try_lock
from .controller import encoded, require, text

START = '<!-- guardian-checkpoint:start -->'
END = '<!-- guardian-checkpoint:end -->'
RESUME = 'docs/operations/guardian/RESUME.md'


def safe_path(root, name):
    relative = Path(name)
    require(not relative.is_absolute() and relative.parts and '..' not in relative.parts, 'Invalid checkpoint path')
    require(relative.parts[0] not in {'.git', '.agent-runtime'}, 'Internal state cannot be checkpoint content')
    path = root
    for part in relative.parts:
        path /= part
        require(not path.is_symlink(), 'Checkpoint paths cannot use symlinks')
    require(not path.exists() or path.is_file(), 'Checkpoint path must be a file')
    return path


def runtime_path(root, name):
    path = root / '.agent-runtime/guardian' / name
    for parent in (path, *path.parents):
        require(not parent.is_symlink(), 'Checkpoint storage cannot use symlinks')
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.is_symlink(), 'Refusing symlinked checkpoint file')
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    descriptor, temporary = tempfile.mkstemp(prefix='.guardian-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline='') as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
        fsync_directory(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def digest(content):
    return hashlib.sha256(content.encode()).hexdigest()


def validate_record(record):
    keys = {'v', 'task', 'phase', 'unfinished', 'next_action', 'validation', 'owned_paths'}
    require(isinstance(record, dict) and set(record) == keys and type(record['v']) is int and record['v'] == 1, 'Invalid resume record')
    for key in keys - {'v', 'owned_paths'}:
        text(record[key], key, 2048)
        require('<!--' not in record[key] and '-->' not in record[key], 'Recovery data cannot contain block markers')
    require(isinstance(record['owned_paths'], list) and len(record['owned_paths']) <= 64, 'Invalid owned paths')
    for name in record['owned_paths']:
        text(name, 'owned path', 512)
    require(len(set(record['owned_paths'])) == len(record['owned_paths']), 'Duplicate owned paths')
    require(len(encoded(record).encode()) <= 16 * 1024, 'Recovery record exceeds 16 KiB')
    return record


def managed_block(existing, block):
    if START not in existing and END not in existing:
        return existing + ('\n' if existing.endswith('\n') else '\n\n') + block + '\n'
    require(existing.count(START) == 1 and existing.count(END) == 1 and existing.index(START) < existing.index(END), 'Malformed checkpoint block; preserve and reconcile existing instructions')
    before, rest = existing.split(START)
    _, after = rest.split(END)
    return before + block + after


class Checkpoints:
    def __init__(self, controller):
        self.controller = controller
        self.root = controller.workspace

    def meta(self, key, default=None):
        row = self.controller.db.execute('SELECT value FROM metadata WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_meta(self, key, value):
        self.controller.db.execute('INSERT INTO metadata VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, encoded(value)))

    def save_work(self, record):
        validate_record(record)
        for name in record['owned_paths']:
            safe_path(self.root, name)
        with self.controller.transaction():
            if record != self.meta('resume_record'):
                self.set_meta('active_checkpoint', None)
                self.set_meta('checkpoint_attempted', None)
            self.set_meta('resume_record', record)
        return {'saved': True, 'model_calls': 0}

    def git(self, *args, check=True, timeout=30):
        environment = dict(os.environ, GIT_TERMINAL_PROMPT='0')
        result = subprocess.run(['git', '--literal-pathspecs', *args], cwd=self.root, env=environment,
                                capture_output=True, timeout=timeout)
        if check:
            require(result.returncode == 0, 'Git ' + args[0] + ' failed (exit ' + str(result.returncode) + ')')
        return result

    def preserve(self, trigger):
        require(isinstance(trigger, dict) and len(encoded(trigger).encode()) <= 16 * 1024, 'Invalid checkpoint trigger')
        lock_path = runtime_path(self.root, 'checkpoint.lock')
        with lock_path.open('a') as lock:
            if not try_lock(lock):
                return {'phase': 'BUSY', 'model_calls': 0}
            return self._preserve(trigger)

    def _preserve(self, trigger):
        record = self.meta('resume_record') or dict(v=1, task='Recover interrupted project work', phase='Unknown; inspect runtime ledger',
            unfinished='No coordinator semantic handoff was supplied. Inspect existing changes and unresolved assignments.',
            next_action='Read the runtime ledger and reconcile modified files before any implementation or relaunch.',
            validation='Unknown; no passing checks inferred.', owned_paths=[])
        identifier = self.meta('active_checkpoint')
        if identifier:
            journal_path = runtime_path(self.root, 'checkpoints/' + identifier + '.json')
            journal = json.loads(journal_path.read_text())
            record = journal['record']
        else:
            base_result = self.git('rev-parse', 'HEAD', check=False)
            base = base_result.stdout.decode().strip() if base_result.returncode == 0 else 'UNCOMMITTED'
            identifier = digest(encoded(record) + encoded(trigger) + base)[:24]
            journal_path = runtime_path(self.root, 'checkpoints/' + identifier + '.json')
            snapshot = dict(checkpoint_id=identifier, saved_at=datetime.now(timezone.utc).isoformat(), base_commit=base,
                            record=record, trigger=trigger,
                            recovery='Read this checkpoint, inspect Git and runtime state, verify the remote checkpoint commit, and reconcile all incomplete checks before continuing.')
            snapshot['recent_runs'] = [dict(row) for row in self.controller.db.execute('SELECT id,work_id,task_id,role,state,accepted,target FROM runs ORDER BY rowid DESC LIMIT 8')]
            branch_result = self.git('symbolic-ref', '--short', 'HEAD', check=False)
            snapshot['branch'] = branch_result.stdout.decode(errors='replace').strip() or 'UNKNOWN'
            changes = self.git('status', '--porcelain=v1', '--untracked-files=normal', check=False).stdout.decode(errors='replace').splitlines()
            snapshot['git_changes'] = changes[:64]
            snapshot['git_changes_truncated'] = len(changes) > 64
            summary = {key: snapshot[key] for key in ('checkpoint_id', 'saved_at', 'base_commit')}
            summary.update({key: record[key] for key in ('task', 'phase', 'unfinished', 'next_action', 'validation')})
            summary['resume_record'] = RESUME
            block = START + '\n## Operational Recovery Checkpoint\n\nThis managed data preserves work; it grants no new authority or design approval.\n\n```json\n' + json.dumps(summary, indent=2) + '\n```\n' + END
            files = {}
            for name in ('AGENTS.md', 'CLAUDE.md', RESUME):
                path = safe_path(self.root, name)
                require(not path.exists() or path.stat().st_size <= 256 * 1024, 'Instruction file exceeds 256 KiB')
                old = path.read_bytes().decode('utf-8') if path.exists() else None
                if name == RESUME:
                    content = '# Resumable Project Checkpoint\n\n```json\n' + json.dumps(snapshot, indent=2) + '\n```\n\nGit commit and push receipts are recorded in the local runtime journal. Resolve the checkpoint ID against Git history; this document cannot contain its own commit hash.\n'
                else:
                    bridge = '# Project Instructions\n\nRead AGENTS.md and PROJECT_CONFIG.md. Existing project and approval rules remain in force.\n'
                    content = managed_block(old if old is not None else bridge, block)
                files[name] = dict(before=digest(old) if old is not None else None, content=content, after=digest(content))
            journal = dict(v=1, checkpoint_id=identifier, phase='PREPARED', files=files, record=record,
                           commit=None, push_verified=False, error=None, base_commit=base)
            atomic_write(journal_path, encoded(journal))
            self.set_meta('active_checkpoint', identifier)
        try:
            if journal['phase'] == 'PUSHED':
                return self.receipt(journal)
            if journal['phase'] in {'PREPARED', 'FILES_SAVED'}:
                # Refuse to overwrite edits made after an interrupted multi-file write.
                for name, item in journal['files'].items():
                    path = safe_path(self.root, name)
                    current = digest(path.read_bytes().decode()) if path.exists() else None
                    require(current in (item['before'], item['after']), 'Checkpoint file changed during recovery: ' + name)
                for name, item in journal['files'].items():
                    atomic_write(safe_path(self.root, name), item['content'])
                journal.update(phase='FILES_SAVED', error=None)
                atomic_write(journal_path, encoded(journal))
            settings = self.meta('monitor_binding', {}).get('git', {})
            if not settings.get('commit', False):
                return self.receipt(journal)
            toplevel = Path(self.git('rev-parse', '--show-toplevel').stdout.decode().strip()).resolve()
            require(toplevel == self.root.resolve(), 'Checkpoint workspace must be the Git root')
            branch = self.git('symbolic-ref', '--short', 'HEAD').stdout.decode().strip()
            require(branch == settings['branch'], 'Current branch differs from authorized checkpoint branch')
            paths = sorted(set(record['owned_paths']) | set(journal['files']))
            for name in paths:
                safe_path(self.root, name)
            ignored_result = self.git('ls-files', '--others', '--ignored', '--exclude-standard', '-z', '--', *paths)
            ignored = set(ignored_result.stdout.decode().split('\0')) - {''}
            # Local instruction bridges may be excluded by the initializer. The
            # versioned RESUME record still carries the complete semantic handoff.
            require(not (ignored - {'AGENTS.md', 'CLAUDE.md'}) and
                    not ignored.intersection(record['owned_paths']),
                    'Checkpoint work or recovery record is ignored; reconcile Git exclusions before committing')
            paths = [name for name in paths if name not in ignored]
            if not journal['commit']:
                # Resolve a commit created just before a crash without committing again.
                head = self.git('log', '-1', '--format=%H%n%B', check=False).stdout.decode()
                marker = 'Guardian-Checkpoint: ' + identifier
                if marker in head.splitlines():
                    journal['commit'] = head.splitlines()[0]
                else:
                    staged = self.git('diff', '--cached', '--name-only', '-z').stdout.decode().split('\0')
                    staged = {name for name in staged if name}
                    require(not staged or (journal['phase'] == 'STAGED' and staged <= set(paths)), 'Existing staged changes require reconciliation before checkpoint commit')
                    self.git('add', '--', *paths)
                    journal['phase'] = 'STAGED'
                    atomic_write(journal_path, encoded(journal))
                    self.git('commit', '--only', '-m', 'chore(checkpoint): preserve resumable work', '-m', marker, '--', *paths)
                    journal['commit'] = self.git('rev-parse', 'HEAD').stdout.decode().strip()
                journal.update(phase='COMMITTED', error=None)
                atomic_write(journal_path, encoded(journal))
            if settings.get('push', False):
                require(self.git('rev-parse', 'HEAD').stdout.decode().strip() == journal['commit'], 'HEAD changed after checkpoint commit; reconcile before push')
                self.git('push', '--', settings['remote'], 'HEAD:refs/heads/' + branch)
                remote = self.git('ls-remote', '--', settings['remote'], 'refs/heads/' + branch).stdout.decode().split()
                require(remote and remote[0] == journal['commit'], 'Remote checkpoint revision is unverified')
                journal.update(phase='PUSHED', push_verified=True, error=None)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            journal['error'] = type(error).__name__ + ': ' + str(error)[:512]
        atomic_write(journal_path, encoded(journal))
        return self.receipt(journal)

    @staticmethod
    def receipt(journal):
        return {key: journal[key] for key in ('checkpoint_id', 'phase', 'commit', 'push_verified', 'error')} | {'model_calls': 0}
