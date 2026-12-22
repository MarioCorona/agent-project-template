# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Deterministic external-editor races and recoverability of actual files."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.file_transactions import RECOVERY, replace_file, writer_lock


class FileTransactionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.path = self.root / 'instructions.md'
        self.path.write_bytes(b'original')

    def preserved(self):
        return [path.read_bytes() for path in (self.root / RECOVERY).glob('*/previous')]

    def test_edit_before_displacement_is_restored_and_retained(self):
        rename = Path.rename
        def racing(path, target):
            if path == self.path:
                path.write_bytes(b'user edit')
            return rename(path, target)
        with patch.object(Path, 'rename', new=racing):
            with self.assertRaisesRegex(ValueError, 'changed during replacement'):
                replace_file(self.path, b'toolkit update', b'original')
        self.assertEqual(self.path.read_bytes(), b'user edit')
        self.assertIn(b'user edit', self.preserved())

    def test_external_save_in_publication_gap_is_never_overwritten(self):
        link = os.link
        def racing(source, target):
            if Path(source).name == 'new':
                self.path.write_bytes(b'external atomic save')
            return link(source, target)
        with patch('scripts.file_transactions.os.link', side_effect=racing):
            with self.assertRaises(FileExistsError):
                replace_file(self.path, b'toolkit update', b'original')
        self.assertEqual(self.path.read_bytes(), b'external atomic save')
        self.assertIn(b'original', self.preserved())

    @unittest.skipIf(os.name == 'nt', 'Windows may deny rename of open files; safe failure is allowed')
    def test_late_write_through_old_descriptor_is_retained(self):
        with self.path.open('r+b') as editor:
            replace_file(self.path, b'toolkit update', b'original')
            editor.seek(0)
            editor.write(b'late edit')
            editor.truncate()
            editor.flush()
        self.assertEqual(self.path.read_bytes(), b'toolkit update')
        self.assertIn(b'late edit', self.preserved())

    def test_new_destination_created_during_publication_survives(self):
        self.path.unlink()
        link = os.link
        def racing(source, target):
            self.path.write_bytes(b'new user file')
            return link(source, target)
        with patch('scripts.file_transactions.os.link', side_effect=racing):
            with self.assertRaises(FileExistsError):
                replace_file(self.path, b'toolkit update')
        self.assertEqual(self.path.read_bytes(), b'new user file')

    def test_kernel_lock_excludes_other_writers_and_releases_after_exit(self):
        lock = self.root / 'lock'
        with writer_lock(lock):
            with self.assertRaisesRegex(ValueError, 'Another toolkit writer'):
                with writer_lock(lock):
                    self.fail('Concurrent lock acquired')
        with writer_lock(lock):
            pass

    def test_missing_hardlink_support_restores_actual_original(self):
        link = os.link
        def unsupported(source, target):
            if Path(source).name == 'new':
                raise OSError('Hard links unavailable')
            return link(source, target)
        with patch('scripts.file_transactions.os.link', side_effect=unsupported):
            with self.assertRaisesRegex(OSError, 'Hard links unavailable'):
                replace_file(self.path, b'toolkit update', b'original')
        self.assertEqual(self.path.read_bytes(), b'original')
        self.assertIn(b'original', self.preserved())
