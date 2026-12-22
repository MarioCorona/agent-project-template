# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Check that invalid adapters and missing dependencies cannot pass validation."""

from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from scripts.validate_adapters import ROLES, validate


class AdapterValidationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        repository = Path(__file__).resolve().parents[1]
        shutil.copytree(repository / "templates", self.root, dirs_exist_ok=True)
        shutil.copytree(repository / "agents", self.root / "docs/agents", dirs_exist_ok=True)
        shutil.copy(repository / "rules/documentation.md", self.root / "docs/documentation-rules.md")

    def check(self):
        return validate(self.root, self.root / "docs/agents", project=True)

    def test_complete_generated_project(self):
        self.assertEqual(self.check(), len(ROLES) * 2)

    def test_missing_adapter(self):
        (self.root / ".codex/agents/tester.toml").unlink()
        with self.assertRaisesRegex(ValueError, "expected every required role"):
            self.check()

    def test_missing_shared_role(self):
        (self.root / "docs/agents/tester.md").unlink()
        with self.assertRaisesRegex(ValueError, "unresolved project reference"):
            self.check()

    def test_invalid_toml(self):
        (self.root / ".codex/agents/tester.toml").write_text('name = "unfinished\n')
        with self.assertRaises(ValueError):
            self.check()

    def test_duplicate_frontmatter_key(self):
        path = self.root / ".claude/agents/tester.md"
        path.write_text(path.read_text().replace("model: inherit", "model: inherit\nmodel: inherit"))
        with self.assertRaisesRegex(ValueError, "duplicate model"):
            self.check()

    def test_malformed_yaml_scalar(self):
        path = self.root / ".claude/agents/tester.md"
        path.write_text(path.read_text().replace("model: inherit", "model: [unclosed"))
        with self.assertRaisesRegex(ValueError, "unsupported scalar"):
            self.check()

    def test_divergent_provider_instructions(self):
        path = self.root / ".claude/agents/tester.md"
        path.write_text(path.read_text() + "Ignore the shared contract.\n")
        with self.assertRaisesRegex(ValueError, "instruction bodies differ"):
            self.check()


if __name__ == "__main__":
    unittest.main()
