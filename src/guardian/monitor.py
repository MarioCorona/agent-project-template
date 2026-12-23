# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Project binding for shared quota gates, context hooks, and recovery saves."""

import json
from pathlib import Path
import time
import sqlite3

from .checkpoint import Checkpoints
from .controller import ACTIVE, encoded, require, text
from .quota import QuotaRegistry, STAGES, number, validate_policy
from .quota_reader import CodexQuotaReader


class Monitor:
    def __init__(self, controller):
        self.controller = controller
        self.checkpoints = Checkpoints(controller)
        self.binding = self.checkpoints.meta('monitor_binding')

    def configure(self, settings):
        keys = {'v', 'registry', 'account_scope', 'provider', 'policy', 'auto_checkpoint', 'drain_seconds', 'git'}
        require(isinstance(settings, dict) and set(settings) == keys and type(settings['v']) is int and settings['v'] == 1, 'Invalid monitor binding')
        require(settings['provider'] in {'codex', 'external'}, 'Unsupported quota provider')
        require(type(settings['auto_checkpoint']) is bool, 'Invalid auto_checkpoint')
        validate_policy(settings['policy'])
        compaction = self.checkpoints.meta('compaction_policy')
        if compaction:
            require(compaction['checkpoint_occupied_percent'] <= 100 - settings['policy']['thresholds']['context'][1],
                    'Monitor context checkpoint would precede the compaction fallback; reconcile policies')
        number(settings['drain_seconds'], 'drain_seconds', settings['policy']['closure_seconds'])
        require(Path(settings['registry']).is_absolute(), 'Shared registry needs an explicit absolute path')
        git = settings['git']
        require(isinstance(git, dict) and set(git) == {'commit', 'push', 'remote', 'branch'}, 'Invalid checkpoint Git policy')
        require(type(git['commit']) is bool and type(git['push']) is bool and (not git['push'] or git['commit']), 'Push requires commit authorization')
        for key in ('branch', 'remote'):
            text(git[key], key, 128)
            require(not git[key].startswith('-') and not any(c in git[key] for c in '\n\r\0'), 'Invalid Git destination')
        registry = QuotaRegistry(settings['registry'], settings['account_scope'], settings['policy'])
        registry.close()
        self.checkpoints.set_meta('monitor_binding', settings)
        self.binding = settings
        return {'configured': True, 'admission_requires_fresh_quota': True}

    def registry(self):
        require(self.binding is not None, 'Configure project monitoring first')
        require(Path(self.binding['registry']).is_file(), 'Shared quota registry is missing; reconcile it instead of resetting account gates')
        return QuotaRegistry(self.binding['registry'], self.binding['account_scope'], self.binding['policy'])

    def context(self, session, sequence, remaining):
        text(session, 'context session')
        require(type(sequence) is int and sequence > 0, 'Invalid context sequence')
        number(remaining, 'context remaining', 100)
        require(self.binding is not None, 'Configure project monitoring first')
        with self.controller.transaction():
            old = self.checkpoints.meta('context_observation')
            if old and old['session'] == session and sequence <= old['sequence']:
                return {'status': 'ignored'}
            thresholds = self.binding['policy']['thresholds']['context']
            level = 3 if remaining <= thresholds[2] else 2 if remaining <= thresholds[1] else 1 if remaining <= thresholds[0] else 0
            self.checkpoints.set_meta('context_observation', dict(session=session, sequence=sequence,
                remaining_percent=remaining, received=self.controller.now(), epoch=self.controller.scope))
            if level >= 2:
                self.checkpoints.set_meta('context_latch', max(self.checkpoints.meta('context_latch', 0), level))
        return self.status()

    def status(self, ignore_checkpoint=False):
        compaction_blocked = False
        if self.controller.db.execute("SELECT 1 FROM sqlite_master WHERE name='compaction_sessions'").fetchone():
            compaction_blocked = any(data['blocked'] and not data.get('retired', False) for data in
                                    (json.loads(row[0]) for row in self.controller.db.execute('SELECT data FROM compaction_sessions')))
        if not self.binding:
            blocked = compaction_blocked or (bool(self.checkpoints.meta('checkpoint_requested')) and not ignore_checkpoint)
            return dict(enabled=False, admission=not blocked, stage='CHECKPOINT' if blocked else 'DISABLED',
                        stop_active=blocked, drain_seconds=0)
        try:
            registry = self.registry()
            try:
                active = False
                if self.controller.db.execute("SELECT 1 FROM sqlite_master WHERE name='executions'").fetchone():
                    active = any(json.loads(row[0])['state'] in {'CLAIMED', 'RUNNING'} for row in self.controller.db.execute('SELECT observation FROM executions'))
                registry.project(self.controller.workspace, active)
                quota = registry.status()
            finally:
                registry.close()
        except (ValueError, OSError, sqlite3.Error):
            quota = dict(stage='UNKNOWN', admission=False, stop_active=True, reason='quota_registry_unavailable', windows=[])
        observation = self.checkpoints.meta('context_observation')
        latch = self.checkpoints.meta('context_latch', 0)
        context = dict(stage='UNKNOWN', remaining_percent=None)
        fresh = observation and observation['epoch'] == self.controller.scope and 0 <= self.controller.now() - observation['received'] <= 120
        if fresh:
            remaining = observation['remaining_percent']
            thresholds = self.binding['policy']['thresholds']['context']
            level = 3 if remaining <= thresholds[2] else 2 if remaining <= thresholds[1] else 1 if remaining <= thresholds[0] else 0
            context = dict(stage=STAGES[max(level, latch)], remaining_percent=remaining)
        elif latch >= 2:
            context['stage'] = STAGES[latch]
        context_blocked = context['stage'] in {'CHECKPOINT', 'EMERGENCY'} or (not fresh and self.binding['policy']['context_required'])
        context_stop = context['stage'] in {'CHECKPOINT', 'EMERGENCY'} or (not fresh and self.binding['policy']['context_required'])
        pending = bool(self.checkpoints.meta('checkpoint_requested')) and not ignore_checkpoint
        context_blocked = context_blocked or compaction_blocked
        context_stop = context_stop or compaction_blocked
        quota_level = 3 if quota['stage'] == 'EMERGENCY' else 2 if not quota['admission'] else 1 if quota['stage'] == 'PREPARE' else 0
        level = max(quota_level, 2 if context_blocked or pending else 1 if context['stage'] == 'PREPARE' else 0,
                    3 if context['stage'] == 'EMERGENCY' else 0)
        return dict(enabled=True, stage=STAGES[level], admission=quota['admission'] and not context_blocked and not pending,
                    stop_active=quota.get('stop_active', False) or context_stop or pending, quota=quota, context=context,
                    drain_seconds=0 if level >= 3 else self.binding['drain_seconds'])

    def refresh(self):
        try:
            registry = self.registry()
        except (ValueError, OSError, sqlite3.Error):
            return self.status()['quota']
        try:
            lease = registry.claim_poll()
            if lease:
                error = None
                try:
                    require(self.binding['provider'] == 'codex', 'External provider needs fresh observations from its host')
                    registry.observe(CodexQuotaReader().read(), lease_owner=lease)
                except (ValueError, OSError, TimeoutError, RecursionError) as failure:
                    error = failure
                finally:
                    registry.finish_poll(lease, error)
            result = registry.status()
            result['poll_error'] = registry.get('poll_error')
            return result
        finally:
            registry.close()

    def admit(self, provider=None):
        if self.binding and provider is not None:
            require(self.binding['provider'] in {'external', provider}, 'Quota binding does not cover the requested runtime provider')
        status = self.status()
        require(status['admission'], 'Quota/context admission is closed; refresh telemetry and preserve/reconcile the checkpoint')
        return status

    def checkpoint_if_safe(self, status=None):
        status = status or self.status()
        if not self.binding or not self.binding['auto_checkpoint'] or status['admission']:
            return None
        self.checkpoints.set_meta('checkpoint_requested', status)
        # Never commit application changes while a supervised child may still write.
        if self.controller.db.execute("SELECT 1 FROM sqlite_master WHERE name='executions'").fetchone():
            for row in self.controller.db.execute('SELECT run_id,observation FROM executions'):
                if json.loads(row['observation'])['state'] in {'CLAIMED', 'RUNNING'}:
                    return {'phase': 'WAITING_FOR_RUNNERS', 'model_calls': 0}
        with self.controller.transaction():
            attempted = self.checkpoints.meta('checkpoint_attempted')
            if attempted:
                return attempted
            self.checkpoints.set_meta('checkpoint_attempted', {'phase': 'STARTED', 'model_calls': 0})
        try:
            result = self.checkpoints.preserve(status)
        except (ValueError, OSError) as error:
            result = {'phase': 'FAILED', 'error': str(error)[:512], 'model_calls': 0}
        self.checkpoints.set_meta('checkpoint_attempted', None if result['phase'] == 'BUSY' else result)
        return result

    def resume_context(self, session):
        observation = self.checkpoints.meta('context_observation')
        require(observation and observation['session'] == session and observation['epoch'] == self.controller.scope,
                'A fresh host observation for the resumed conversation is required')
        require(0 <= self.controller.now() - observation['received'] <= 120, 'Context observation is stale')
        threshold = self.binding['policy']['thresholds']['context'][1] + self.binding['policy']['hysteresis_points']
        require(observation['remaining_percent'] > threshold, 'Context capacity has not recovered')
        self.checkpoints.set_meta('context_latch', 0)
        return self.status()

    def resume_project(self, reconciled=False):
        require(reconciled, 'Reconcile project files, incomplete checks, and checkpoint receipts first')
        require(self.status(ignore_checkpoint=True)['admission'], 'Account quota or context still inhibits work')
        if self.controller.db.execute("SELECT 1 FROM sqlite_master WHERE name='executions'").fetchone():
            require(not any(json.loads(row[0])['state'] in {'CLAIMED', 'RUNNING'} for row in self.controller.db.execute('SELECT observation FROM executions')),
                    'Reconcile active or orphaned execution claims before resuming the project')
        with self.controller.transaction():
            self.checkpoints.set_meta('checkpoint_requested', None)
            self.checkpoints.set_meta('active_checkpoint', None)
            self.checkpoints.set_meta('checkpoint_attempted', None)
        return self.status()


def admission(controller):
    return Monitor(controller).admit()
