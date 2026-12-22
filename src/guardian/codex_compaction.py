# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Opt-in, bounded file exchange with a trusted occupied-context host.

This is a local host contract, not a Codex wire-protocol extension. The host
supplies actual measurements and semantic reconciliation; accounting is unused.
"""

import json
from pathlib import Path
import time
import uuid

from .compaction import Compaction
from .controller import encoded, require
from .monitor import Monitor
from . import compat


class CompactionCycle:
    def __init__(self, controller, client, directory, plan, handoff, stop, publish, timeout=20):
        self.controller, self.client = controller, client
        self.compactor = Compaction(controller)
        self.plan, self.handoff = plan, handoff
        self.stop, self.publish, self.timeout = stop, publish, timeout
        self.directory = Path(directory) / 'compaction-host'
        self.directory.mkdir(mode=0o700)  # Never reuse an earlier exchange.
        self.session = 'app-server:' + client.run_id
        self.sequence = 0
        self.client.compaction_control = dict(enabled=True, action='WAIT_FOR_BOUNDARY',
                                              occupancy=None, attempts=0, continuations=0)

    def exchange(self, phase, pending=None):
        self.sequence += 1
        request = dict(v=1, request_id=uuid.uuid4().hex, run_id=self.client.run_id,
                       thread_id=self.client.thread_id, turn_id=self.client.turn_id,
                       phase=phase, sequence=self.sequence, capacity=self.plan['context_window_tokens'],
                       handoff=self.handoff, pending=pending)
        measurement = None
        if self.client.native_context_version:
            measurement = self.client.current_context()
            require(measurement['capacity'] == request['capacity'], 'Native context capacity differs from the launch basis')
            request['measurement'] = measurement
        # Requests/responses are run-private, nonce-bound, bounded, and atomically published.
        temporary = self.directory / (request['request_id'] + '.tmp')
        temporary.write_text(encoded(request), encoding='utf-8')
        target = self.directory / 'request.json'
        require(not target.is_symlink(), 'Compaction request cannot use symlinks')
        compat.replace_owned_file(temporary, target, timeout=min(0.5, self.timeout), stop=self.stop)
        response = self.directory / (request['request_id'] + '.json')
        self.client.compaction_control['action'] = 'WAIT_FOR_' + phase.upper()
        self.publish()
        deadline = time.monotonic() + self.timeout
        while not response.exists():
            require(not response.is_symlink(), 'Compaction response cannot use symlinks')
            require(not self.stop(), 'Compaction host interrupted')
            require(time.monotonic() < deadline, 'Compaction host response deadline exceeded')
            Monitor(self.controller).admit('codex')
            time.sleep(0.02)
        require(not self.stop() and time.monotonic() < deadline, 'Compaction host response expired or interrupted')
        require(not response.is_symlink() and response.is_file(), 'Invalid compaction host response file')
        with response.open('rb') as source:
            raw = source.read(16385)
        require(len(raw) <= 16384, 'Compaction host response exceeds 16 KiB')
        def unique(pairs):
            result = {}
            for key, value in pairs:
                require(key not in result, 'Duplicate compaction host response key')
                result[key] = value
            return result
        result = json.loads(raw, object_pairs_hook=unique)
        identity = ('v', 'request_id', 'run_id', 'thread_id', 'turn_id', 'phase', 'sequence', 'capacity')
        fields = {*identity, 'used_tokens', 'safe_point', 'work_remaining', 'revalidated'}
        require(isinstance(result, dict) and set(result) == fields, 'Invalid compaction host response shape')
        require(all(type(result[k]) is type(request[k]) and result[k] == request[k] for k in identity),
                'Compaction host response identity or capacity mismatch')
        require(type(result['used_tokens']) is int and 0 <= result['used_tokens'] <= request['capacity'],
                'Invalid host occupied-context measurement')
        require(all(type(result[k]) is bool for k in ('safe_point', 'work_remaining', 'revalidated')),
                'Invalid compaction host assertions')
        if measurement:
            require(result['used_tokens'] == measurement['used_tokens'],
                    'Host cannot replace the native context report with another measurement')
        Monitor(self.controller).admit('codex')
        self.client.compaction_control['occupancy'] = dict(
            used_tokens=result['used_tokens'], capacity=result['capacity'], sequence=self.sequence,
            received_at=time.time(), source='trusted host', phase=phase)
        if measurement:
            self.client.compaction_control['occupancy'].update(
                source=measurement['source'], kind=measurement['kind'], independently_verified=False)
        return result

    def boundary(self):
        """Return whether the same assignment needs one counted continuation turn."""
        status = self.client.compaction_control
        try:
            require(self.client.turn_status == 'completed', 'Compaction boundary requires a completed work turn')
            require(len(self.client.compactions) == status['attempts'],
                    'Unsupervised native compaction requires checkpoint')
            before = self.exchange('boundary')
            require(before['safe_point'], 'Compaction host has no settled safe boundary')
            # Re-read the durable handoff at every boundary, including final completion.
            self.compactor.handoff(self.handoff, self.plan['role'], self.client.run_id)
            if not before['work_remaining']:
                result = self.compactor.request(self.session, self.plan['role'], self.client.run_id,
                    self.sequence, before['used_tokens'], before['capacity'], False)
                # A completed assignment needs no extra compaction/model operation.
                require(result['action'] != 'CHECKPOINT', 'Completed work reached context checkpoint')
                status['action'] = 'COMPLETED'
                return False
            after = None
            def measure():
                nonlocal after
                current = self.compactor.inspect(self.session)
                status['attempts'] = current['attempts']
                after = self.exchange('revalidate', current['pending'])
                require(after['safe_point'], 'Post-compaction host boundary is unsafe')
                return after['used_tokens']
            result = self.client.compact(self.compactor, self.session, self.plan['role'], self.client.run_id,
                self.sequence, before['used_tokens'], before['capacity'], self.handoff, True,
                measure, lambda: after['revalidated'])
            status.update(action=result['action'], attempts=result['attempts'])
            require(result['action'] == 'CONTINUE', 'Compaction did not authorize continuation: ' + result['action'])
            require(after['work_remaining'], 'Host must preserve the unfinished task through compaction')
            require(not self.stop(), 'Host stopped before continuation')
            Monitor(self.controller).admit('codex')
            return True
        except (ValueError, OSError, TimeoutError, KeyError, TypeError, RecursionError) as error:
            self.checkpoint(error)
            raise

    def checkpoint(self, error):
        self.client.continuation_permit = False
        status = self.client.compaction_control
        status.update(action='CHECKPOINT', reason=str(error)[:256])
        with self.controller.transaction():
            row = self.controller.db.execute('SELECT data FROM compaction_sessions WHERE id=?', (self.session,)).fetchone()
            if row:
                state = json.loads(row['data'])
                status['attempts'] = state['attempts']
                state.update(action='CHECKPOINT', blocked=True)
                self.compactor.save(state)
            self.compactor.checkpoints.set_meta('checkpoint_requested', dict(
                stage='CHECKPOINT', reason='codex_compaction_host', run_id=self.client.run_id,
                detail=str(error)[:256]))
        self.publish()

    def continue_work(self):
        self.client.continue_after_compaction(
            'Continue only the original assigned task in this same run. Re-read the preserved handoff at ' +
            self.handoff + ', its governing instructions, decisions, unresolved findings and evidence. '
            'Preserve all assignment criteria and budgets. Stop at a settled boundary before further compaction.')
        self.client.compaction_control['continuations'] += 1
        self.client.compaction_control['action'] = 'WORKING'
        self.publish()
