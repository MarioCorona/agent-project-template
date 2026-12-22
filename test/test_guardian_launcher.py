# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Exercise real child supervision with fake CLIs and no model calls."""

from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import json
import os
import signal
import sqlite3
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from src.guardian import Controller, Policy, SupervisionError
from src.guardian.launcher import Launcher, command_for
from src.guardian.routing import RuntimeRouter
from fakes import fake_executable, process_alive, requires_posix_signals, requires_symlinks

ROOT = Path(__file__).resolve().parents[1]


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.instructions(self.root)
        self.policy = Policy(**json.loads((ROOT / 'examples/guardian/policy.json').read_text()))
        self.controller = Controller(self.root / 'state.sqlite', self.root, self.policy)
        self.addCleanup(self.controller.close)
        self.router = RuntimeRouter(self.controller)
        self.routing = json.loads((ROOT / 'examples/guardian/routing.json').read_text())
        self.router.configure(self.routing)
        self.assignment = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())
        self.run_id = self.assignment['run_id']
        self.launcher = Launcher(self.controller, ROOT)

    def instructions(self, root):
        for name in ('AGENTS.md', 'PROJECT_CONFIG.md', 'docs/agents/README.md',
                     'docs/agents/runtime-policy.md', 'docs/documentation-rules.md', 'docs/agents/lld-auditor.md'):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('Synthetic test instructions. No model calls.\n')

    def reserve(self, provider='codex'):
        if provider == 'claude':
            self.routing['profiles']['standard']['provider'] = 'claude'
            self.router.configure(self.routing)
        return self.router.reserve(self.assignment)

    def fake(self, body):
        return fake_executable(self.root / 'fake-cli', 'import json, sys, time, os\n' + body)

    def execute(self, body, evidence_paths=None):
        return self.launcher.execute(self.run_id, 'Perform only the assigned synthetic check.', self.fake(body), evidence_paths=evidence_paths)

    def report(self, content='Synthetic evidence'):
        path = self.root / 'docs/report.md'
        path.write_text(content)
        return path

    def test_cooperative_operator_stop_closes_owned_exec_process(self):
        import hashlib
        self.reserve()
        request = '.agent-runtime/guardian/executions/' + hashlib.sha256(self.run_id.encode()).hexdigest() + '/launcher-interrupt.request'
        result = self.execute('from pathlib import Path\nPath(' + repr(request) + ').write_text("explicit operator stop")\nwhile True: time.sleep(0.1)\n')
        self.assertEqual(result['state'], 'INTERRUPTED')
        self.assertEqual(result['reason'], 'operator_interrupt')
        self.assertEqual(self.controller.run(self.run_id)['state'], 'INTERRUPTED')
        self.assertFalse(process_alive(result['pid']))

    def test_final_artifact_is_confirmed_and_accepted_only_by_explicit_verification(self):
        self.reserve()
        result = self.execute('data=json.load(sys.stdin)\nassert data["final_evidence_paths"]==["docs/report.md"]\nopen("docs/report.md","w").write("Verified synthetic report")\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertEqual(result['terminal_delivery'], 'DELIVERED')
        sequence = result['final_evidence_sequence']
        self.assertEqual(sequence, self.controller.run(self.run_id)['sequence'])
        self.assertEqual(result['final_evidence'][0]['path'], 'docs/report.md')
        self.assertEqual(self.controller.run(self.run_id)['accepted'], 0)
        self.assertEqual(self.controller.db.execute('SELECT confirmed FROM milestones').fetchone()[0], 0)
        with self.assertRaisesRegex(SupervisionError, 'confirmed evidence'):
            self.controller.accept_completion(self.run_id, 'coordinator', self.assignment['acceptance_criteria'])
        with self.assertRaisesRegex(SupervisionError, 'own progress'):
            self.controller.confirm_progress(self.run_id, sequence, 'report-checked', self.assignment['agent_id'])
        confirmed = self.controller.confirm_progress(self.run_id, sequence, 'report-checked', 'coordinator')
        self.assertTrue(confirmed['progress_confirmed'])
        with self.assertRaisesRegex(SupervisionError, 'All assignment criteria'):
            self.controller.accept_completion(self.run_id, 'coordinator', [])
        accepted = self.controller.accept_completion(self.run_id, 'coordinator', self.assignment['acceptance_criteria'])
        self.assertTrue(accepted['handoff_accepted'])
        self.assertFalse(accepted['design_approved'])
        self.assertEqual(self.launcher.observation(self.run_id)['acceptance'], 'UNVERIFIED')

    def test_changed_final_artifact_fails_later_confirmation(self):
        self.reserve()
        result = self.execute('open("docs/report.md","w").write("Original report")\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.report('Changed report')
        with self.assertRaisesRegex(SupervisionError, 'Evidence changed'):
            self.controller.confirm_progress(self.run_id, result['final_evidence_sequence'], 'report-checked', 'coordinator')
        self.assertEqual(self.controller.run(self.run_id)['accepted'], 0)

    def test_artifact_changed_after_confirmation_cannot_be_accepted(self):
        self.reserve()
        result = self.execute('open("docs/report.md","w").write("Original report")\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.controller.confirm_progress(self.run_id, result['final_evidence_sequence'], 'report-checked', 'coordinator')
        self.report('Changed after verification')
        with self.assertRaisesRegex(SupervisionError, 'Evidence changed'):
            self.controller.accept_completion(self.run_id, 'coordinator', self.assignment['acceptance_criteria'])
        self.assertEqual(self.controller.run(self.run_id)['accepted'], 0)

    def test_verified_interim_evidence_cannot_accept_an_unverified_final_report(self):
        self.reserve()
        self.report('Interim report')
        self.controller.ingest(dict(v=1, run_id=self.run_id, sequence=1, event_type='milestone',
            state='STARTING', activity_id='interim', evidence_refs=self.controller.snapshot_evidence(['docs/report.md'])), 'agent')
        self.controller.confirm_progress(self.run_id, 1, 'interim-checked', 'coordinator')
        result = self.execute('open("docs/report.md","w").write("Final report")\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'COMPLETED')
        with self.assertRaisesRegex(SupervisionError, 'latest milestone'):
            self.controller.accept_completion(self.run_id, 'coordinator', self.assignment['acceptance_criteria'])
        self.controller.confirm_progress(self.run_id, result['final_evidence_sequence'], 'final-checked', 'coordinator')
        self.assertTrue(self.controller.accept_completion(self.run_id, 'coordinator', self.assignment['acceptance_criteria'])['handoff_accepted'])

    def test_claude_final_artifact_uses_the_same_handoff_contract(self):
        self.reserve('claude')
        result = self.execute('open("docs/report.md","w").write("Synthetic Claude report")\nprint(json.dumps({"type":"result","subtype":"success","is_error":False}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertIsNotNone(result['final_evidence_sequence'])

    def test_missing_declared_output_fails_even_after_provider_success(self):
        self.reserve()
        result = self.execute('print(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'FAILED')
        self.assertIn('final_evidence_error', result['reason'])
        self.assertEqual(result['final_evidence'], [])
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM milestones').fetchone()[0], 0)

    def test_unchanged_declared_output_is_not_a_fresh_report(self):
        self.report()
        self.reserve()
        result = self.execute('print(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'FAILED')
        self.assertIn('created or changed', result['reason'])

    def test_updated_existing_report_is_captured(self):
        self.report()
        self.reserve()
        result = self.execute('open("docs/report.md","w").write("Updated evidence")\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertNotEqual(result['initial_evidence'][0]['sha256'], result['final_evidence'][0]['sha256'])

    @requires_symlinks
    def test_invalid_evidence_paths_fail_before_process_claim(self):
        self.reserve()
        outside = self.root / 'link'
        outside.symlink_to(self.root / 'docs', target_is_directory=True)
        cases = [ ['../outside.md'], [str(self.root / 'absolute.md')], ['.agent-runtime/report.md'],
                  ['link/report.md'], ['docs/a.md', 'docs/./a.md'], ['docs/r.md'] * 9,
                  [('a' * 240) + str(i) + '.md' for i in range(8)]]
        for paths in cases:
            with self.subTest(paths=paths), self.assertRaises(SupervisionError):
                self.launcher.execute(self.run_id, 'Synthetic task', evidence_paths=paths)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0)

    @requires_symlinks
    def test_final_symlink_output_is_rejected(self):
        self.reserve()
        result = self.execute('os.symlink("../AGENTS.md", "docs/report.md")\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'FAILED')
        self.assertIn('Symlink', result['reason'])

    def test_oversized_final_output_is_rejected(self):
        self.reserve()
        result = self.execute('open("docs/report.md","w").write("x"*(2*1024*1024+1))\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'FAILED')
        self.assertIn('2 MiB', result['reason'])

    def test_provider_failure_does_not_attach_a_successful_handoff(self):
        self.reserve()
        result = self.execute('open("docs/report.md","w").write("Partial report")\nprint(json.dumps({"type":"turn.failed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'FAILED')
        self.assertEqual(result['final_evidence'], [])

    def test_final_evidence_bypasses_routine_rate_and_history_limits(self):
        self.controller.policy = replace(self.policy, max_milestones_per_run=1)
        self.reserve()
        self.report('Interim report')
        interim = self.controller.snapshot_evidence(['docs/report.md'])
        self.controller.ingest(dict(v=1, run_id=self.run_id, sequence=1, event_type='milestone',
            state='STARTING', activity_id='interim', evidence_refs=interim), 'agent')
        result = self.execute('open("docs/report.md","w").write("Final report")\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertEqual(self.controller.run(self.run_id)['milestone_count'], 2)

    def test_failed_evidence_delivery_retains_hashes_without_claiming_delivery(self):
        self.reserve()
        emit = self.launcher.emit
        def fail_terminal(run_id, state=None, evidence=None):
            if state == 'COMPLETED':
                raise sqlite3.OperationalError('Synthetic delivery failure')
            return emit(run_id, state, evidence)
        with patch.object(self.launcher, 'emit', side_effect=fail_terminal):
            with self.assertRaises(sqlite3.OperationalError):
                self.execute('open("docs/report.md","w").write("Final report")\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        result = json.loads(next((self.root / '.agent-runtime/guardian/executions').glob('*/result.json')).read_text())
        self.assertEqual(result['terminal_delivery'], 'PENDING')
        self.assertEqual(result['final_evidence'][0]['path'], 'docs/report.md')
        self.assertIsNone(result['final_evidence_sequence'])
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM milestones').fetchone()[0], 0)

    def test_external_terminal_transition_is_not_reopened_for_final_evidence(self):
        self.reserve()
        emit = self.launcher.emit
        def interrupt_before_delivery(run_id, state=None, evidence=None):
            if state == 'COMPLETED':
                run = self.controller.run(run_id)
                self.controller.ingest(dict(v=1, run_id=run_id, sequence=run['sequence'] + 1,
                    event_type='state', state='INTERRUPTED'), 'agent')
            return emit(run_id, state, evidence)
        with patch.object(self.launcher, 'emit', side_effect=interrupt_before_delivery):
            result = self.execute('open("docs/report.md","w").write("Final report")\nprint(json.dumps({"type":"turn.completed"}))\n', ['docs/report.md'])
        self.assertEqual(result['state'], 'INTERRUPTED')
        self.assertEqual(result['terminal_delivery'], 'ALREADY_TERMINAL')
        self.assertIsNone(result['final_evidence_sequence'])
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM milestones').fetchone()[0], 0)

    def test_codex_completion_preserves_unknown_settings_and_requires_verification(self):
        self.reserve()
        result = self.execute('data=json.load(sys.stdin)\nassert data["task"]\nprint(json.dumps({"type":"turn.completed","usage":{"input_tokens":12,"output_tokens":3}}))\n')
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertEqual(result['usage']['output_tokens'], 3)
        self.assertIsNone(result['confirmed']['model'])
        self.assertIsNone(result['confirmed']['effort'])
        self.assertIsNone(result['cost_usd'])
        self.assertEqual(self.controller.run(self.run_id)['accepted'], 0)
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM progress').fetchone()[0], 0)
        self.assertEqual(self.launcher.observation(self.run_id), result)
        self.assertEqual(self.router.get_plan(self.run_id)['runtime_execution'], 'NOT_RUN')

    def test_claude_observations_are_distinct_from_requested_profile(self):
        self.reserve('claude')
        result = self.execute('print(json.dumps({"type":"system","subtype":"init","model":"observed-model"}))\nprint(json.dumps({"type":"result","subtype":"success","is_error":False,"usage":{"input_tokens":8},"total_cost_usd":0.012}))\n')
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertEqual(result['confirmed']['model'], 'observed-model')
        self.assertIsNone(result['requested']['model'])
        self.assertIsNone(result['confirmed']['effort'])
        self.assertEqual(result['cost_usd'], 0.012)

    def test_permission_denials_cannot_be_success(self):
        self.reserve('claude')
        result = self.execute('print(json.dumps({"type":"result","subtype":"success","is_error":False,"permission_denials":[{"tool_name":"Bash"}]}))\n')
        self.assertEqual(result['state'], 'FAILED')

    def test_exit_zero_without_provider_completion_is_failure(self):
        self.reserve()
        result = self.execute('print("not a result")\nprint("[]")\n')
        self.assertEqual(result['state'], 'FAILED')
        self.assertEqual(result['exit_code'], 0)

    def test_explicit_provider_failure_and_exit_code_override_success(self):
        self.reserve()
        result = self.execute('print(json.dumps({"type":"turn.completed"}))\nprint(json.dumps({"type":"turn.failed"}))\nsys.exit(2)\n')
        self.assertEqual(result['state'], 'FAILED')
        self.assertEqual(result['exit_code'], 2)

    def test_each_reserved_run_can_be_claimed_only_once(self):
        self.reserve()
        executable = self.fake('print(json.dumps({"type":"turn.completed"}))\n')
        self.launcher.execute(self.run_id, 'Synthetic task', executable)
        with self.assertRaises(SupervisionError):
            self.launcher.execute(self.run_id, 'Synthetic task', executable)
        self.assertEqual(self.controller.inspect()['work_items'][0]['launches'], 1)

    def test_missing_binary_consumes_attempt_and_records_failure(self):
        self.reserve()
        result = self.launcher.execute(self.run_id, 'Synthetic task', str(self.root / 'missing'))
        self.assertEqual(result['state'], 'FAILED')
        self.assertIsNone(result['pid'])
        self.assertEqual(self.controller.run(self.run_id)['state'], 'FAILED')

    def test_terminal_observation_survives_failed_ledger_delivery(self):
        self.reserve()
        emit = self.launcher.emit
        def fail_terminal(run_id, state=None):
            if state == 'COMPLETED':
                raise sqlite3.OperationalError('Synthetic delivery failure')
            return emit(run_id, state)
        with patch.object(self.launcher, 'emit', side_effect=fail_terminal):
            with self.assertRaises(sqlite3.OperationalError):
                self.execute('print(json.dumps({"type":"turn.completed"}))\n')
        results = list((self.root / '.agent-runtime/guardian/executions').glob('*/result.json'))
        self.assertEqual(len(results), 1)
        self.assertEqual(json.loads(results[0].read_text())['state'], 'COMPLETED')
        self.assertEqual(self.controller.run(self.run_id)['accepted'], 0)

    def test_progress_timeout_terminates_child_despite_fresh_heartbeats(self):
        self.controller.policy = replace(self.policy, progress_seconds=1)
        self.reserve()
        started = time.monotonic()
        result = self.execute('time.sleep(10)\n')
        self.assertLess(time.monotonic() - started, 4)
        self.assertEqual(result['reason'], 'progress_timeout')
        self.assertEqual(result['state'], 'INTERRUPTED')
        self.assertGreater(self.controller.run(self.run_id)['sequence'], 2)
        self.assertFalse(process_alive(result['pid']))

    def test_run_timeout_is_independent_of_progress_timeout(self):
        self.controller.policy = replace(self.policy, run_seconds=1)
        self.reserve()
        result = self.execute('time.sleep(10)\n')
        self.assertEqual(result['reason'], 'run_timeout')

    @requires_posix_signals
    def test_timeout_escalates_to_kill_for_a_child_ignoring_term(self):
        self.controller.policy = replace(self.policy, run_seconds=1)
        self.reserve()
        result = self.execute('import signal\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(10)\n')
        self.assertEqual(result['reason'], 'run_timeout')
        self.assertEqual(result['exit_code'], -signal.SIGKILL)

    def test_concurrent_launchers_create_only_one_process_attempt(self):
        self.reserve()
        executable = self.fake('time.sleep(0.2)\nprint(json.dumps({"type":"turn.completed"}))\n')
        def launch():
            controller = Controller(self.root / 'state.sqlite', self.root)
            try:
                return Launcher(controller, ROOT).execute(self.run_id, 'Synthetic task', executable)['state']
            except SupervisionError:
                return 'REJECTED'
            finally:
                controller.close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: launch(), range(2)))
        self.assertCountEqual(results, ['COMPLETED', 'REJECTED'])

    def test_output_limit_stops_flood_and_bounds_files(self):
        self.reserve()
        with patch('src.guardian.launcher.MAX_OUTPUT', 512):
            result = self.execute('sys.stderr.write("x"*10000)\nsys.stderr.flush()\ntime.sleep(10)\n')
        self.assertEqual(result['reason'], 'output_limit')
        self.assertTrue(result['output_truncated'])
        directory = self.root / result['output_directory']
        self.assertLessEqual(sum((directory / name).stat().st_size for name in ('stdout.jsonl', 'stderr.log')), 512)

    def test_oversized_event_fails_and_stops_child(self):
        self.reserve()
        with patch('src.guardian.launcher.MAX_LINE', 128):
            result = self.execute('print("x"*1000, flush=True)\ntime.sleep(10)\n')
        self.assertEqual(result['state'], 'FAILED')
        self.assertIn('line limit', result['reason'])

    def test_policy_drift_and_oversized_task_do_not_claim(self):
        self.reserve()
        with self.assertRaises(SupervisionError):
            self.launcher.execute(self.run_id, 'x' * 16385)
        self.routing['max_escalations_per_work_item'] = 0
        self.router.configure(self.routing)
        with self.assertRaisesRegex(SupervisionError, 'stale'):
            self.launcher.execute(self.run_id, 'Synthetic task')
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0)

    def test_missing_project_instructions_prevent_launch(self):
        self.reserve()
        (self.root / 'PROJECT_CONFIG.md').unlink()
        with self.assertRaisesRegex(SupervisionError, 'Missing project instructions'):
            self.launcher.execute(self.run_id, 'Synthetic task')
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0)

    def test_invalid_usage_is_not_recorded_as_measured_tokens(self):
        self.reserve()
        result = self.execute('print(\'{"type":"turn.completed","usage":{"input_tokens":-1,"output_tokens":true,"unknown":"secret"}}\')\n')
        self.assertEqual(result['state'], 'COMPLETED')
        self.assertIsNone(result['usage'])

    def test_argument_arrays_apply_explicit_settings_without_bypass(self):
        for provider in ('codex', 'claude'):
            plan = {'requested': {'provider': provider, 'model': 'model;$literal', 'effort': 'high'}}
            adapter = {'content': 'developer_instructions="Role instruction"' if provider == 'codex' else '---\ntools: Read, Bash\nmodel: inherit\n---\nRole instruction'}
            command = command_for(plan, adapter, '/fake/tool', evidence_paths=['docs/report.md'])
            self.assertIn('model;$literal', command)
            self.assertIn('high', ' '.join(command))
            self.assertFalse(any('bypass' in argument or 'skip-permissions' in argument for argument in command))
            if provider == 'claude':
                self.assertEqual(command[command.index('--tools') + 1], 'Read,Bash')
                self.assertIn('--strict-mcp-config', command)
                allowed = command[command.index('--allowedTools') + 1:command.index('--append-system-prompt')]
                self.assertEqual(allowed, ['Edit(docs/report.md)', 'Write(docs/report.md)'])
                self.assertNotIn('--allowedTools', command_for(plan, adapter, '/fake/tool'))
                scoped = command_for(plan, adapter, '/fake/tool', evidence_paths=['docs/report.md'], write_scopes=['src/feature/**'])
                self.assertEqual(scoped[scoped.index('--allowedTools') + 1:scoped.index('--append-system-prompt')],
                                 ['Edit(docs/report.md)', 'Write(docs/report.md)', 'Edit(src/feature/**)', 'Write(src/feature/**)'])
                for bad in (['../x/**'], ['/abs/**'], ['C:/x/**'], ['.git/**'], ['.agent-runtime/**'], ['src/**'] * 2, ['a'] * 9, ['src/$(x)']):
                    with self.subTest(scope=bad), self.assertRaises(SupervisionError):
                        command_for(plan, adapter, '/fake/tool', write_scopes=bad)

    def test_write_scopes_are_validated_recorded_and_passed_to_the_claude_child(self):
        self.reserve('claude')
        with self.assertRaisesRegex(SupervisionError, 'workspace-relative'):
            self.launcher.execute(self.run_id, 'Scoped task', self.fake('pass\n'), evidence_paths=['docs/report.md'], write_scopes=['../escape/**'])
        self.assertEqual(self.controller.db.execute('SELECT COUNT(*) FROM executions').fetchone()[0], 0, 'Invalid scopes must not claim')
        result = self.launcher.execute(self.run_id, 'Scoped task', self.fake(
            'allowed=sys.argv[sys.argv.index("--allowedTools")+1:sys.argv.index("--append-system-prompt")]\n'
            'assert "Edit(src/feature/**)" in allowed and "Edit(docs/report.md)" in allowed, allowed\n'
            'open("docs/report.md","w").write("Scoped report")\n'
            'print(json.dumps({"type":"result","subtype":"success","is_error":False}))\n'),
            evidence_paths=['docs/report.md'], write_scopes=['src/feature/**'])
        self.assertEqual(result['state'], 'COMPLETED', result)
        self.assertEqual(result['write_scopes'], ['src/feature/**'])

    def test_cli_fake_codex_launch_and_persisted_observation(self):
        # Exercise public commands across independent controller processes.
        workspace = self.root / 'project'
        workspace.mkdir()
        self.instructions(workspace)
        fake_executable(self.root / 'codex', 'open("docs/report.md","w").write("Synthetic final report")\nprint(\'{"type":"turn.completed"}\')\n')
        task = self.root / 'task.txt'
        task.write_text('Synthetic task only')
        environment = dict(os.environ, PATH=str(self.root) + os.pathsep + os.environ['PATH'])
        def cli(*args):
            return subprocess.run([sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(workspace), *args],
                                  env=environment, capture_output=True, text=True, timeout=10)
        for args in [('init', '--policy', str(ROOT / 'examples/guardian/policy.json')),
                     ('configure-routing', '--input', str(ROOT / 'examples/guardian/routing.json')),
                     ('plan-runtime', '--assignment', str(ROOT / 'examples/guardian/assignment.json')),
                     ('launch', '--run', self.run_id, '--task', str(task), '--evidence', 'docs/report.md'),
                     ('show-execution', '--run', self.run_id)]:
            result = cli(*args)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['state'], 'COMPLETED')
        sequence = json.loads(result.stdout)['final_evidence_sequence']
        result = cli('confirm-progress', '--run', self.run_id, '--sequence', str(sequence), '--outcome', 'synthetic-report-verified', '--verifier', 'coordinator')
        self.assertEqual(result.returncode, 0, result.stderr)
        result = cli('accept-completion', '--run', self.run_id, '--verifier', 'coordinator', '--criterion', self.assignment['acceptance_criteria'][0])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)['handoff_accepted'])
        self.assertFalse(json.loads(result.stdout)['design_approved'])
        self.assertNotEqual(cli('launch', '--run', self.run_id, '--task', str(task)).returncode, 0)


if __name__ == '__main__':
    unittest.main()
