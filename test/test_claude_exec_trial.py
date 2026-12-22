# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Claude exec trial preparation and fake-CLI full flow, without real models."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.validate_claude_exec import prepare, run_live, REPORT, MANIFEST, RESULT
from src.guardian import Controller
from fakes import fake_executable

FAKE_CLAUDE = '''import json, sys
from pathlib import Path
MODE = __MODE__
if sys.argv[1:2] == ['--version']:
    print('0.0.0-fake (Claude Code)'); sys.exit(0)
if sys.argv[1:3] == ['auth', 'status']:
    print(json.dumps({'loggedIn': MODE != 'logged-out', 'authMethod': 'claude.ai', 'subscriptionType': 'fake',
                      'email': 'private@example.invalid'})); sys.exit(0)
assert '--print' in sys.argv and sys.argv[sys.argv.index('--permission-mode') + 1] == 'manual'
assert sys.argv[sys.argv.index('--tools') + 1] == 'Read,Grep,Glob,Write,Bash'
assert '--strict-mcp-config' in sys.argv and 'Write(' + __REPORT__ + ')' in sys.argv
assert 'CLAUDECODE' not in __import__('os').environ
payload = json.load(sys.stdin)
assert payload['assignment']['role'] == 'guardian'
print(json.dumps({'type': 'system', 'subtype': 'init', 'model': 'fake-model'}), flush=True)
if MODE == 'denied':
    print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'permission_denials': [{'tool_name': 'Bash'}]}), flush=True)
    sys.exit(0)
Path(__REPORT__).write_text('# Exec Smoke\\n\\nSynthetic report; not design approval.\\n')
print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False,
                  'usage': {'input_tokens': 10, 'output_tokens': 2}, 'total_cost_usd': 0.001}), flush=True)
'''


class ClaudeExecTrialTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.target = self.base / 'fixture'

    def fake(self, mode='success'):
        body = FAKE_CLAUDE.replace('__MODE__', repr(mode)).replace('__REPORT__', repr(REPORT))
        return fake_executable(self.base / 'claude', body)

    def environment(self):
        return patch.dict(os.environ, {'PATH': str(self.base) + os.pathsep + os.environ.get('PATH', ''),
                                       'CLAUDECODE': '1', 'CLAUDE_CODE_SESSION_ID': 'parent'})

    def test_prepare_then_one_fake_launch_completes_and_leaves_fixture_intact(self):
        prepared = prepare(self.target, 5)
        self.assertEqual(prepared['status'], 'PREPARED')
        self.assertTrue((self.target / '.claude/settings.json').is_file())
        # Specialist adapters are installed; the guardian adapter is rendered from the toolkit at launch.
        self.assertTrue((self.target / '.claude/agents/tester.md').is_file())
        manifest = json.loads((self.target / MANIFEST).read_text())
        self.assertNotIn(REPORT, manifest['protected_files'])
        self.fake()
        with self.environment():
            result = run_live(self.target)
        self.assertEqual(result['status'], 'COMPLETED', result)
        self.assertTrue(result['inference_verified'])
        self.assertTrue(result['fixture_unchanged'], result)
        self.assertEqual(result['execution']['confirmed']['model'], 'fake-model')
        self.assertEqual(result['execution']['final_evidence'][0]['path'], REPORT)
        self.assertEqual(result['preflight']['logged_in'], True)
        self.assertIn(result['preflight']['workspace_trusted'], (False, None))  # Fresh fixtures are never trusted.
        self.assertNotIn('email', json.dumps(result['preflight']))
        self.assertIn('CLAUDECODE', result['stripped_environment'])
        self.assertFalse(result['child_process_alive'])
        self.assertTrue((self.target / RESULT).is_file())
        with self.environment(), self.assertRaises(OSError):
            run_live(self.target)  # The durable attempt marker forbids a second launch.
        controller = Controller(self.target / '.agent-runtime/guardian/state.sqlite', self.target)
        try:
            self.assertEqual(controller.inspect()['work_items'][0]['launches'], 1)
            self.assertEqual(controller.run('exec-smoke-run-001')['accepted'], 0)
        finally:
            controller.close()

    def test_permission_denial_is_recorded_as_failure_without_retry(self):
        prepare(self.target, 5)
        self.fake('denied')
        with self.environment():
            result = run_live(self.target)
        self.assertEqual(result['status'], 'FAILED')
        self.assertFalse(result['inference_verified'])
        self.assertIsNone(result['report_sha256'])

    def test_logged_out_preflight_launches_nothing_but_consumes_the_attempt(self):
        prepare(self.target, 5)
        self.fake('logged-out')
        with self.environment(), self.assertRaisesRegex(ValueError, 'preflight'):
            run_live(self.target)
        self.assertTrue((self.target / '.agent-runtime/guardian/exec-trial-attempt.json').is_file())
        controller = Controller(self.target / '.agent-runtime/guardian/state.sqlite', self.target)
        try:
            self.assertEqual(controller.inspect()['work_items'], [])
        finally:
            controller.close()


if __name__ == '__main__':
    unittest.main()
