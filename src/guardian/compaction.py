# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Role-specific context policy, native requests, and verifiable host handoffs."""

import json
import hashlib
from pathlib import Path
import uuid

from .checkpoint import Checkpoints
from .controller import TERMINAL, encoded, require, text
from .routing import OPTIONAL_SPECIALISTS, SPECIALISTS

ROLES = SPECIALISTS | {'coordinator', 'guardian'}


def fingerprint(policy):
    return hashlib.sha256(encoded(policy).encode()).hexdigest()


def validate_policy(policy):
    keys = {'v', 'occupied_percent', 'checkpoint_occupied_percent', 'max_compactions_per_session', 'min_reclaimed_percent'}
    require(isinstance(policy, dict) and set(policy) == keys and type(policy['v']) is int and policy['v'] == 1, 'Invalid compaction policy')
    require(type(policy['checkpoint_occupied_percent']) is int and 1 <= policy['checkpoint_occupied_percent'] < 100, 'Invalid compaction checkpoint threshold')
    roles = policy['occupied_percent']
    require(isinstance(roles, dict) and ROLES - OPTIONAL_SPECIALISTS <= set(roles)
            and set(roles) <= ROLES, 'Compaction thresholds must cover required roles and only known optional roles')
    require(roles['guardian'] is None, 'Guardian uses one fresh bounded context per incident')
    for role in set(roles) - {'guardian'}:
        value = roles[role]
        require(type(value) is int and 0 < value < policy['checkpoint_occupied_percent'], 'Compaction must precede the checkpoint threshold')
    require(type(policy['max_compactions_per_session']) is int and 1 <= policy['max_compactions_per_session'] <= 8, 'Invalid compaction allowance')
    require(type(policy['min_reclaimed_percent']) is int and 0 < policy['min_reclaimed_percent'] < 100, 'Invalid compaction effectiveness floor')
    require(len(encoded(policy).encode()) <= 4096, 'Compaction policy exceeds 4 KiB')
    return policy


def window(value):
    require(type(value) is int and 0 < value <= 10000000, 'Supply an actual positive context window in tokens')
    return value


