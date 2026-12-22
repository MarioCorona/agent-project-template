# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Bounded stdio Claude Code stream host; model operations are always explicit.

Implements the accepted design in docs/design/claude-host-bridge-proposal.md using only
documented stream-json mechanisms: `system/init`, assistant/user messages, `system/status`,
`system/compact_boundary`, `system/permission_denied`, `rate_limit_event`, `result`,
streaming user input, and SIGINT as the documented way to end a turn. The Agent SDK's
stdio control envelope is undocumented and is deliberately neither sent nor answered.
"""

from collections import deque
import os
import json
from pathlib import Path
import signal
import subprocess
import time

from . import compat
from .controller import encoded, require, text
from .quota import validate_sample

# Claude's stream carries whole tool results (a Read of 2000 lines exceeds 64 KiB), so the
# per-line and total bounds are wider than the Codex protocol's; they still fail closed.
MAX_LINE = 1024 * 1024
MAX_OUTPUT = 64 * 1024 * 1024
MAX_EVENTS = 128
MAX_SUMMARY = 16 * 1024
STREAMING_ARGS = ['--input-format', 'stream-json', '--replay-user-messages']
INTERRUPT_SECONDS = 3  # Bounded wait for a provider result after the documented SIGINT.
DEFAULT_MAX_TURNS = 64  # Accepted design decision 3; profile overrides are a later increment.
TERMINAL = {'completed', 'interrupted', 'failed'}
USAGE_FIELDS = ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens')
MODEL_USAGE_FIELDS = ('inputTokens', 'outputTokens', 'cacheReadInputTokens', 'cacheCreationInputTokens', 'contextWindow')


def window_minutes(name):
    """Documented Claude rate-limit windows; unknown names are not guessed."""
    if name == 'five_hour':
        return 300
    if name.startswith('seven_day'):
        return 10080
    return None


def normalize_rate_limits(info, sequence):
    """Map one `rate_limit_event` to the monitor's sample shape.

    Accepts both the observed wire form (`unifiedWindows.<type>`) and the documented
    flat SDK form (`rate_limit_type`/`utilization`/`resets_at`). Windows with unknown
    duration or non-numeric fields are skipped rather than invented.
    """
    require(isinstance(info, dict), 'Invalid Claude rate limit event')
    unified = info.get('unifiedWindows')
    if isinstance(unified, dict) and unified:
        entries = [(name, window) for name, window in unified.items() if isinstance(window, dict)]
    else:
        entries = [(info.get('rateLimitType') or info.get('rate_limit_type'), info)]
    windows = []
    exhausted = info.get('status') == 'rejected'
    for name, window in entries:
        if not isinstance(name, str) or not name:
            continue
        minutes = window_minutes(name)
        utilization = window.get('utilization')
        resets = window.get('resetsAt', window.get('resets_at'))
        exhausted |= window.get('status') == 'rejected'
        if minutes is None or type(utilization) not in (int, float) or type(resets) is not int:
            continue
        windows.append(dict(bucket=name[:128], duration_minutes=minutes, resets_at=resets,
                            used_percent=round(min(max(float(utilization), 0.0), 1.0) * 100, 2)))
    sample = dict(v=1, sequence=sequence, windows=windows, exhausted=bool(exhausted))
    validate_sample(sample)
    return sample


def usage_counters(value):
    if not isinstance(value, dict):
        return None
    result = {key: value[key] for key in USAGE_FIELDS if type(value.get(key)) is int and 0 <= value[key] < 2**63}
    return result or None


def model_usage(value):
    """Per-model counters from `result.modelUsage`; `contextWindow` is capacity, never occupancy."""
    if not isinstance(value, dict):
        return None
    result = {}
    for model, counters in list(value.items())[:8]:
        if not isinstance(model, str) or not isinstance(counters, dict):
            continue
        kept = {key: counters[key] for key in MODEL_USAGE_FIELDS if type(counters.get(key)) is int and 0 <= counters[key] < 2**63}
        if kept:
            result[model[:128]] = kept
    return result or None


class ClaudeStreamHost:
    """One owned `claude -p` stream, one work turn, no reconnect, resume, approval, or fallback."""

    def __init__(self, run_id, command, cwd=None, timeout=20, own_process_group=True, expected_tools=None, requested=None, trace=None):
        self.run_id = text(run_id, 'run id')
        self.trace = open(trace, 'ab') if trace is not None else None  # Raw stream retention, bounded by MAX_OUTPUT.
        require(isinstance(command, (list, tuple)) and command and all(isinstance(a, str) for a in command), 'Invalid host command')
        require(type(timeout) in (int, float) and 0 < timeout <= 120, 'Invalid stream host timeout')
        self.command = list(command)
        self.cwd = Path(cwd if cwd is not None else Path.cwd()).resolve(strict=True)
        require(self.cwd.is_dir(), 'Stream host workspace must be a directory')
        self.timeout = timeout
        self.own_process_group = own_process_group
        self.expected_tools = sorted(set(expected_tools)) if expected_tools is not None else None
        self.requested = dict(requested or {'model': None, 'effort': None})
        self.process = None
        self.reader = compat.PipeReader()
        self.pending = b''
        self.output_bytes = 0
        self.closed = self.unusable = False
        self.ready = False
        self.events = deque()
        # Observed identity and configuration (from system/init).
        self.session_id = None
        self.capabilities = []
        self.confirmed = {'model': None, 'effort': None}
        self.tools = None
        self.mcp_servers = None
        self.permission_mode_reported = None
        # Turn state.
        self.turn_requested = self.turn_acknowledged = False
        self.turn_text = None
        self.turn_status = None
        self.turns_observed = 0
        self.recent_tools = deque(maxlen=16)
        self.denials = deque(maxlen=16)
        self.compaction_in_progress = False
        self.compactions = deque(maxlen=16)
        self.api_retries = 0
        self.rate_limits = {}
        self.rate_limit_status = None
        self.rate_limit_samples = deque(maxlen=16)
        self.rate_limit_sequence = 0
        self.quota_rejected = False
        self.terminal = None
        self.usage = None
        self.model_usage = None
        self.cost_usd_estimate = None
        self.result_denials = 0
        self.interruption = None

    # ----- transport -----

    def connect(self):
        require(self.process is None and not self.closed, 'Stream host cannot be restarted on the same client')
        try:
            self.process = compat.popen(self.command, own_group=self.own_process_group, cwd=self.cwd,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            self.reader.register(self.process.stdout)
            self.ready = True
            return self
        except BaseException:
            self.close()
            raise

    def _send(self, message):
        require(self.process is not None and not self.unusable, 'Stream host transport is unavailable')
        payload = (encoded(message) + '\n').encode()
        require(len(payload) <= MAX_LINE, 'Stream host request exceeds 1 MiB')
        try:
            compat.write_with_deadline(self.process.stdin, payload, time.monotonic() + self.timeout)
        except ValueError:
            require(False, 'Stream host write deadline exceeded')

    def _message(self, deadline):
        while True:
            if b'\n' in self.pending:
                line, self.pending = self.pending.split(b'\n', 1)
                if self.trace is not None:
                    self.trace.write(line[:MAX_LINE] + b'\n')
                    self.trace.flush()
                require(len(line) <= MAX_LINE, 'Stream host line exceeds 1 MiB')
                def unique(pairs):
                    result = {}
                    for key, value in pairs:
                        require(key not in result, 'Duplicate stream JSON key')
                        result[key] = value
                    return result
                message = json.loads(line, object_pairs_hook=unique)
                require(isinstance(message, dict), 'Stream message is not an object')
                return message
            require(len(self.pending) <= MAX_LINE, 'Stream host line exceeds 1 MiB')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            require(self.reader.open, 'Stream host disconnected')
            for _, _, chunk in self.reader.read(min(remaining, 0.1)):
                require(bool(chunk), 'Stream host disconnected')
                self.output_bytes += len(chunk)
                require(self.output_bytes <= MAX_OUTPUT, 'Stream host output exceeds 64 MiB')
                self.pending += chunk

    # ----- explicit operations -----

    def start_turn(self, task):
        require(self.ready and not self.unusable, 'Stream host is not usable')
        require(not self.turn_requested, 'Only one explicit model turn is allowed per client')
        require(isinstance(task, str) and 0 < len(task.encode()) < MAX_LINE - 1024, 'Invalid stream task')
        self.turn_requested = True  # A failed request cannot be retried implicitly.
        self.turn_text = task
        self.turn_status = 'inProgress'
        self._send({'type': 'user', 'message': {'role': 'user', 'content': task}, 'parent_tool_use_id': None})

    def poll(self, timeout=0.1):
        require(self.ready and not self.unusable, 'Stream host is not usable')
        require(type(timeout) in (int, float) and 0 <= timeout <= 120, 'Invalid stream poll deadline')
        if self.events:
            return self.events.popleft()
        try:
            message = self._message(time.monotonic() + min(timeout, self.timeout))
            if message is None:
                return None
            self._notification(message)
            return self.events.popleft() if self.events else None
        except BaseException:
            self.unusable = True
            raise

    def interrupt(self, deadline_seconds=INTERRUPT_SECONDS):
        """End the owned turn with the documented SIGINT path and wait briefly for the result.

        Windows has no documented delivery of SIGINT to this child, so the record shows
        `signal_sent: false` and the caller's process-tree stop remains the actual limit.
        """
        require(self.turn_requested, 'No owned turn to interrupt')
        if self.turn_status in TERMINAL:
            return self.turn_status
        record = dict(requested_at=time.time(), signal_sent=False, result_received=False,
                      terminal_subtype=None, provider_confirmed=False,
                      platform='windows' if compat.WINDOWS else 'posix')
        self.interruption = record
        deadline = time.monotonic() + deadline_seconds
        # Do not cut a compaction in half; wait for its boundary or the deadline.
        while self.compaction_in_progress and time.monotonic() < deadline and not self.unusable:
            self._poll_quietly(deadline)
        if not compat.WINDOWS and self.process is not None and self.process.poll() is None:
            try:
                os.kill(self.process.pid, signal.SIGINT)
                record['signal_sent'] = True
            except ProcessLookupError:
                pass
        while self.turn_status == 'inProgress' and time.monotonic() < deadline and not self.unusable:
            self._poll_quietly(deadline)
        if self.terminal:
            record.update(result_received=True, terminal_subtype=self.terminal['subtype'], provider_confirmed=True)
        if self.turn_status == 'inProgress':
            self.turn_status = 'interrupted'  # Host-declared; no provider terminal event arrived.
        return self.turn_status

    def _poll_quietly(self, deadline):
        try:
            self.poll(min(0.1, max(0, deadline - time.monotonic())))
        except ValueError:
            pass

    # ----- event handling -----

    def _notification(self, message):
        kind = message.get('type')
        require(isinstance(kind, str), 'Invalid stream message type')
        if kind == 'system':
            self._system(message)
        elif kind == 'assistant':
            self.turns_observed += 1
            content = message.get('message', {}).get('content') if isinstance(message.get('message'), dict) else None
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get('type') == 'tool_use' and isinstance(block.get('name'), str):
                    self.recent_tools.append(block['name'][:64])
        elif kind == 'user':
            body = message.get('message', {}) if isinstance(message.get('message'), dict) else {}
            if self.turn_text is not None and body.get('content') == self.turn_text:
                self.turn_acknowledged = True
        elif kind == 'rate_limit_event':
            self._rate_limit(message.get('rate_limit_info'))
        elif kind == 'result':
            self._result(message)
        # control_request/control_response and unknown types are ignored: never answered, never trusted.
        if kind in {'system', 'assistant', 'rate_limit_event', 'result'}:
            require(len(self.events) < MAX_EVENTS, 'Stream host event queue exceeds 128 events')
            self.events.append({'type': kind, 'subtype': message.get('subtype'), 'session_id': self.session_id})

    def _system(self, message):
        subtype = message.get('subtype')
        if subtype == 'init':
            self.session_id = text(message.get('session_id'), 'session id')
            model = message.get('model')
            if isinstance(model, str):
                self.confirmed['model'] = text(model, 'reported model')
            effort = message.get('effort')
            if isinstance(effort, str):
                self.confirmed['effort'] = text(effort, 'reported effort', 32)
            tools = message.get('tools')
            self.tools = sorted(t[:64] for t in tools if isinstance(t, str))[:128] if isinstance(tools, list) else []
            servers = message.get('mcp_servers')
            self.mcp_servers = [s.get('name', '?')[:64] if isinstance(s, dict) else '?' for s in servers][:16] if isinstance(servers, list) else []
            mode = message.get('permissionMode')
            self.permission_mode_reported = mode[:32] if isinstance(mode, str) else None
            capabilities = message.get('capabilities')
            self.capabilities = [c[:64] for c in capabilities if isinstance(c, str)][:16] if isinstance(capabilities, list) else []
            # Configuration mismatches stop the host before trusting any further work.
            require(not self.mcp_servers, 'Host configuration mismatch: MCP servers attached to the specialist')
            if self.expected_tools is not None:
                require(set(self.tools) <= set(self.expected_tools), 'Host configuration mismatch: tool list exceeds the adapter')
            for field in ('model', 'effort'):
                require(self.requested.get(field) is None or self.confirmed[field] in (None, self.requested[field]),
                        'Native resolved runtime differs from the explicit request')
        elif subtype == 'status':
            self.compaction_in_progress = message.get('status') == 'compacting'
            mode = message.get('permissionMode')
            if isinstance(mode, str):
                self.permission_mode_reported = mode[:32]
        elif subtype == 'compact_boundary':
            meta = message.get('compact_metadata') if isinstance(message.get('compact_metadata'), dict) else {}
            trigger = meta.get('trigger')
            pre = meta.get('pre_tokens')
            self.compactions.append({'trigger': trigger if trigger in ('manual', 'auto') else 'unknown',
                                     'pre_tokens': pre if type(pre) is int and pre >= 0 else None})
            self.compaction_in_progress = False
        elif subtype == 'permission_denied':
            self.denials.append({'tool': str(message.get('tool_name'))[:64], 'reason': str(message.get('decision_reason_type'))[:64]})
        elif subtype == 'api_retry':
            self.api_retries += 1

    def _rate_limit(self, info):
        sequence = max(time.time_ns(), self.rate_limit_sequence + 1)
        sample = normalize_rate_limits(info, sequence)
        self.rate_limit_sequence = sequence
        status = info.get('status')
        self.rate_limit_status = status[:32] if isinstance(status, str) else None
        for window in sample['windows']:
            self.rate_limits[window['bucket']] = {k: window[k] for k in ('used_percent', 'resets_at', 'duration_minutes')}
        self.quota_rejected |= sample['exhausted']
        self.rate_limit_samples.append(sample)

    def _result(self, message):
        require(self.turn_requested, 'Unrequested terminal result')
        if self.terminal is not None:
            return  # A duplicate terminal event cannot reopen the turn.
        subtype = text(message.get('subtype'), 'result subtype', 64)
        is_error = message.get('is_error')
        require(isinstance(is_error, bool), 'Invalid result error flag')
        denials = message.get('permission_denials')
        self.result_denials = len(denials) if isinstance(denials, list) else 0
        self.terminal = dict(subtype=subtype, is_error=is_error,
                             num_turns=message.get('num_turns') if type(message.get('num_turns')) is int else None,
                             duration_ms=message.get('duration_ms') if type(message.get('duration_ms')) is int else None,
                             stop_reason=message.get('stop_reason') if isinstance(message.get('stop_reason'), str) else None)
        self.usage = usage_counters(message.get('usage'))
        self.model_usage = model_usage(message.get('modelUsage'))
        cost = message.get('total_cost_usd')
        self.cost_usd_estimate = cost if type(cost) in (int, float) and 0 <= cost < float('inf') else None
        if self.interruption is not None:
            self.turn_status = 'interrupted'
        elif subtype == 'success' and not is_error and not self.result_denials:
            self.turn_status = 'completed'
        else:
            self.turn_status = 'failed'

    # ----- reporting -----

    def summary(self):
        capacity = max((c['contextWindow'] for c in (self.model_usage or {}).values() if 'contextWindow' in c), default=None)
        result = dict(run_id=self.run_id, provider='claude', session_id=self.session_id, thread_id=None, turn_id=None,
                      turn_status=self.turn_status, turn_acknowledged=self.turn_acknowledged, confirmed=dict(self.confirmed),
                      permission_mode_reported=self.permission_mode_reported, capabilities=list(self.capabilities),
                      tools=self.tools, mcp_servers=self.mcp_servers, turns_observed=self.turns_observed,
                      recent_tools=list(self.recent_tools), denials=list(self.denials),
                      compaction_in_progress=self.compaction_in_progress, native_compactions=len(self.compactions),
                      last_compaction=self.compactions[-1] if self.compactions else None, api_retries=self.api_retries,
                      rate_limits=dict(self.rate_limits), rate_limit_status=self.rate_limit_status, quota_rejected=self.quota_rejected,
                      terminal=self.terminal, usage=self.usage, model_usage=self.model_usage, cost_usd_estimate=self.cost_usd_estimate,
                      cost_basis='cli_estimate', result_denials=self.result_denials, interruption=self.interruption,
                      context={'occupied_tokens': None, 'occupancy_confirmed': False, 'model_context_window': capacity},
                      semantic_revalidation=False)
        require(len(encoded(result).encode()) <= MAX_SUMMARY, 'Stream host summary exceeds 16 KiB')
        return result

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
        if self.trace is not None:
            self.trace.close()
