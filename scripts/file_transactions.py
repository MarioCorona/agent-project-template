# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Recoverable replacement with cooperative locking and no-clobber publication."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import uuid

RECOVERY = '.agents-monitor-recovery'


@contextmanager
def writer_lock(path):
    """Kernel-owned locks release on process exit; lock files must not be deleted."""
    with path.open('a+b') as stream:
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError('Another toolkit writer holds the lock: ' + str(path)) from error
        try:
            # Windows byte locks also prohibit reads by another handle. Acquire
            # the lock before initializing its byte; locking beyond EOF is valid.
            if os.fstat(stream.fileno()).st_size == 0:
                stream.write(b'0')
                stream.flush()
            yield
        finally:
            if os.name == 'nt':
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def replace_file(path, content, previous=None, executable=False):
    """Preserve displaced inodes, then publish with atomic create-if-absent.

    External editors do not honor our lock. Moving the destination to retained
    recovery storage captures the actual inode, including late writes through
    an open descriptor. A hard link publishes the new file without overwriting
    any external save in the resulting gap. Filesystems without hard links fail
    safely; there is deliberately no unsafe overwrite fallback.
    """
    path = Path(path).absolute()
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError('Destination cannot use symlinks: ' + str(path))
    storage = path.parent / RECOVERY
    if storage.is_symlink():
        raise ValueError('Recovery storage cannot use symlinks')
    storage.mkdir(mode=0o700, exist_ok=True)
    lock = storage / ('lock-' + hashlib.sha256(path.name.encode()).hexdigest())
    if lock.is_symlink():
        raise ValueError('Writer lock cannot use symlinks')
    with writer_lock(lock):
        current = path.read_bytes() if path.exists() else None
        if current != previous:
            raise ValueError('Destination changed during installation: ' + str(path))
        if current == content:
            return
        operation = storage / uuid.uuid4().hex
        operation.mkdir(mode=0o700)
        temporary, displaced = operation / 'new', operation / 'previous'
        manifest = operation / 'manifest.json'
        record = dict(schema_version=1, name=path.name, phase='prepared', existed=current is not None)
        manifest.write_text(json.dumps(record) + '\n', encoding='utf-8')
        moved = False
        try:
            mode = stat.S_IMODE(path.stat().st_mode) if current is not None else 0o600
            with temporary.open('xb') as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.chmod(0o755 if executable else mode)
            if current is not None:
                path.rename(displaced)
                moved = True
                if displaced.is_symlink() or displaced.read_bytes() != previous:
                    raise ValueError('Destination changed during replacement; retained at ' + str(displaced))
            os.link(temporary, path)
            record['phase'] = 'completed'
        except (OSError, ValueError):
            record['phase'] = 'needs_reconciliation'
            if moved and not path.exists() and not path.is_symlink():
                try:
                    os.link(displaced, path)
                except OSError:
                    pass  # Keep the actual displaced file even if restoration fails.
            raise
        finally:
            manifest.write_text(json.dumps(record) + '\n', encoding='utf-8')
            if temporary.exists():
                temporary.unlink()
