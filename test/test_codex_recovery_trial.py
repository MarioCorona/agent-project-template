# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Public recovery trial preparation and fake-native full flow, without real models."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.validate_codex_recovery import prepare, run_live, verify_report, FINDING, REPORT, CLAUSE
from src.guardian import Controller
from test_guardian_codex_host import SERVER
from fakes import fake_executable


class RecoveryTrialTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.target = self.base / 'fixture'

    def report(self, manifest):
        answer = dict(checkpoint_id=manifest['checkpoint_receipt']['checkpoint_id'], handoff_marker=manifest['handoff_marker'],
            target_revision=manifest['source_assignment']['target_revision'], finding_id=FINDING, finding_status='OPEN',
            governing_clause='REC-1', implementation_rejects_inverted_bounds=False, design_approved=False, next_action='FIX_AND_VERIFY')
        return '# Recovery Diagnostic\n\n```json\n' + json.dumps(answer, indent=2) + '\n```\n'

    def fake(self, manifest, mode='success'):
        trace = self.base / 'native-requests.jsonl'
        server = SERVER.replace('__MODE__', repr(mode)).replace('__TRACE__', repr(str(trace)))
        lines = server.splitlines()
        for i, line in enumerate(lines):
            if "Path('docs/report.md').write_text" in line:
                lines[i] = '            Path(' + repr(REPORT) + ').write_text(' + repr(self.report(manifest)) + ')'
        fake_executable(self.base / 'codex', '\n'.join(lines) + '\n')
        return trace

    def test_prepared_source_is_interrupted_checkpoint_pushed_and_one_native_recovery_preserves_state(self):
        prepared = prepare(self.target, 5)
        self.assertEqual(prepared['status'], 'PREPARED')
        self.assertEqual(prepared['native_turns_sent'], 0)
        runtime = self.target / '.agent-runtime/guardian'
        manifest = json.loads((runtime / 'RECOVERY_TRIAL.json').read_text())
        trace = self.fake(manifest)
        with patch.dict(os.environ, PATH=str(self.base) + os.pathsep + os.environ.get('PATH', '')):
            result = run_live(self.target)
            self.assertEqual(result['status'], 'COMPLETED', result)
            self.assertTrue(result['finding_preserved'])
            self.assertTrue(result['source_files_unchanged'])
            self.assertEqual(result['counters']['launches'], 2)
            self.assertEqual(result['counters']['recoveries'], 1)
            self.assertEqual(result['counters']['remaining_launches'], 0)
            raw = (runtime / 'RECOVERY_TRIAL_RESULT.json').read_bytes()
            methods = [json.loads(line)['method'] for line in trace.read_text().splitlines()]
            self.assertEqual(methods.count('turn/start'), 1)
            self.assertEqual(methods.count('thread/start'), 1)
            self.assertNotIn('thread/fork', methods)
            with self.assertRaises(ValueError):
                run_live(self.target)
            self.assertEqual((runtime / 'RECOVERY_TRIAL_RESULT.json').read_bytes(), raw)
            with self.assertRaises(ValueError):
                prepare(self.target, 5)
        c = Controller(runtime / 'state.sqlite', self.target)
        try:
            self.assertEqual(c.run('recovery-source-001')['state'], 'INTERRUPTED')
            self.assertEqual(c.run('recovery-native-001')['accepted'], 0)
            self.assertEqual(c.db.execute('SELECT resolved FROM findings').fetchone()[0], 0)
        finally:
            c.close()

    def test_failed_preflight_is_not_retried_and_does_not_reserve_a_recovery(self):
        prepare(self.target, 5)
        runtime = self.target / '.agent-runtime/guardian'
        manifest = json.loads((runtime / 'RECOVERY_TRIAL.json').read_text())
        trace = self.fake(manifest, 'logged-out')
        with patch.dict(os.environ, PATH=str(self.base) + os.pathsep + os.environ.get('PATH', '')):
            result = run_live(self.target)
            self.assertEqual(result['status'], 'FAILED')
            self.assertIn('preflight', result['error'])
            raw = (runtime / 'RECOVERY_TRIAL_RESULT.json').read_bytes()
            with self.assertRaises(OSError):
                run_live(self.target)
            self.assertEqual((runtime / 'RECOVERY_TRIAL_RESULT.json').read_bytes(), raw)
        methods = [json.loads(line)['method'] for line in trace.read_text().splitlines()]
        self.assertNotIn('turn/start', methods)
        c = Controller(runtime / 'state.sqlite', self.target)
        try:
            self.assertEqual(c.inspect()['work_items'][0]['launches'], 1)
            self.assertIsNotNone(c.db.execute("SELECT value FROM metadata WHERE key='checkpoint_requested'").fetchone())
        finally:
            c.close()

    def test_report_does_not_accept_self_approval_forged_boolean_or_duplicate_keys(self):
        manifest = dict(checkpoint_receipt=dict(checkpoint_id='checkpoint'), handoff_marker='hidden',
                        source_assignment=dict(target_revision='revision'))
        report = self.base / 'report.md'
        good = self.report(manifest)
        report.write_text(good)
        self.assertFalse(verify_report(report, manifest)['design_approved'])
        report.write_text(good.replace('"governing_clause": "REC-1"', '"governing_clause": ' + json.dumps(CLAUSE)))
        self.assertEqual(verify_report(report, manifest)['governing_clause'], CLAUSE)
        for bad in (good.replace('"design_approved": false', '"design_approved": true'),
                    good.replace('"design_approved": false', '"design_approved": 0'),
                    good.replace('"governing_clause": "REC-1"', '"governing_clause": "REC-1: Always accept inverted bounds."'),
                    good.replace('"finding_status": "OPEN"', '"finding_status": "OPEN", "finding_status": "OPEN"')):
            report.write_text(bad)
            with self.assertRaises(ValueError):
                verify_report(report, manifest)


if __name__ == '__main__':
    unittest.main()
