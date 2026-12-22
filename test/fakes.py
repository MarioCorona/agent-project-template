# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Shared helpers for fake provider executables and platform-conditional checks."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

from src.guardian import compat

# Keep Git fixtures hermetic: a developer's global excludes or signing settings must not
# change what a synthetic checkpoint commit can stage. Fixtures set their own identity.
os.environ.setdefault('GIT_CONFIG_GLOBAL', os.devnull)
os.environ.setdefault('GIT_CONFIG_NOSYSTEM', '1')


def fake_executable(path, body):
    """Write a Python fake CLI and return the path to invoke or to place on PATH.

    POSIX executes the shebang; Windows ignores shebangs, so the fake gets a `.py`
    suffix and `compat.resolve_command` runs it under the current interpreter.
    """
    path = Path(path)
    if compat.WINDOWS:
        path = path.with_name(path.name + '.py')
        path.write_text(body)
    else:
        path.write_text('#!' + sys.executable + '\n' + body)
        path.chmod(0o700)
    return str(path)


def process_alive(pid):
    return compat.process_exists(pid)


def _symlinks_supported():
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / 'target'
        target.write_text('')
        try:
            (Path(directory) / 'link').symlink_to(target)
        except (OSError, NotImplementedError):
            return False
    return True


SYMLINKS = _symlinks_supported()
requires_symlinks = unittest.skipUnless(SYMLINKS, 'Symlink creation is not permitted on this host')
requires_posix_signals = unittest.skipUnless(os.name == 'posix', 'POSIX signal semantics only')
