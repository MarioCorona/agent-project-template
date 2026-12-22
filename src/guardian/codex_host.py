# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Bounded stdio App Server client; model operations are always explicit."""

from collections import deque
import json
from pathlib import Path
import subprocess
import time

from . import compat
from .controller import encoded, require, text
from .native_context import native_context_sample

MAX_LINE = 64 * 1024
MAX_OUTPUT = 4 * 1024 * 1024


def identifier(value):
    return text(value, 'native identifier', 256)


def usage_sample(value):
    """Provider accounting is not an independently established occupancy measurement."""
    require(isinstance(value, dict), 'Invalid native token usage')
    result = {'occupied_tokens': None, 'occupancy_confirmed': False}
    for scope in ('last', 'total'):
        breakdown = value.get(scope)
        require(isinstance(breakdown, dict), 'Missing native usage scope')
        fields = ('inputTokens', 'outputTokens', 'cachedInputTokens', 'reasoningOutputTokens', 'totalTokens')
        require(all(type(breakdown.get(k)) is int and 0 <= breakdown[k] < 2**63 for k in fields), 'Invalid native usage counters')
        result[scope] = {k: breakdown[k] for k in fields}
    capacity = value.get('modelContextWindow')
    require(capacity is None or type(capacity) is int and 0 < capacity <= 10000000, 'Invalid native model capacity')
    result['model_context_window'] = capacity
    return result


