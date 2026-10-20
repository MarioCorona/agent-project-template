"""Public-CLI lifecycle with fake models and real temporary local Git remotes."""

import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

from src.guardian import Controller
from src.guardian.checkpoint import START, END

ROOT = Path(__file__).resolve().parents[1]
FINDING = 'clause:cancel/missing-boundary-check'
NEXT_ACTION = 'Re-read the cancellation clause and inspect the unresolved boundary finding.'

FAKE_CODEX = '''import json, os
from pathlib import Path
import time

payload = json.load(__import__('sys').stdin)
assert payload['assignment']['role'] == 'lld-auditor'
assert 'model_auto_compact_token_limit=150000' in __import__('sys').argv
if payload['assignment']['id'].endswith('-resume'):
    # A fresh process must recover the durable handoff before producing a result.
    for name in ('AGENTS.md', 'CLAUDE.md', 'docs/operations/guardian/RESUME.md'):
        assert 'Re-read the cancellation clause' in Path(name).read_text()
    assert 'missing-boundary-check' in Path('docs/audits/pending.md').read_text()
    Path('docs/report.md').write_text('Synthetic review evidence: boundary finding inspected.\\n')
    print(json.dumps({'type': 'turn.completed'}), flush=True)
else:
    Path('src/work.py').write_text('# Partial work preserved before interruption.\\n')
    marker = Path(os.environ['GUARDIAN_TEST_READY'])
    temporary = marker.with_suffix('.tmp')
    temporary.write_text(json.dumps({'pid': os.getpid()}))
    temporary.replace(marker)
    time.sleep(20)
    # Reaching this statement means interruption did not stop the writer.
    Path('src/work.py').write_text('# ERROR: writer survived the checkpoint.\\n')
'''


