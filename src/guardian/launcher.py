# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Foreground, single-host execution of an explicitly reserved runtime plan."""

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import tomllib

from . import compat
from .claude_host import DEFAULT_MAX_TURNS, INTERRUPT_SECONDS, STREAMING_ARGS
from .controller import ACTIVE, encoded, require, text
from .routing import RuntimeRouter
from .monitor import Monitor
from .compaction import Compaction, fingerprint as compaction_fingerprint
from .recovery import ContextRecovery

# Claude's exec stream carries whole tool results in one line; both bounds still fail closed.
MAX_OUTPUT = 64 * 1024 * 1024
MAX_LINE = 1024 * 1024
# `host` dispatches to the provider's bridge; `app-server` is the historical Codex-only alias.
HOST_TRANSPORTS = {'app-server', 'host'}
BRIDGES = {'codex': 'scripts/codex_host.py', 'claude': 'scripts/claude_host.py'}


def token_usage(value):
    """Retain only reported, finite counters; never estimate missing usage."""
    if not isinstance(value, dict):
        return None
    fields = ('input_tokens', 'output_tokens', 'cached_input_tokens',
              'cache_read_input_tokens', 'cache_creation_input_tokens')
    result = {key: value[key] for key in fields if type(value.get(key)) is int and 0 <= value[key] < 2**63}
    return result or None


def preservation_instructions(compaction):
    preservation = ''
    if compaction and compaction.get('preserved_handoff'):
        preservation = ('\nMaintain the assigned compaction handoff at ' + json.dumps(compaction['preserved_handoff']['handoff_ref']['path']) +
                        ' at safe task boundaries. Preserve decisions, exact governing revisions, open findings, evidence references, and the next action. '
                        'After compaction re-read and verify these sources. A summary is not audit evidence or approval. '
                        'Do not compact repeatedly without usable context recovery; preserve a checkpoint instead.\n')
    return preservation


def claude_adapter(adapter):
    """Split a rendered Claude adapter into its explicit tool names and instruction body."""
    _, header, instructions = adapter['content'].split('---', 2)
    tools = [line.split(':', 1)[1].strip() for line in header.splitlines() if line.startswith('tools:')]
    require(len(tools) == 1 and bool(tools[0]), 'Claude adapter requires an explicit tool list')
    return [name.strip() for name in tools[0].split(',') if name.strip()], instructions.strip()


def validate_write_scopes(scopes):
    """Workspace-relative gitignore-style patterns a Claude specialist may edit beyond its evidence.

    Scopes are explicit coordinator authority, not hashed evidence: they are recorded on the
    observation and translated into `Edit(...)`/`Write(...)` rules. Codex keeps its own
    workspace-write sandbox, so scopes do not narrow or widen it.
    """
    scopes = list(scopes or [])
    require(len(scopes) <= 8 and len(set(scopes)) == len(scopes), 'Declare at most eight distinct write scopes')
    for scope in scopes:
        text(scope, 'write scope', 256)
        parts = Path(scope.replace('\\', '/')).parts
        require(not Path(scope).is_absolute() and not scope.startswith(('/', '~', '//')) and ':' not in scope and
                '..' not in parts and parts and parts[0] not in {'.git', '.agent-runtime', '.claude', '.codex'} and
                all(c.isalnum() or c in '/_-.*?[]!' for c in scope),
                'Write scopes must be workspace-relative patterns outside runtime and Git metadata: ' + scope)
    return scopes