class CodexAppServer:
    """One owned server, one thread, no reconnect, fallback, approval, or implicit turn."""

    def __init__(self, run_id, command=None, cwd=None, timeout=20, own_process_group=True):
        self.run_id = identifier(run_id)
        require(type(timeout) in (int, float) and 0 < timeout <= 120, 'Invalid App Server timeout')
        self.command = command or ['codex', 'app-server', '--stdio']
        self.cwd = Path(cwd if cwd is not None else Path.cwd()).resolve(strict=True)
        require(self.cwd.is_dir(), 'App Server workspace must be a directory')
        self.timeout = timeout
        self.own_process_group = own_process_group
        self.process = None
        self.closed = False
        self.reader = compat.PipeReader()
        self.pending = b''
        self.output_bytes = 0
        self.next_id = 0
        self.thread_id = self.turn_id = None
        self.turn_status = None
        self.turn_requested = False
        self.new_turn = False
        self.ready = False
        self.semantic_revalidation = False
        self.unusable = False
        self.usage = None
        self.confirmed = {'model': None, 'effort': None}
        self.compactions = set()
        self.started_compactions = set()
        self.completed_turns = set()
        self.events = deque()
        self.diagnostic_fork = False
        self.diagnostic_compact_requested = False
        self.semantic_probe_requested = False
        self.item_types = set()
        self.agent_messages = {}
        self.continuation_permit = False
        self.compaction_control = None
        self.native_context_version = None
        self.context_sample = None
        self.context_sample_at = None
        self.context_sequence = 0

    def connect(self):
        require(self.process is None and not self.closed, 'App Server cannot be restarted on the same client')
        try:
            self.process = compat.popen(self.command, own_group=self.own_process_group, cwd=self.cwd,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.reader.register(self.process.stdout)
            self._request('initialize', {'clientInfo': {'name': 'guardian_host', 'title': 'Guardian Host', 'version': '1.0'}})
            self._send({'method': 'initialized'})
            self.ready = True
            return self
        except BaseException:
            self.close()
            raise

    def _send(self, message):
        require(self.process is not None and not self.unusable, 'App Server transport is unavailable')
        payload = (encoded(message) + '\n').encode()
        require(len(payload) <= MAX_LINE, 'App Server request exceeds 64 KiB')
        # A non-reading child must not block admission/cancellation deadlines.
        try:
            compat.write_with_deadline(self.process.stdin, payload, time.monotonic() + self.timeout)
        except ValueError:
            require(False, 'App Server write deadline exceeded')

    def _message(self, deadline):
        while True:
            if b'\n' in self.pending:
                line, self.pending = self.pending.split(b'\n', 1)
                require(len(line) <= MAX_LINE, 'App Server line exceeds 64 KiB')
                def unique(pairs):
                    result = {}
                    for key, value in pairs:
                        require(key not in result, 'Duplicate App Server JSON key')
                        result[key] = value
                    return result
                message = json.loads(line, object_pairs_hook=unique)
                require(isinstance(message, dict), 'App Server message is not an object')
                return message
            require(len(self.pending) <= MAX_LINE, 'App Server line exceeds 64 KiB')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            require(self.reader.open, 'App Server disconnected')
            for _, _, chunk in self.reader.read(min(remaining, 0.1)):
                require(bool(chunk), 'App Server disconnected')
                self.output_bytes += len(chunk)
                require(self.output_bytes <= MAX_OUTPUT, 'App Server output exceeds 4 MiB')
                self.pending += chunk

    def _request(self, method, params):
        self.next_id += 1
        identifier_ = self.next_id
        deadline = time.monotonic() + self.timeout
        try:
            self._send({'id': identifier_, 'method': method, 'params': params})
            while True:
                message = self._message(deadline)
                if message is None:
                    raise TimeoutError('App Server request timed out: ' + method)
                if 'id' in message and 'method' not in message:
                    require(type(message['id']) is int and message['id'] == identifier_, 'Unmatched App Server response')
                    require('error' not in message and isinstance(message.get('result'), dict), 'App Server rejected request: ' + method)
                    return message['result']
                self._notification(message)
        except BaseException:
            self.unusable = True
            raise

    def _notification(self, message):
        method = message.get('method')
        require(isinstance(method, str), 'Invalid App Server notification')
        if 'id' in message:
            # Never grant a server-initiated approval, tool call, or authentication request.
            self._send({'id': message['id'], 'error': {'code': -32601, 'message': 'Unattended guardian host does not authorize server requests'}})
            raise ValueError('Unexpected server request; no permission was granted')
        params = message.get('params', {})
        require(isinstance(params, dict), 'Invalid notification parameters')
        if params.get('threadId') != self.thread_id or self.thread_id is None:
            return
        if method in {'model/rerouted', 'model/verification'}:
            raise ValueError('Native runtime changed or requires account verification')
        if method in {'item/started', 'item/completed', 'thread/tokenUsage/updated'}:
            identifier(params.get('turnId'))
        if method == 'turn/started':
            turn = params.get('turn', {})
            require(isinstance(turn, dict), 'Invalid native turn')
            native_id = identifier(turn.get('id'))
            if native_id in self.completed_turns:
                return
            require(self.new_turn or native_id == self.turn_id, 'Unrequested native turn')
            if self.new_turn:
                self.turn_id = native_id
                self.new_turn = False
            self.turn_status = 'inProgress'
        if params.get('turnId') not in (None, self.turn_id):
            return
        if method == 'thread/tokenUsage/updated':
            self.usage = usage_sample(params.get('tokenUsage'))
            if self.native_context_version:
                self.context_sequence += 1
                self.context_sample = native_context_sample(self.usage, self.native_context_version,
                    self.thread_id, self.turn_id, self.context_sequence, time.time())
                self.context_sample_at = time.monotonic()
        elif method in ('item/started', 'item/completed'):
            item = params.get('item', {})
            require(isinstance(item, dict), 'Invalid native item')
            kind = item.get('type')
            if self.semantic_probe_requested:
                self.item_types.add(text(kind, 'native item type', 128))
            if self.semantic_probe_requested and kind == 'agentMessage' and method == 'item/completed':
                message_id = identifier(item.get('id'))
                body = text(item.get('text'), 'native agent message', 32768)
                require(len(self.agent_messages) < 16 or message_id in self.agent_messages,
                        'Too many native agent messages')
                self.agent_messages[message_id] = body
            if item.get('type') == 'contextCompaction':
                key = (self.turn_id, identifier(item.get('id')))
                if method == 'item/started':
                    if key not in self.started_compactions:
                        self.semantic_revalidation = False
                        self.continuation_permit = False
                    self.started_compactions.add(key)
                elif key in self.started_compactions:
                    self.compactions.add(key)
                else:
                    raise ValueError('Compaction completion without its observed start')
        elif method == 'turn/completed':
            turn = params.get('turn', {})
            require(isinstance(turn, dict), 'Invalid native turn')
            native_id = identifier(turn.get('id'))
            if native_id != self.turn_id or native_id in self.completed_turns:
                return
            require(turn.get('status') in {'completed', 'interrupted', 'failed'}, 'Invalid native terminal status')
            self.turn_status = turn['status']
            self.completed_turns.add(native_id)
        elif method == 'error':
            raise ValueError('Native thread reported an error')
        if method in {'turn/started', 'turn/completed', 'thread/tokenUsage/updated', 'item/started', 'item/completed'}:
            require(len(self.events) < 128, 'App Server notification queue exceeds 128 events')
            self.events.append({'method': method, 'thread_id': self.thread_id, 'turn_id': self.turn_id})

    def start_thread(self, instructions, requested, compaction=None):
        require(self.ready and self.thread_id is None and not self.diagnostic_fork, 'Initialize once before starting one fresh thread')
        require(isinstance(instructions, str) and 0 < len(instructions.encode()) <= 32768, 'Invalid host instructions')
        config = {}
        if requested.get('effort') is not None:
            config['model_reasoning_effort'] = requested['effort']
        if compaction and compaction.get('mode') == 'NATIVE_REQUESTED':
            config.update(model_auto_compact_token_limit=compaction['threshold_tokens'], model_auto_compact_token_limit_scope='total')
        params = dict(cwd=str(Path(self.cwd).resolve()), developerInstructions=instructions,
                      approvalPolicy='never', sandbox='workspace-write', config=config)
        if requested.get('model') is not None:
            params['model'] = requested['model']
        result = self._request('thread/start', params)
        require(isinstance(result.get('thread'), dict), 'Invalid native thread response')
        require(result.get('approvalPolicy') == 'never' and isinstance(result.get('sandbox'), dict) and
                result['sandbox'].get('type') == 'workspaceWrite', 'Native execution policy differs from the requested sandbox/approval policy')
        require(result.get('cwd') == str(Path(self.cwd).resolve()), 'Native thread workspace differs from the assignment')
        self.thread_id = identifier(result['thread'].get('id'))
        # Model comes from a native response, not the requested configuration.
        if isinstance(result.get('model'), str):
            self.confirmed['model'] = text(result['model'], 'reported native model')
        if isinstance(result.get('reasoningEffort'), str):
            self.confirmed['effort'] = text(result['reasoningEffort'], 'reported native effort')
        for field in ('model', 'effort'):
            require(requested.get(field) is None or self.confirmed[field] == requested[field], 'Native resolved runtime differs from the explicit request')
        return self.thread_id

    def start_turn(self, task):
        require(self.thread_id is not None and not self.turn_requested, 'Only one explicit model turn is allowed per client')
        require(isinstance(task, str) and 0 < len(task.encode()) < MAX_LINE - 1024, 'Invalid native task')
        self.turn_requested = True  # A failed request cannot be retried implicitly.
        self.new_turn = True
        prior_completed = set(self.completed_turns)
        result = self._request('turn/start', {'threadId': self.thread_id, 'input': [{'type': 'text', 'text': task}]})
        require(isinstance(result.get('turn'), dict), 'Invalid native turn response')
        native_id = identifier(result['turn'].get('id'))
        require(native_id not in prior_completed, 'Native work turn reused a terminal identifier')
        require(self.new_turn or self.turn_id == native_id, 'Turn response differs from observed native turn')
        self.turn_id = native_id
        self.new_turn = False
        if self.turn_status is None:
            self.turn_status = 'inProgress'
        return native_id

    def continue_after_compaction(self, task):
        """Consume one successful supervised compaction; never create another run."""
        require(self.continuation_permit and self.semantic_revalidation and
                self.turn_status == 'completed' and not self.diagnostic_fork,
                'Continuation requires a new verified compaction')
        self.continuation_permit = False
        self.turn_requested = False
        self.turn_status = None
        return self.start_turn(task)

    def current_context(self):
        """Use only a fresh native report belonging to this completed owned turn."""
        require(self.turn_status == 'completed' and self.context_sample is not None and
                self.context_sample['thread_id'] == self.thread_id and self.context_sample['turn_id'] == self.turn_id and
                self.context_sample_at is not None and
                0 <= time.monotonic() - self.context_sample_at <= 120,
                'Fresh native context report is unavailable at this completed turn boundary')
        return dict(self.context_sample)

    def fork_for_compaction_test(self, source_thread, source_turn, model, effort):
        """Create one read-only diagnostic branch; it can never start a work turn."""
        require(self.ready and self.thread_id is None and not self.diagnostic_fork, 'Diagnostic fork requires a fresh connection')
        identifier(source_thread); identifier(source_turn)
        text(model, 'source model'); text(effort, 'source effort')
        self.turn_requested = True
        self.diagnostic_fork = True
        result = self._request('thread/fork', dict(threadId=source_thread, lastTurnId=source_turn,
            excludeTurns=True, cwd=str(self.cwd), sandbox='read-only', approvalPolicy='never',
            model=model, config={'model_reasoning_effort': effort}))
        require(isinstance(result.get('thread'), dict), 'Invalid diagnostic fork response')
        self.thread_id = identifier(result['thread'].get('id'))
        require(self.thread_id != source_thread, 'Diagnostic fork must not mutate the source thread')
        require(result.get('approvalPolicy') == 'never' and isinstance(result.get('sandbox'), dict) and
                result['sandbox'].get('type') == 'readOnly', 'Diagnostic fork requires native read-only policy')
        require(result.get('cwd') == str(self.cwd), 'Diagnostic fork workspace changed')
        require(result.get('model') == model and result.get('reasoningEffort') == effort, 'Diagnostic fork runtime changed')
        self.confirmed = {'model': model, 'effort': effort}
        return self.thread_id

    def test_native_compaction_once(self):
        """Diagnostic operation only; no occupancy or semantic continuation claim."""
        require(self.diagnostic_fork and self.thread_id and not self.diagnostic_compact_requested and
                not self.semantic_probe_requested,
                'Only one compaction request is allowed on an isolated diagnostic fork')
        self.diagnostic_compact_requested = True
        self.new_turn = True
        self.turn_status = 'inProgress'
        deadline = time.monotonic() + self.timeout
        self._request('thread/compact/start', {'threadId': self.thread_id})
        while (not self.compactions or self.turn_status == 'inProgress') and time.monotonic() < deadline:
            self.poll(min(0.1, max(0, deadline - time.monotonic())))
        require(len(self.compactions) == 1 and self.turn_status == 'completed', 'Diagnostic compaction was not confirmed before deadline')
        return dict(native_event_confirmed=True, occupied_context_verified=False,
                    reclaimed_space_verified=False, semantic_revalidation=False, next_action='CHECKPOINT')

    def test_semantic_retention_once(self, task):
        """One diagnostic answer on a fresh fork; never authorize production continuation."""
        require(self.diagnostic_fork and self.thread_id and not self.diagnostic_compact_requested and
                not self.semantic_probe_requested, 'Semantic probe requires a fresh diagnostic fork')
        self.semantic_probe_requested = True
        deadline = time.monotonic() + self.timeout
        # This named diagnostic is the sole exception to the fork's work-turn lock.
        # The one-shot latch remains consumed even if submission or validation fails.
        self.turn_requested = False
        try:
            self.start_turn(task)
            while self.turn_status == 'inProgress' and time.monotonic() < deadline:
                self.poll(min(0.1, max(0, deadline - time.monotonic())))
            require(self.turn_status == 'completed', 'Semantic diagnostic did not finish before deadline')
            return dict(messages=list(self.agent_messages.values()), item_types=sorted(self.item_types),
                        retrieval_free=self.item_types <= {'userMessage', 'agentMessage', 'reasoning'} and
                                       not self.compactions, production_continuation=False)
        finally:
            self.turn_requested = True

    def poll(self, timeout=0.1):
        require(self.ready and not self.unusable, 'App Server is not usable')
        require(type(timeout) in (int, float) and 0 <= timeout <= 120, 'Invalid native poll deadline')
        if self.events:
            return self.events.popleft()
        try:
            message = self._message(time.monotonic() + min(timeout, self.timeout))
            if message is None:
                return None
            require('id' not in message or 'method' in message, 'Unsolicited App Server response')
            self._notification(message)
            return self.events.popleft() if self.events else None
        except BaseException:
            self.unusable = True
            raise

    def interrupt(self):
        require(self.turn_id is not None, 'No owned turn to interrupt')
        if self.turn_status in {'completed', 'interrupted', 'failed'}:
            return self.turn_status
        self._request('turn/interrupt', {'threadId': self.thread_id, 'turnId': self.turn_id})
        deadline = time.monotonic() + self.timeout
        while self.turn_status == 'inProgress' and time.monotonic() < deadline:
            self.poll(min(0.1, max(0, deadline - time.monotonic())))
        require(self.turn_status in {'completed', 'interrupted', 'failed'}, 'Interruption was not confirmed before deadline')
        return self.turn_status

    def compact(self, compactor, session, role, run_id, sequence, used_tokens, capacity, handoff,
                safe_point, measure_after, revalidate):
        """Explicit trusted-host operation; callbacks supply actual context and semantic checks."""
        self.continuation_permit = False
        require(not self.diagnostic_fork, 'Diagnostic forks cannot enter the production continuation policy')
        require(run_id == self.run_id and Path(compactor.controller.workspace) == Path(self.cwd).resolve(), 'Compaction must preserve the bound run and workspace')
        require(self.turn_status in {'completed', 'interrupted'}, 'Compaction requires an idle native turn')
        require(callable(measure_after) and callable(revalidate), 'Compaction requires host measurement and revalidation callbacks')
        require(not self.usage or self.usage['model_context_window'] is None or
                self.usage['model_context_window'] == capacity, 'Host capacity differs from the native model context window')
        result = compactor.request(session, role, run_id, sequence, used_tokens, capacity, safe_point, handoff)
        if result['action'] != 'COMPACT':
            return result
        count = len(self.compactions)
        self.new_turn = True
        self.turn_status = 'inProgress'
        try:
            self._request('thread/compact/start', {'threadId': self.thread_id})
            deadline = time.monotonic() + self.timeout
            while (len(self.compactions) == count or self.turn_status == 'inProgress') and time.monotonic() < deadline:
                self.poll(min(0.1, max(0, deadline - time.monotonic())))
            require(len(self.compactions) == count + 1 and self.turn_status == 'completed', 'Native compaction was not confirmed')
            require(not self.usage or self.usage['model_context_window'] is None or
                    self.usage['model_context_window'] == capacity, 'Native capacity changed during compaction')
            confirmed = compactor.confirm(session, result['pending']['request_id'], sequence + 1,
                                           measure_after(), revalidate())
            self.semantic_revalidation = confirmed['action'] == 'CONTINUE'
            self.continuation_permit = self.semantic_revalidation
            return confirmed
        except Exception:
            # A native rejection/disconnect cannot create another attempt or claim recovery.
            with compactor.controller.transaction():
                state = compactor.inspect(session)
                state.update(action='CHECKPOINT', blocked=True, native_failure=True)
                compactor.save(state)
            raise

    def summary(self):
        summary = dict(run_id=self.run_id, thread_id=self.thread_id, turn_id=self.turn_id, turn_status=self.turn_status,
                    confirmed=self.confirmed, usage=self.usage, native_compactions=len(self.compactions),
                    semantic_revalidation=self.semantic_revalidation)
        if self.compaction_control is not None:
            summary['compaction_control'] = self.compaction_control
        if self.native_context_version:
            summary['context_reporting'] = dict(version=self.native_context_version,
                measurement=self.context_sample, independently_verified=False)
        return summary

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.ready = False
        self.unusable = True
        if self.process is not None:
            # Close stdin first (end of input), stop the tree, and only then close stdout:
            # on Windows closing a pipe with a blocked reader thread waits for the child.
            if self.process.stdin and not self.process.stdin.closed:
                self.process.stdin.close()
            compat.stop_tree(self.process, own_group=self.own_process_group)
        self.reader.close()
