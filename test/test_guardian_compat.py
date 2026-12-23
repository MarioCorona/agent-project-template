# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Bounded protocol publication under Windows file-sharing contention."""

from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from src.guardian import compat
from scripts.file_transactions import writer_lock


class OwnedPublicationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.source = Path(self.temporary.name) / 'new.json'
        self.target = self.source.with_name('request.json')
        self.source.write_text('new')
        self.target.write_text('old')

    def collision(self, code=32):
        error = PermissionError('Synthetic open read handle')
        error.winerror = code
        return error

    def test_sharing_collision_can_clear_without_losing_the_request(self):
        replace = Path.replace
        calls = []
        def contend(source, target):
            calls.append(source)
            if len(calls) == 1:
                raise self.collision()
            return replace(source, target)
        with patch.object(compat, 'WINDOWS', True), patch.object(Path, 'replace', new=contend):
            compat.replace_owned_file(self.source, self.target)
        self.assertEqual(self.target.read_text(), 'new')
        self.assertEqual(len(calls), 2)

    def test_persistent_contention_is_bounded_and_retains_both_files(self):
        with patch.object(compat, 'WINDOWS', True), patch.object(Path, 'replace', side_effect=self.collision()):
            started = time.monotonic()
            with self.assertRaises(PermissionError):
                compat.replace_owned_file(self.source, self.target, timeout=0.03)
            self.assertLess(time.monotonic() - started, 1)
        self.assertEqual(self.source.read_text(), 'new')
        self.assertEqual(self.target.read_text(), 'old')

    def test_read_only_owner_probe_observes_lock_and_release_without_writes(self):
        path = self.source.with_name('owner.lock')
        self.assertFalse(compat.lock_is_held(path))
        self.assertFalse(path.exists())
        with writer_lock(path):
            self.assertTrue(compat.lock_is_held(path))
        before = path.read_bytes()
        self.assertFalse(compat.lock_is_held(path))
        self.assertEqual(path.read_bytes(), before)

    def test_other_permission_errors_are_not_retried(self):
        with patch.object(compat, 'WINDOWS', True), patch.object(Path, 'replace', side_effect=self.collision(999)) as replace:
            with self.assertRaises(PermissionError):
                compat.replace_owned_file(self.source, self.target)
        self.assertEqual(replace.call_count, 1)

    def test_cancellation_prevents_publication(self):
        with self.assertRaisesRegex(ValueError, 'interrupted'):
            compat.replace_owned_file(self.source, self.target, stop=lambda: True)
        self.assertEqual(self.source.read_text(), 'new')
        self.assertEqual(self.target.read_text(), 'old')
