# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Verify source coverage and strict-format sidecars without changing fixture data."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.validate_licenses import COPYRIGHT, IDENTIFIER, ROOT, validate


class LicensingTests(unittest.TestCase):
    def test_repository_materials_have_mit_notices(self):
        self.assertGreater(validate(), 0)

    def test_json_requires_an_adjacent_notice_and_keeps_its_schema(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'LICENSE').write_bytes((ROOT / 'LICENSE').read_bytes())
            (root / 'examples').mkdir()
            path = root / 'examples/data.json'
            path.write_text('{"v":1}')
            before = path.read_bytes()
            with self.assertRaises(OSError):
                validate(root)
            path.with_name(path.name + '.license').write_text(COPYRIGHT + '\n' + IDENTIFIER + '\n')
            self.assertEqual(validate(root), 1)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(json.loads(path.read_text()), {'v': 1})
            path.with_name(path.name + '.license').write_text(COPYRIGHT + '\n')
            with self.assertRaisesRegex(ValueError, 'Missing MIT/SPDX'):
                validate(root)


if __name__ == '__main__':
    unittest.main()