class Compaction:
    def __init__(self, controller):
        self.controller = controller
        self.checkpoints = Checkpoints(controller)
        self.db = controller.db
        self.db.execute('''CREATE TABLE IF NOT EXISTS compaction_sessions(
            id TEXT PRIMARY KEY,role TEXT NOT NULL,run_id TEXT UNIQUE,
            data TEXT NOT NULL)''')

    def policy(self):
        policy = self.checkpoints.meta('compaction_policy')
        return validate_policy(policy) if policy else None

    def configure(self, policy):
        validate_policy(policy)
        binding = self.checkpoints.meta('monitor_binding')
        if binding:
            require(policy['checkpoint_occupied_percent'] <= 100 - binding['policy']['thresholds']['context'][1],
                    'Compaction fallback must not follow the monitor context checkpoint')
        self.checkpoints.set_meta('compaction_policy', policy)
        return {'configured': True, 'native_execution_confirmed': False}

    def native_plan(self, role, provider, context_window_tokens=None):
        require(role in ROLES and provider in {'codex', 'claude'}, 'Unknown compaction role or provider')
        policy = self.policy()
        result = dict(role=role, provider=provider, mode='DISABLED', native_args=[], confirmed=None,
                      policy_fingerprint=fingerprint(policy))
        if not policy:
            return result
        if role == 'guardian':
            return dict(result, mode='FRESH_INCIDENT_CONTEXT')
        require(role in policy['occupied_percent'], 'Configure an explicit compaction threshold before using optional role ' + role)
        capacity = window(context_window_tokens)
        threshold = capacity * policy['occupied_percent'][role] // 100
        require(threshold > 0, 'Context window is too small for compaction policy')
        if provider == 'codex':
            args = ['-c', 'model_auto_compact_token_limit=' + str(threshold),
                    '-c', 'model_auto_compact_token_limit_scope="total"']
        else:
            require(100000 <= threshold <= 1000000, 'Claude native compaction threshold must be within 100000..1000000 tokens; use a supported host integration instead of rounding it')
            args = ['--autocompact', str(threshold)]
        return dict(result, mode='NATIVE_REQUESTED', context_window_tokens=capacity,
                    occupied_percent=policy['occupied_percent'][role], threshold_tokens=threshold, native_args=args)

    def handoff(self, path, role, run_id):
        refs = self.controller.snapshot_evidence([path])
        source = self.controller.workspace / refs[0]['path']
        require(source.stat().st_size <= 16 * 1024, 'Compaction handoff exceeds 16 KiB')
        def unique(pairs):
            result = {}
            for key, value in pairs:
                require(key not in result, 'Duplicate compaction handoff key')
                result[key] = value
            return result
        payload = json.loads(source.read_text(encoding='utf-8'), object_pairs_hook=unique)
        keys = {'v', 'role', 'run_id', 'task', 'decisions', 'governing_revisions', 'open_findings', 'evidence_refs', 'next_action'}
        require(isinstance(payload, dict) and set(payload) == keys and type(payload['v']) is int and payload['v'] == 1, 'Invalid compaction handoff')
        require(payload['role'] == role and payload['run_id'] == run_id, 'Compaction handoff must match the assigned role and run')
        for key in ('task', 'next_action'):
            text(payload[key], key, 2048)
        for key in ('decisions', 'open_findings'):
            require(isinstance(payload[key], list) and len(payload[key]) <= 32, 'Invalid handoff ' + key)
            for value in payload[key]:
                text(value, key, 1024)
        revisions = payload['governing_revisions']
        require(isinstance(revisions, dict) and len(revisions) <= 64, 'Invalid governing revisions')
        for key, value in revisions.items():
            text(key, 'governing reference', 512); text(value, 'governing revision', 256)
        if run_id is not None:
            run = self.controller.run(run_id)
            require(revisions.get('target') == run['target'], 'Compaction handoff target revision differs from the assignment')
            for name, revision in json.loads(run['dependencies']).items():
                require(revisions.get('dependency:' + name) == revision, 'Compaction handoff omits or changes an assigned dependency revision')
        self.controller._evidence_shape(payload['evidence_refs'])
        if payload['evidence_refs']:
            self.controller._verify_evidence(payload['evidence_refs'])
        # Re-read the handoff hash after parsing to reject a changing source file.
        require(self.controller.snapshot_evidence([path]) == refs, 'Compaction handoff changed while reading')
        return dict(handoff_ref=refs[0], evidence_refs=payload['evidence_refs'])

    def inspect(self, session):
        row = self.db.execute('SELECT data FROM compaction_sessions WHERE id=?', (session,)).fetchone()
        require(row is not None, 'Unknown compaction session')
        return json.loads(row[0])

    def save(self, data):
        self.db.execute('INSERT INTO compaction_sessions VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',
                        (data['session'], data['role'], data['run_id'], encoded(data)))

    def request(self, session, role, run_id, sequence, used_tokens, capacity, safe_point, handoff_path=None):
        policy = self.policy()
        require(policy is not None, 'Configure compaction policy first')
        text(session, 'compaction session')
        require(role in ROLES, 'Unknown compaction role')
        require(role in policy['occupied_percent'], 'Configure an explicit compaction threshold before using optional role ' + role)
        window(capacity)
        require(type(used_tokens) is int and 0 <= used_tokens <= capacity, 'Invalid occupied context tokens')
        require(type(sequence) is int and sequence > 0 and type(safe_point) is bool, 'Invalid compaction observation')
        require(role == 'coordinator' or run_id is not None, 'Specialist compaction requires a counted assignment')
        if run_id is not None:
            run = self.controller.run(run_id)
            require(run['role'] == role and run['state'] not in TERMINAL, 'Compaction must preserve an active role assignment')
        with self.controller.transaction():
            existing = self.db.execute('SELECT data FROM compaction_sessions WHERE id=?', (session,)).fetchone()
            if existing:
                data = json.loads(existing[0])
                require(not data.get('retired', False), 'Retired contexts cannot resume or reset their compaction allowance')
                require((data['role'], data['run_id'], data['capacity']) == (role, run_id, capacity), 'Compaction session identity/window changed')
                if sequence <= data['sequence']:
                    return dict(action='IGNORED', reason='duplicate_or_out_of_order')
            else:
                require(run_id is None or not self.db.execute('SELECT 1 FROM compaction_sessions WHERE run_id=?', (run_id,)).fetchone(), 'Renaming the session cannot reset assignment compaction allowance')
                data = dict(session=session, role=role, run_id=run_id, capacity=capacity, sequence=0, attempts=0,
                            blocked=False, pending=None, epoch=self.controller.scope,
                            policy_fingerprint=fingerprint(policy))
            data['sequence'] = sequence
            occupied = used_tokens * 100 / capacity
            if data['epoch'] != self.controller.scope or data['blocked'] or data['policy_fingerprint'] != fingerprint(policy):
                data.update(action='CHECKPOINT', blocked=True)
            elif occupied >= policy['checkpoint_occupied_percent']:
                data.update(action='CHECKPOINT', blocked=True)
            elif data['pending']:
                data['action'] = 'WAIT_FOR_HOST_CONFIRMATION'
            elif role == 'guardian':
                data['action'] = 'FINISH_INCIDENT_AND_STOP'
            elif occupied < policy['occupied_percent'][role]:
                data['action'] = 'NOT_DUE'
            elif data['attempts'] >= policy['max_compactions_per_session']:
                data.update(action='CHECKPOINT', blocked=True)
            elif not safe_point:
                data['action'] = 'WAIT_FOR_SAFE_POINT'
            elif handoff_path is None:
                data['action'] = 'SAVE_HANDOFF'
            else:
                # A quota/context checkpoint always takes priority over spending on compaction.
                from .monitor import Monitor
                Monitor(self.controller).admit()
                evidence = self.handoff(handoff_path, role, run_id)
                data['attempts'] += 1
                data['pending'] = dict(request_id=uuid.uuid4().hex, used_tokens=used_tokens, **evidence)
                data['action'] = 'COMPACT'
            self.save(data)
        return data

    def confirm(self, session, request_id, sequence, used_tokens, revalidated):
        with self.controller.transaction():
            data = self.inspect(session)
            require(not data.get('retired', False), 'Retired contexts cannot confirm further compaction')
            policy = self.policy()
            require(policy is not None, 'Configure compaction policy first')
            require(type(sequence) is int and sequence > data['sequence'], 'Confirmation needs a new host observation sequence')
            require(type(used_tokens) is int and 0 <= used_tokens <= data['capacity'], 'Invalid compacted context size')
            pending = data['pending']
            require(pending and pending['request_id'] == request_id, 'Unknown or already confirmed compaction request')
            require(type(revalidated) is bool, 'Host must explicitly report handoff revalidation')
            valid = (revalidated and not data['blocked'] and data['epoch'] == self.controller.scope and
                     data['policy_fingerprint'] == fingerprint(policy))
            if data['run_id'] is not None:
                valid = valid and self.controller.run(data['run_id'])['state'] not in TERMINAL
            try:
                self.controller._verify_evidence([pending['handoff_ref']])
                if pending['evidence_refs']:
                    self.controller._verify_evidence(pending['evidence_refs'])
            except (ValueError, OSError):
                valid = False
            reclaimed = (pending['used_tokens'] - used_tokens) * 100 / data['capacity']
            occupied = used_tokens * 100 / data['capacity']
            effective = reclaimed >= policy['min_reclaimed_percent'] and occupied < policy['occupied_percent'][data['role']]
            data.update(sequence=sequence, pending=None, blocked=not (valid and effective),
                        action='CONTINUE' if valid and effective else 'CHECKPOINT', reclaimed_percent=reclaimed,
                        evidence_revalidated=valid, native_confirmation_source='trusted host observation')
            self.save(data)
        return data

    def blocked(self, run_id=None, role=None):
        for row in self.db.execute('SELECT data FROM compaction_sessions'):
            data = json.loads(row[0])
            if data['blocked'] and not data.get('retired', False) and ((run_id is not None and data['run_id'] == run_id) or (role is not None and data['role'] == role)):
                return True
        return False

    def retire(self, session, reconciled=False):
        require(reconciled, 'Reconcile the saved handoff and incomplete work before retiring a context')
        with self.controller.transaction():
            data = self.inspect(session)
            if data['run_id'] is not None:
                require(self.controller.run(data['run_id'])['state'] in TERMINAL, 'Stop or finish the original assignment before a fresh context')
            else:
                observation = self.checkpoints.meta('context_observation')
                require(observation and observation['session'] != session and observation['epoch'] == self.controller.scope and
                        0 <= self.controller.now() - observation['received'] <= 120 and observation['remaining_percent'] > 25,
                        'Supply a fresh healthy observation for the replacement coordinator context')
            data['retired'] = True
            self.save(data)
        return {'retired': True, 'attempts_preserved': data['attempts'], 'design_approved': False}