class LifecycleTests(unittest.TestCase):
    def test_shared_quota_interruption_push_and_fresh_process_continuation(self):
        self.lifecycle('quota')

    def test_specialist_compaction_checkpoint_push_and_fresh_process_continuation(self):
        self.lifecycle('compaction')

    def lifecycle(self, trigger):
        with TemporaryDirectory() as directory:
            base = Path(directory)
            project = base / 'project'
            project.mkdir()
            binary = base / 'bin'
            binary.mkdir()
            fake = binary / 'codex'
            fake.write_text('#!' + sys.executable + '\n' + FAKE_CODEX)
            fake.chmod(0o700)
            ready = base / 'ready.json'
            env = dict(os.environ, PATH=str(binary) + os.pathsep + os.environ.get('PATH', ''),
                       GUARDIAN_TEST_READY=str(ready), GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                       GIT_ALLOW_PROTOCOL='file')
            command = [sys.executable, str(ROOT / 'scripts/guardian.py'), '--workspace', str(project)]

            def git(*args):
                result = subprocess.run(['git', *args], cwd=project, env=env, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout.strip()

            def write(name, content):
                path = project / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
                return path

            def data(name, value):
                path = base / name
                path.write_text(json.dumps(value))
                return str(path)

            def cli(*args, success=True):
                result = subprocess.run(command + list(args), env=env, capture_output=True, text=True, timeout=10)
                if success:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    return json.loads(result.stdout)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                return result

            def snapshot():
                # Open a new controller every time to prove durable state, not object memory.
                controller = Controller(project / '.agent-runtime/guardian/state.sqlite', project)
                try:
                    return {table: [dict(row) for row in controller.db.execute('SELECT * FROM ' + table + ' ORDER BY rowid')]
                            for table in ('work', 'runs', 'findings', 'progress', 'compaction_sessions')}
                finally:
                    controller.close()

            git('init', '--initial-branch=main')
            git('config', 'user.name', 'Synthetic Lifecycle Test')
            git('config', 'user.email', 'test@example.invalid')
            git('config', 'commit.gpgsign', 'false')
            git('config', 'core.hooksPath', str(base / 'no-hooks'))
            remote = base / 'remote.git'
            subprocess.run(['git', 'init', '--bare', '--initial-branch=main', str(remote)],
                           env=env, capture_output=True, check=True, timeout=10)
            git('remote', 'add', 'origin', str(remote))
            for name in ('AGENTS.md', 'CLAUDE.md', 'PROJECT_CONFIG.md', 'docs/agents/README.md',
                         'docs/agents/runtime-policy.md', 'docs/agents/lld-auditor.md', 'docs/documentation-rules.md'):
                write(name, '# Synthetic Project Instructions\n\nPreserve existing instructions.\n')
            write('.gitignore', '.agent-runtime/\n')
            write('src/work.py', '# Work not started.\n')
            write('src/unrelated.py', '# Original user content.\n')
            write('docs/design/lld/LLD-01-cancellation.md', '# Cancellation Contract\n\nInspect the boundary check.\n')
            write('docs/audits/pending.md', '# Open Findings\n\n' + FINDING + '\n')
            git('add', '.')
            git('commit', '-m', 'test: initialize isolated lifecycle project')
            original = git('rev-parse', 'HEAD')
            write('src/unrelated.py', '# Unrelated user edit must stay local.\n')

            cli('init', '--policy', str(ROOT / 'examples/guardian/policy.json'))
            cli('configure-routing', '--input', str(ROOT / 'examples/guardian/routing.json'))
            policy = json.loads((ROOT / 'examples/guardian/monitor-policy.json').read_text())
            # Keep both recovery observations and hysteresis; shorten only the synthetic wait.
            policy['resume_seconds'] = 1
            binding = dict(v=1, registry=str(base / 'account.sqlite'), account_scope='synthetic-lifecycle',
                           provider='external', policy=policy, auto_checkpoint=True, drain_seconds=0,
                           git=dict(commit=True, push=True, remote='origin', branch='main'))
            cli('configure-monitor', '--input', data('binding.json', binding))
            cli('configure-compaction', '--input', str(ROOT / 'examples/guardian/compaction-policy.json'))
            reset = int(time.time()) + 604800

            def quota(sequence, used):
                sample = dict(v=1, sequence=sequence, exhausted=False,
                              windows=[dict(bucket='shared-account', duration_minutes=10080,
                                            resets_at=reset, used_percent=used)])
                return cli('observe-quota', '--input', data('sample.json', sample), '--fresh')

            quota(1, 20)
            cli('observe-context', '--session', 'context-before', '--sequence', '1', '--remaining', '60')
            assignment = json.loads((ROOT / 'examples/guardian/assignment.json').read_text())
            assignment['target_revision'] = original
            assignment['dependency_revisions'] = {'HLD': original}
            run = assignment['run_id']
            cli('plan-runtime', '--assignment', data('assignment.json', assignment))
            handoff = json.loads((ROOT / 'examples/guardian/compaction-handoff.json').read_text())
            handoff.update(governing_revisions={'target': original, 'dependency:HLD': original},
                           open_findings=[FINDING], next_action=NEXT_ACTION)
            evidence = project / 'docs/design/lld/LLD-01-cancellation.md'
            handoff['evidence_refs'] = [dict(path=str(evidence.relative_to(project)),
                                           sha256=hashlib.sha256(evidence.read_bytes()).hexdigest())]
            write('docs/handoff.json', json.dumps(handoff))
            record = dict(v=1, task='Audit the cancellation contract', phase='Review incomplete',
                          unfinished=FINDING + ' remains unresolved.', next_action=NEXT_ACTION,
                          validation='NOT RUN: boundary verification. No completion or approval.',
                          owned_paths=['src/work.py', 'docs/handoff.json', 'docs/audits/pending.md'])
            cli('save-work', '--input', data('record.json', record))
            # Seed an actual open ledger finding before the launcher establishes WORKING state.
            event = dict(v=1, run_id=run, sequence=1, event_type='milestone', state='STARTING',
                         activity_id='initial-finding', finding_fingerprints=[FINDING], evidence_refs=[])
            cli('event', '--input', data('finding.json', event), '--source', 'agent')
            before = snapshot()
            task = data('task.json', {'instruction': 'Perform the assigned synthetic review only.'})
            launch_args = ['launch', '--run', run, '--task', task, '--context-window-tokens', '200000',
                           '--compaction-handoff', 'docs/handoff.json', '--evidence', 'docs/report.md']
            process = subprocess.Popen(command + launch_args, env=env, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 5
                while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(ready.exists(), 'Fake model did not reach the synchronized write boundary')
                pid = json.loads(ready.read_text())['pid']
                self.assertIsNone(process.poll(), 'Launcher ended before the pressure signal')
                if trigger == 'quota':
                    signal_result = quota(2, 95)
                    self.assertEqual(signal_result['checkpoint']['phase'], 'WAITING_FOR_RUNNERS')
                else:
                    # Demonstrate one useful compaction, then hit the independent 80% fallback.
                    request = cli('request-compaction', '--context-session', 'specialist-before', '--role', 'lld-auditor',
                                  '--run', run, '--sequence', '1', '--used-tokens', '150000',
                                  '--context-window-tokens', '200000', '--safe-point', '--handoff', 'docs/handoff.json')
                    self.assertEqual(request['action'], 'COMPACT')
                    confirmed = cli('confirm-compaction', '--context-session', 'specialist-before',
                                    '--request', request['pending']['request_id'], '--sequence', '2',
                                    '--used-tokens', '100000', '--revalidated')
                    self.assertEqual(confirmed['action'], 'CONTINUE')
                    signal_result = cli('request-compaction', '--context-session', 'specialist-before', '--role', 'lld-auditor',
                                        '--run', run, '--sequence', '3', '--used-tokens', '160000',
                                        '--context-window-tokens', '200000')
                    self.assertEqual(signal_result['action'], 'CHECKPOINT')
                stdout, stderr = process.communicate(timeout=8)
                # An interrupted launch deliberately has a nonzero CLI exit status.
                self.assertEqual(process.returncode, 1, stderr or stdout)
                result = json.loads(stdout)
            finally:
                if process.poll() is None:
                    process.send_signal(signal.SIGINT)
                    try:
                        process.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        if ready.exists():
                            try:
                                os.killpg(json.loads(ready.read_text())['pid'], signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                        process.kill()
                        process.communicate(timeout=2)
            self.assertEqual(result['state'], 'INTERRUPTED', result)
            self.assertEqual(result['reason'], 'compaction_checkpoint' if trigger == 'compaction' else 'quota_or_context_checkpoint')
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)
            receipt = result['checkpoint']
            self.assertEqual(receipt['phase'], 'PUSHED', receipt)
            self.assertTrue(receipt['push_verified'])
            self.assertEqual(receipt['model_calls'], 0)
            self.assertEqual(git('ls-remote', 'origin', 'refs/heads/main').split()[0], receipt['commit'])
            self.assertEqual(git('rev-parse', 'HEAD'), receipt['commit'])
            self.assertEqual(git('rev-list', '--count', 'HEAD'), '2')
            self.assertIn('Partial work preserved', git('show', 'HEAD:src/work.py'))
            self.assertNotIn('Unrelated user edit', git('show', 'HEAD:src/unrelated.py'))
            self.assertIn('Unrelated user edit', (project / 'src/unrelated.py').read_text())
            self.assertNotIn('.agent-runtime', git('ls-tree', '-r', '--name-only', 'HEAD'))
            summaries = []
            for name in ('AGENTS.md', 'CLAUDE.md'):
                content = (project / name).read_text()
                self.assertTrue(content.startswith('# Synthetic Project Instructions'))
                self.assertEqual(content.count(START), 1)
                block = content.split(START)[1].split(END)[0]
                summary = json.loads(block.split('```json\n')[1].split('```')[0])
                summaries.append(summary)
                self.assertEqual(summary['checkpoint_id'], receipt['checkpoint_id'])
                self.assertEqual(summary['next_action'], NEXT_ACTION)
                self.assertIn(FINDING, summary['unfinished'])
                self.assertIn('NOT RUN', summary['validation'])
            self.assertEqual(summaries[0], summaries[1])
            saved = (project / 'docs/operations/guardian/RESUME.md').read_text()
            self.assertIn(FINDING, saved)
            self.assertIn('INTERRUPTED', saved)
            stopped = snapshot()
            self.assertEqual(stopped['work'], before['work'])
            self.assertEqual(stopped['findings'], before['findings'])
            self.assertEqual(stopped['progress'], [])
            self.assertEqual(stopped['runs'][0]['accepted'], 0)
            if trigger == 'compaction':
                self.assertEqual(json.loads(stopped['compaction_sessions'][0]['data'])['attempts'], 1)
            self.assertFalse(cli('inspect-monitor')['admission'])
            # Blocked planning must not consume a reservation or erase the original attempt.
            resumed = dict(assignment, run_id=run + '-resume', task_id='fresh-context-review', agent_id='fresh-auditor')
            cli('plan-runtime', '--assignment', data('resume-assignment.json', resumed), success=False)
            self.assertEqual(snapshot()['work'], stopped['work'])
            cli('resume-project', '--reconciled', success=False)
            if trigger == 'quota':
                # A single healthy account observation must not reopen the latched gate.
                quota(3, 20)
                cli('resume-quota', '--reconciled', success=False)
                time.sleep(1.05)
                quota(4, 20)
                self.assertTrue(cli('resume-quota', '--reconciled')['admission'])
            else:
                cli('retire-compaction', '--context-session', 'specialist-before', success=False)
                retired = cli('retire-compaction', '--context-session', 'specialist-before', '--reconciled')
                self.assertEqual(retired['attempts_preserved'], 1)
                self.assertFalse(retired['design_approved'])
            cli('observe-context', '--session', 'context-after', '--sequence', '1', '--remaining', '80')
            self.assertFalse(cli('inspect-monitor')['admission'], 'Project reconciliation must remain explicit')
            self.assertTrue(cli('resume-project', '--reconciled')['admission'])
            self.assertEqual(snapshot()['findings'], before['findings'])
            self.assertEqual(snapshot()['work'], before['work'])
            cli('plan-runtime', '--assignment', str(base / 'resume-assignment.json'))
            handoff['run_id'] = resumed['run_id']
            write('docs/handoff.json', json.dumps(handoff))
            launch_args[2] = resumed['run_id']
            completed = cli(*launch_args)
            self.assertEqual(completed['state'], 'COMPLETED', completed)
            self.assertEqual(completed['acceptance'], 'UNVERIFIED')
            self.assertIsNone(completed['compaction']['confirmed'])
            continued = snapshot()
            self.assertEqual(continued['work'][0]['launches'], before['work'][0]['launches'] + 1)
            self.assertEqual(continued['work'][0]['reviews'], before['work'][0]['reviews'] + 1)
            for key in ('guardian_calls', 'recoveries'):
                self.assertEqual(continued['work'][0][key], before['work'][0][key])
            self.assertEqual(continued['findings'], before['findings'], 'Completion cannot silently resolve an open finding')
            cli('accept-completion', '--run', resumed['run_id'], '--verifier', 'coordinator',
                '--criterion', assignment['acceptance_criteria'][0], success=False)
            verified = cli('confirm-progress', '--run', resumed['run_id'], '--sequence', str(completed['final_evidence_sequence']),
                           '--outcome', 'boundary-inspected', '--verifier', 'coordinator', '--resolved-finding', FINDING)
            self.assertTrue(verified['progress_confirmed'])
            accepted = cli('accept-completion', '--run', resumed['run_id'], '--verifier', 'coordinator',
                           '--criterion', assignment['acceptance_criteria'][0])
            self.assertTrue(accepted['handoff_accepted'])
            self.assertFalse(accepted['design_approved'])
            final = snapshot()
            self.assertEqual(final['findings'][0]['resolved'], 1)
            self.assertEqual(final['runs'][0]['accepted'], 0)
            self.assertEqual(final['runs'][1]['accepted'], 1)
            self.assertEqual(len(final['progress']), 1)
            if trigger == 'compaction':
                old_context = json.loads(final['compaction_sessions'][0]['data'])
                self.assertTrue(old_context['retired'])
                self.assertEqual(old_context['attempts'], 1)
            self.assertEqual(git('rev-list', '--count', 'HEAD'), '2', 'Resume must not create an extra preservation commit')


if __name__ == '__main__':
    unittest.main()