def command_for(plan, adapter, executable, compaction=None, evidence_paths=(), write_scopes=()):
    """Build argument arrays; never enable permission bypass or implicit fallback.

    `evidence_paths` are the declared workspace-relative final outputs and `write_scopes`
    the explicitly authorized edit patterns. For Claude they become the only file-write
    rules granted on the command line, so the authorization travels with the assignment
    instead of depending on workspace trust.
    """
    requested = plan['requested']
    preservation = preservation_instructions(compaction)
    if requested['provider'] == 'codex':
        instructions = tomllib.loads(adapter['content'])['developer_instructions'] + preservation
        command = [executable, 'exec', '--json', '--sandbox', 'workspace-write',
                   '-c', 'approval_policy="never"', '-c', 'developer_instructions=' + json.dumps(instructions)]
        if requested['model'] is not None:
            command += ['--model', requested['model'], '-c', 'model_reasoning_effort=' + json.dumps(requested['effort'])]
        return command + (compaction['native_args'] if compaction else []) + ['-']
    tools, instructions = claude_adapter(adapter)
    # The CLI documents "Bash,Edit,Read"; the adapter keeps readable spacing.
    command = [executable, '--print', '--output-format', 'stream-json', '--verbose',
               '--permission-mode', 'manual', '--permission-prompts', 'none', '--strict-mcp-config',
               '--tools', ','.join(tools)]
    grants = [*evidence_paths, *validate_write_scopes(write_scopes)]
    if grants:
        # Edit rules govern every built-in file-writing tool; Write is listed for clarity.
        command += ['--allowedTools', *(kind + '(' + path + ')' for path in grants for kind in ('Edit', 'Write'))]
    command += ['--append-system-prompt', instructions + preservation]
    if requested['model'] is not None:
        command += ['--model', requested['model'], '--effort', requested['effort']]
    return command + (compaction['native_args'] if compaction else [])


class Launcher:
    """Trusted local runner. Role write boundaries remain coordinator obligations."""

    def __init__(self, controller, repository):
        self.controller = controller
        self.db = controller.db
        self.router = RuntimeRouter(controller)
        self.repository = Path(repository)
        self.db.execute('''CREATE TABLE IF NOT EXISTS executions(
            run_id TEXT PRIMARY KEY REFERENCES runs(id), observation TEXT NOT NULL)''')

    def observation(self, run_id):
        row = self.db.execute('SELECT observation FROM executions WHERE run_id=?', (run_id,)).fetchone()
        require(row is not None, 'No launcher observation for this run')
        return json.loads(row['observation'])

    def save(self, observation):
        self.db.execute('UPDATE executions SET observation=? WHERE run_id=?',
                        (encoded(observation), observation['run_id']))

    def emit(self, run_id, state=None, evidence=None):
        with self.controller.transaction():
            run = self.controller.run(run_id)
            if run['state'] not in ACTIVE:
                return False
            event = dict(v=1, run_id=run_id, sequence=run['sequence'] + 1,
                         event_type='state' if state else 'pulse', state=state or run['state'])
            if evidence:
                event.update(activity_id='final-artifacts', evidence_refs=evidence)
            return self.controller.ingest(event, 'runner', fresh=True)

    def execute(self, run_id, task, executable=None, evidence_paths=None, context_window_tokens=None, compaction_handoff=None,
                transport='exec', write_scopes=None, compaction_host=False, context_source='external'):
        require(transport in {'exec', *HOST_TRANSPORTS}, 'Unknown launcher transport')
        write_scopes = validate_write_scopes(write_scopes)
        monitor = Monitor(self.controller)
        if not monitor.status()['admission']:
            monitor.checkpoint_if_safe()
        monitor.admit()
        require(isinstance(task, str) and 0 < len(task.encode()) <= 16 * 1024, 'Task must contain 1..16384 bytes')
        plan = self.router.get_plan(run_id)
        monitor.admit(plan['requested']['provider'])
        provider = plan['requested']['provider']
        hosted = transport in HOST_TRANSPORTS
        require(context_source in {'external', 'codex-native'}, 'Unknown context source')
        context_version = None
        if context_source == 'codex-native':
            require(hosted and provider == 'codex', 'Native context reporting requires Codex host transport')
            from .native_context import native_context_version
            context_version = native_context_version(executable or provider)
        require(transport != 'app-server' or provider == 'codex', 'App Server transport supports only Codex')
        adapter = self.router.render_adapter(run_id, self.repository)
        compactor = Compaction(self.controller)
        recovery = ContextRecovery(self.controller).validate_plan(plan, transport)
        run_seconds = recovery['max_seconds'] if recovery else self.controller.policy.run_seconds
        compaction = (dict(role=plan['role'], provider=provider, mode='DISABLED', native_args=[], confirmed=None,
                          policy_fingerprint=compaction_fingerprint(compactor.policy())) if recovery else
                      compactor.native_plan(plan['role'], plan['requested']['provider'], context_window_tokens))
        require(type(compaction_host) is bool, 'Invalid compaction host option')
        require(not compaction_host or hosted and provider == 'codex' and
                compaction['mode'] == 'NATIVE_REQUESTED' and not recovery,
                'Compaction host requires configured Codex host transport without context recovery')
        if compaction['mode'] == 'NATIVE_REQUESTED':
            require(compaction_handoff is not None, 'Persist a compaction handoff before launching with role compaction enabled')
            compaction['preserved_handoff'] = compactor.handoff(compaction_handoff, plan['role'], run_id)
            if plan['requested']['provider'] == 'claude':
                override = os.environ.get('CLAUDE_CODE_AUTO_COMPACT_WINDOW')
                require(override is None or override == str(compaction['threshold_tokens']), 'Claude environment overrides the requested compaction window; reconcile it before launch')
        required = ('AGENTS.md', 'PROJECT_CONFIG.md', 'docs/agents/README.md',
                    'docs/agents/runtime-policy.md', 'docs/documentation-rules.md',
                    'docs/agents/' + plan['role'] + '.md')
        for name in required:
            require((self.controller.workspace / name).is_file(), 'Missing project instructions: ' + name)
        initial_evidence = self.controller.snapshot_evidence(evidence_paths if evidence_paths is not None else [], allow_missing=True)
        # Reject an oversized final event before consuming a process attempt.
        probe = dict(v=1, run_id=run_id, sequence=2**63 - 1, event_type='state', state='COMPLETED',
                     activity_id='final-artifacts', evidence_refs=[dict(item, sha256='0' * 64) for item in initial_evidence])
        require(len(encoded(probe).encode()) <= 2048, 'Final evidence exceeds terminal event payload limit')
        provider_command = command_for(plan, adapter, executable or provider, compaction,
                                       [item['path'] for item in initial_evidence], write_scopes)
        command = provider_command
        if hosted:
            command = [sys.executable, str(self.repository / BRIDGES[provider]), '--executable', executable or provider]
        # Claim once, before process creation. A crash cannot silently reuse a launch.
        observation = dict(v=1, run_id=run_id, state='CLAIMED', requested=plan['requested'],
                           confirmed={'model': None, 'effort': None}, usage=None, cost_usd=None,
                           exit_code=None, reason=None, pid=None, output_truncated=False,
                           acceptance='UNVERIFIED', supervision='foreground child process',
                           usage_scope='last provider terminal event; not a billing total',
                           initial_evidence=initial_evidence, final_evidence=[], final_evidence_sequence=None,
                           terminal_delivery='PENDING', compaction=compaction, transport=transport, write_scopes=write_scopes)
        if context_version:
            observation.update(context_source=context_source, native_context_version=context_version)
        with self.controller.transaction():
            require(compaction_fingerprint(compactor.policy()) == compaction['policy_fingerprint'], 'Compaction policy changed before launch claim')
            require(self.router.policy()[1] == plan['policy_fingerprint'], 'Policy changed before launch claim')
            ContextRecovery(self.controller).validate_plan(plan, transport)
            run = self.controller.run(run_id)
            require(run['state'] == 'STARTING', 'Only a reserved STARTING run can be launched')
            require(run['clock_scope'] == self.controller.scope, 'Clock changed; reconcile the old reservation')
            require(self.controller.clock() - run['started'] < run_seconds, 'Reservation already exceeded its run limit')
            require(not self.db.execute('SELECT 1 FROM executions WHERE run_id=?', (run_id,)).fetchone(), 'Run already claimed; reconcile instead of relaunching')
            self.db.execute('INSERT INTO executions VALUES (?,?)', (run_id, encoded(observation)))
        process = None
        reader = compat.PipeReader()
        files = []
        try:
            directory = self.controller.workspace / '.agent-runtime/guardian/executions'
            for parent in (directory.parent.parent, directory.parent, directory):
                require(not parent.is_symlink(), 'Runtime storage cannot use symlinks')
            directory.mkdir(parents=True, exist_ok=True)
            directory /= hashlib.sha256(run_id.encode()).hexdigest()
            directory.mkdir(mode=0o700)  # Existing output is never overwritten.
            observation['output_directory'] = str(directory.relative_to(self.controller.workspace))
            prompt_data = {'assignment': {key: run[key] for key in ('id', 'work_id', 'task_id', 'role', 'target')},
                              'dependency_revisions': json.loads(run['dependencies']),
                              'acceptance_criteria': json.loads(run['criteria']),
                              'final_evidence_paths': [item['path'] for item in initial_evidence],
                              'compaction': compaction, 'task': task}
            if recovery:
                prompt_data['context_recovery'] = recovery
            if hosted:
                if provider == 'codex':
                    instructions = tomllib.loads(adapter['content'])['developer_instructions'] + preservation_instructions(compaction)
                else:
                    expected_tools, body = claude_adapter(adapter)
                    instructions = body + preservation_instructions(compaction)
                if recovery:
                    instructions += ('\nThis is one bounded recovery turn in a fresh conversation. '
                        'Before work, read the saved checkpoint, immutable source handoff, governing clauses, and unresolved findings '
                        'identified in context_recovery. Reconcile their meaning and revisions; preserve the source handoff. '
                        'Use its next action. Record incomplete checks and stop if reconciliation fails. '
                        'Do not retry, resume/fork old conversations, compact manually, delegate, or infer approval.\n')
                prompt_data['host_settings'] = dict(provider=provider, requested=plan['requested'], workspace=str(self.controller.workspace),
                    database=next(row['file'] for row in self.db.execute('PRAGMA database_list') if row['name'] == 'main'),
                    stop_file=str(directory / compat.STOP_REQUEST), instructions=instructions)
                if compaction_host:
                    prompt_data['host_settings']['compaction_host'] = True
                if context_version:
                    prompt_data['host_settings'].update(context_source=context_source, native_context_version=context_version)
                if provider == 'claude':
                    # The bridge prepends its own executable; the final instructions replace the
                    # exec prompt so recovery guidance reaches the model through the same channel.
                    arguments = provider_command[1:]
                    arguments[arguments.index('--append-system-prompt') + 1] = instructions
                    arguments += STREAMING_ARGS + ['--max-turns', str(DEFAULT_MAX_TURNS)]
                    prompt_data['host_settings'].update(arguments=arguments, expected_tools=expected_tools,
                                                        max_turns=DEFAULT_MAX_TURNS, interrupt_seconds=INTERRUPT_SECONDS)
            prompt = encoded(prompt_data)
            prompt_path = directory / 'prompt.json'
            with prompt_path.open('x', encoding='utf-8') as output:
                output.write(prompt)
            stdout = (directory / 'stdout.jsonl').open('xb')
            files.append(stdout)
            stderr = (directory / 'stderr.log').open('xb')
            files.append(stderr)
            with prompt_path.open('rb') as input_file:
                process = compat.popen(command, cwd=self.controller.workspace, stdin=input_file,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            observation.update(state='RUNNING', pid=process.pid)
            self.save(observation)
            self.emit(run_id, 'WORKING')
            for stream, log in ((process.stdout, stdout), (process.stderr, stderr)):
                reader.register(stream, log)
            total = 0
            pending = b''
            success = False
            provider_failed = False
            last_pulse = time.monotonic()
            drain_deadline = None
            last_monitor_check = 0
            interval = min(30, self.controller.policy.liveness_seconds / 3,
                           self.controller.policy.run_seconds / 3, self.controller.policy.progress_seconds / 3)
            while reader.open or process.poll() is None:
                if compat.stop_requested(directory / compat.LAUNCH_STOP_REQUEST):
                    observation['reason'] = 'operator_interrupt'
                    break
                run = self.controller.run(run_id)
                now = self.controller.clock()
                if compactor.blocked(run_id=run_id):
                    observation['reason'] = 'compaction_checkpoint'
                    break
                if time.monotonic() - last_monitor_check >= 1:
                    pressure = monitor.status()
                    last_monitor_check = time.monotonic()
                    if pressure['stop_active']:
                        if drain_deadline is None:
                            drain_deadline = time.monotonic() + pressure['drain_seconds']
                            observation['checkpoint_trigger'] = pressure
                            monitor.checkpoints.set_meta('checkpoint_requested', pressure)
                        if pressure['stage'] == 'EMERGENCY' or time.monotonic() >= drain_deadline:
                            observation['reason'] = 'quota_or_context_checkpoint'
                            break
                if run['state'] not in ACTIVE:
                    observation['reason'] = 'ledger_terminal'
                    break
                if now - run['started'] >= run_seconds:
                    observation['reason'] = 'run_timeout'
                    break
                if now - run['progress_at'] >= self.controller.policy.progress_seconds:
                    observation['reason'] = 'progress_timeout'
                    break
                if time.monotonic() - last_pulse >= interval:
                    self.emit(run_id)
                    last_pulse = time.monotonic()
                for stream, log, chunk in reader.read(min(0.1, interval)):
                    if not chunk:
                        continue  # EOF; the reader already closed and dropped the stream.
                    allowed = min(len(chunk), max(0, MAX_OUTPUT - total))
                    log.write(chunk[:allowed])
                    total += len(chunk)
                    if total > MAX_OUTPUT:
                        observation.update(reason='output_limit', output_truncated=True)
                        break
                    if stream is process.stdout:
                        pending += chunk
                        while b'\n' in pending:
                            line, pending = pending.split(b'\n', 1)
                            require(len(line) <= MAX_LINE, 'Provider event exceeds the line limit')
                            try:
                                event = json.loads(line)
                            except (ValueError, UnicodeError, RecursionError):
                                continue  # Diagnostics are retained but do not count as results.
                            if not isinstance(event, dict):
                                continue
                            if hosted and event.get('type') == 'guardian.host':
                                host = event.get('host')
                                require(isinstance(host, dict) and host.get('run_id') == run_id, 'Host observation must match its assignment')
                                observation['host'] = host
                                observation['confirmed'] = host['confirmed']
                            if hosted and event.get('type') == 'guardian.checkpoint':
                                reason = 'app_server_checkpoint' if transport == 'app-server' else 'host_checkpoint'
                                observation['reason'] = reason
                                monitor.checkpoints.set_meta('checkpoint_requested', {'stage': 'CHECKPOINT', 'reason': reason, 'run_id': run_id,
                                    'detail': str(event.get('detail') or event.get('reason'))[:128]})
                            if plan['requested']['provider'] == 'codex':
                                if event.get('type') == 'turn.completed':
                                    success = True
                                    observation['usage'] = token_usage(event.get('usage'))
                                provider_failed |= event.get('type') in ('turn.failed', 'error')
                            else:
                                if event.get('type') == 'system' and event.get('subtype') == 'init':
                                    model = event.get('model')
                                    if isinstance(model, str) and len(model) <= 256:
                                        observation['confirmed']['model'] = model
                                if event.get('type') == 'result':
                                    success = event.get('subtype') == 'success' and event.get('is_error') is False
                                    provider_failed |= not success or bool(event.get('permission_denials'))
                                    observation['usage'] = token_usage(event.get('usage'))
                                    cost = event.get('total_cost_usd')
                                    if type(cost) in (int, float) and 0 <= cost < float('inf'):
                                        observation['cost_usd'] = cost
                        require(len(pending) <= MAX_LINE, 'Provider event exceeds the line limit')
                if observation['reason']:
                    break
            if observation['reason']:
                observation['state'] = 'INTERRUPTED'
            else:
                observation['exit_code'] = process.wait(timeout=1)
                observation['state'] = 'COMPLETED' if process.returncode == 0 and success and not provider_failed else 'FAILED'
                observation['reason'] = 'provider_result' if success and not provider_failed else 'missing_or_failed_result'
        except KeyboardInterrupt:
            observation.update(state='INTERRUPTED', reason='operator_interrupt')
        except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
            observation.update(state='FAILED', reason=type(error).__name__ + ': ' + str(error)[:512])
        finally:
            # Only the process tree created by this invocation is a cancellation target.
            if process is not None:
                if hosted and process.poll() is None:
                    # Cooperative stop request: the bridge polls this file and asks the
                    # native host for a bounded turn interruption before cleanup.
                    try:
                        compat.request_stop(directory, observation['reason'] or 'launcher_cleanup')
                        process.wait(timeout=1 if provider == 'codex' else INTERRUPT_SECONDS + 1)
                    except (OSError, subprocess.TimeoutExpired):
                        pass
                compat.stop_tree(process)
                observation['exit_code'] = process.returncode
                for stream in (process.stdout, process.stderr):
                    if stream and not stream.closed:
                        stream.close()
            if hosted:
                host = monitor.checkpoints.meta('native_host:' + run_id)
                if host:
                    observation['host'] = host
                    observation['confirmed'] = host['confirmed']
            reader.close()
            for output in files:
                output.close()
            if recovery:
                try:
                    ContextRecovery(self.controller).verify_sources(recovery)
                    observation['context_recovery_sources_preserved'] = True
                except (ValueError, OSError) as error:
                    observation.update(state='FAILED', reason='recovery_source_error: ' + str(error)[:512],
                                       context_recovery_sources_preserved=False)
            # Capture only declared outputs, after the owned process group has stopped.
            if observation['state'] == 'COMPLETED' and initial_evidence:
                try:
                    final = self.controller.snapshot_evidence([item['path'] for item in initial_evidence])
                    require(all(old['sha256'] != new['sha256'] for old, new in zip(initial_evidence, final)),
                            'Declared final evidence must be created or changed during the run')
                    observation['final_evidence'] = final
                except (ValueError, OSError) as error:
                    observation.update(state='FAILED', reason='final_evidence_error: ' + str(error)[:512])
            if recovery and observation['state'] != 'COMPLETED':
                monitor.checkpoints.set_meta('checkpoint_requested', dict(stage='CHECKPOINT',
                    reason='bounded_context_recovery_failed', run_id=run_id))
            if 'output_directory' in observation:
                # Keep the terminal observation even if ledger delivery fails.
                (directory / 'result.json').write_text(encoded(observation), encoding='utf-8')
            with self.controller.transaction():
                if observation['final_evidence']:
                    delivery = self.emit(run_id, observation['state'], evidence=observation['final_evidence'])
                else:
                    delivery = self.emit(run_id, observation['state'])
                observation['terminal_delivery'] = 'DELIVERED' if delivery else 'ALREADY_TERMINAL'
                if not delivery:
                    observation.update(state=self.controller.run(run_id)['state'], reason='ledger_terminal')
                if delivery and observation['final_evidence']:
                    observation['final_evidence_sequence'] = delivery['sequence']
                self.save(observation)
            if 'output_directory' in observation:
                (directory / 'result.json').write_text(encoded(observation), encoding='utf-8')
            if monitor.binding:
                checkpoint = monitor.checkpoint_if_safe()
                if checkpoint:
                    observation['checkpoint'] = checkpoint
                    self.save(observation)
        return observation
