# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Shared account observations and deterministic quota admission; no inference."""

from contextlib import contextmanager
import json
import math
from pathlib import Path
import sqlite3
import time
import uuid

from .controller import clock_scope, encoded, require, text

STAGES = ('NORMAL', 'PREPARE', 'CHECKPOINT', 'EMERGENCY')


def number(value, name, maximum=1e12):
    require(type(value) in (int, float) and math.isfinite(value) and 0 <= value <= maximum, 'Invalid ' + name)
    return value


def validate_policy(policy):
    keys = {'v', 'thresholds', 'poll_seconds', 'closure_seconds', 'delay_seconds', 'margin_points',
            'burst_points', 'stale_grace_seconds', 'hysteresis_points', 'resume_seconds', 'context_required'}
    require(isinstance(policy, dict) and set(policy) == keys and type(policy['v']) is int and policy['v'] == 1, 'Invalid monitor policy')
    require(isinstance(policy['thresholds'], dict) and set(policy['thresholds']) == {'short', 'weekly', 'context'}, 'Invalid threshold windows')
    for values in policy['thresholds'].values():
        require(isinstance(values, list) and len(values) == 3, 'Thresholds require prepare, checkpoint, emergency')
        for value in values:
            number(value, 'threshold', 100)
        require(100 >= values[0] > values[1] > values[2] >= 0, 'Thresholds must decrease')
    require(isinstance(policy['poll_seconds'], dict) and set(policy['poll_seconds']) == {'normal', 'prepare', 'checkpoint'}, 'Invalid polling stages')
    for value in policy['poll_seconds'].values():
        require(type(value) is int and 1 <= value <= 3600, 'Invalid polling interval')
    for key in keys - {'v', 'thresholds', 'poll_seconds', 'context_required'}:
        number(policy[key], key, 3600 if key.endswith('seconds') else 100)
    require(policy['closure_seconds'] > 0 and policy['resume_seconds'] >= 1, 'Closure and resume windows must be positive')
    require(type(policy['context_required']) is bool, 'Invalid context_required')
    return policy


def validate_sample(sample):
    require(isinstance(sample, dict) and set(sample) == {'v', 'sequence', 'windows', 'exhausted'}, 'Invalid quota sample')
    require(type(sample['v']) is int and sample['v'] == 1, 'Invalid quota schema')
    require(type(sample['sequence']) is int and 0 < sample['sequence'] < 2**63, 'Invalid quota sequence')
    require(type(sample['exhausted']) is bool, 'Invalid exhausted flag')
    require(isinstance(sample['windows'], list) and len(sample['windows']) <= 16, 'Invalid quota windows')
    seen = set()
    for window in sample['windows']:
        require(isinstance(window, dict) and set(window) == {'bucket', 'duration_minutes', 'resets_at', 'used_percent'}, 'Invalid quota window')
        text(window['bucket'], 'quota bucket', 128)
        require(type(window['duration_minutes']) is int and 0 < window['duration_minutes'] <= 525600, 'Invalid window duration')
        require(type(window['resets_at']) is int and window['resets_at'] > 0, 'Invalid reset time')
        number(window['used_percent'], 'used percent', 100)
        key = (window['bucket'], window['duration_minutes'])
        require(key not in seen, 'Duplicate quota window')
        seen.add(key)
    require(len(encoded(sample).encode()) <= 8192, 'Quota sample exceeds 8 KiB')


class QuotaRegistry:
    """One explicit database per opaque provider/account scope on a trusted host."""

    def __init__(self, path, scope, policy=None, clock=time.monotonic, epoch=None, wall=time.time):
        self.clock, self.epoch, self.wall = clock, epoch or clock_scope(), wall
        text(scope, 'account scope')
        path = Path(path).absolute()
        require(not any(parent.is_symlink() for parent in (path, *path.parents)), 'Quota registry cannot use symlinks')
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS samples(sequence INTEGER PRIMARY KEY,received REAL,epoch TEXT,sample TEXT);
            CREATE TABLE IF NOT EXISTS projects(path TEXT PRIMARY KEY,seen REAL,epoch TEXT,active INTEGER);''')
        try:
            with self.transaction():
                saved = self.get('scope')
                if saved is None:
                    require(policy is not None, 'Initialize shared quota policy first')
                    validate_policy(policy)
                    self.set('scope', scope); self.set('policy', policy); self.set('latch', 0)
                else:
                    require(saved == scope, 'Quota registry belongs to another account scope')
                    require(policy is None or policy == self.get('policy'), 'Shared account policy differs; reconcile participating project settings')
            self.policy = validate_policy(self.get('policy'))
        except BaseException:
            self.close()
            raise

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
        except BaseException:
            self.db.execute('ROLLBACK')
            raise
        else:
            self.db.execute('COMMIT')

    def get(self, key, default=None):
        row = self.db.execute('SELECT value FROM meta WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        self.db.execute('INSERT INTO meta VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, encoded(value)))

    def observe(self, sample, lease_owner=None):
        validate_sample(sample)
        with self.transaction():
            last = self.db.execute('SELECT MAX(sequence) FROM samples').fetchone()[0]
            if lease_owner is not None:
                lease = self.get('poll_lease', {})
                require(lease.get('owner') == lease_owner and lease.get('epoch') == self.epoch and lease.get('until', 0) > self.clock(), 'Quota poll lease lost before observation')
                sample = dict(sample, sequence=(last or 0) + 1)
            if last is not None and sample['sequence'] <= last:
                return {'status': 'ignored', 'reason': 'duplicate_or_out_of_order'}
            self.db.execute('INSERT INTO samples VALUES (?,?,?,?)', (sample['sequence'], self.clock(), self.epoch, encoded(sample)))
            self.db.execute('DELETE FROM samples WHERE sequence NOT IN (SELECT sequence FROM samples ORDER BY sequence DESC LIMIT 32)')
            known = {tuple(key) for key in self.get('known_windows', [])}
            known.update((w['bucket'], w['duration_minutes']) for w in sample['windows'])
            self.set('known_windows', sorted(known))
            result = self._evaluate()
            self.set('last_poll_seconds', result['poll_seconds'])
            if result['level'] >= 2:
                self.set('latch', max(self.get('latch', 0), result['level']))
        return self.status()

    def _evaluate(self):
        rows = self.db.execute('SELECT * FROM samples ORDER BY sequence DESC LIMIT 32').fetchall()
        latch = self.get('latch', 0)
        poll = self.get('last_poll_seconds', self.policy['poll_seconds']['normal'])
        if not rows or rows[0]['epoch'] != self.epoch:
            return dict(level=2, stage='UNKNOWN', admission=False, reason='quota_unobserved', windows=[], poll_seconds=poll, stop_active=True)
        age = self.clock() - rows[0]['received']
        if age < 0 or age > 2 * poll:
            return dict(level=2, stage='UNKNOWN', admission=False, reason='quota_stale', age_seconds=age,
                        stop_active=age < 0 or age > 2 * poll + self.policy['stale_grace_seconds'], windows=[], poll_seconds=poll)
        latest = json.loads(rows[0]['sample'])
        keys = {(w['bucket'], w['duration_minutes']) for w in latest['windows']}
        known = {tuple(key) for key in self.get('known_windows', [])}
        if not keys or not known <= keys:
            return dict(level=2, stage='UNKNOWN', admission=False, reason='quota_windows_missing', windows=[], poll_seconds=poll, stop_active=True)
        level, results = (3 if latest['exhausted'] else 0), []
        for window in latest['windows']:
            if window['resets_at'] <= self.wall():
                return dict(level=2, stage='UNKNOWN', admission=False, reason='quota_reset_needs_refresh', windows=[], poll_seconds=poll, stop_active=True)
            kind = 'weekly' if window['duration_minutes'] >= 10080 else 'short'
            prepare, checkpoint, emergency = self.policy['thresholds'][kind]
            series = []
            for row in reversed(rows):
                if row['epoch'] != self.epoch:
                    continue
                old = json.loads(row['sample'])
                match = next((w for w in old['windows'] if (w['bucket'], w['duration_minutes'], w['resets_at']) ==
                              (window['bucket'], window['duration_minutes'], window['resets_at'])), None)
                if match:
                    series.append((row['received'], match['used_percent']))
            rates = [max(0, (b[1] - a[1]) * 60 / (b[0] - a[0])) for a, b in zip(series, series[1:]) if b[0] > a[0]]
            rate = max(rates) if len(series) >= 3 and series[-1][0] - series[0][0] >= 30 and rates else None
            active = self.db.execute('SELECT COUNT(*) FROM projects WHERE epoch=? AND seen>? AND active=1', (self.epoch, self.clock() - 120)).fetchone()[0]
            reserve = ((rate or 0) * (self.policy['closure_seconds'] + self.policy['delay_seconds']) / 60 +
                       self.policy['margin_points'] + self.policy['burst_points'] * max(1, active))
            threshold = max(checkpoint, reserve)
            remaining = 100 - window['used_percent']
            current = 3 if remaining <= emergency else 2 if remaining <= threshold else 1 if remaining <= max(prepare, threshold + self.policy['hysteresis_points']) else 0
            level = max(level, current)
            results.append(dict(window, kind=kind, remaining_percent=remaining, checkpoint_threshold=threshold,
                                estimated_rate_points_per_minute=rate, sample_count=len(series)))
        stage = STAGES[max(level, latch)]
        poll = self.policy['poll_seconds']['checkpoint' if max(level, latch) >= 2 else 'prepare' if level == 1 else 'normal']
        return dict(level=level, stage=stage, admission=max(level, latch) < 2, reason='account_quota',
                    windows=results, age_seconds=age, stop_active=max(level, latch) >= 2, poll_seconds=poll)

    def status(self):
        with self.transaction():
            result = self._evaluate()
            if result['stage'] not in {'UNKNOWN'} and result['level'] >= 2:
                self.set('latch', max(self.get('latch', 0), result['level']))
        return result

    def project(self, workspace, active):
        with self.transaction():
            self.db.execute('INSERT INTO projects VALUES (?,?,?,?) ON CONFLICT(path) DO UPDATE SET seen=excluded.seen,epoch=excluded.epoch,active=excluded.active',
                            (str(workspace), self.clock(), self.epoch, int(active)))
            self.db.execute('DELETE FROM projects WHERE epoch<>? OR seen<?', (self.epoch, self.clock() - 120))

    def resume(self, reconciled=False):
        require(reconciled, 'Reconcile project checkpoints before resuming account work')
        with self.transaction():
            result = self._evaluate()
            require(result['stage'] != 'UNKNOWN' and result['level'] < 2, 'Quota has not recovered')
            require(all(w['remaining_percent'] > w['checkpoint_threshold'] + self.policy['hysteresis_points'] for w in result['windows']), 'Quota recovery lacks hysteresis')
            rows = self.db.execute('SELECT * FROM samples ORDER BY sequence DESC LIMIT 2').fetchall()
            require(len(rows) == 2 and all(r['epoch'] == self.epoch for r in rows) and rows[0]['received'] - rows[1]['received'] >= self.policy['resume_seconds'], 'Two separated fresh recovery observations are required')
            prior = json.loads(rows[1]['sample'])
            for window in result['windows']:
                old = next((w for w in prior['windows'] if w['bucket'] == window['bucket'] and w['duration_minutes'] == window['duration_minutes'] and w['resets_at'] == window['resets_at']), None)
                require(old and 100 - old['used_percent'] > window['checkpoint_threshold'] + self.policy['hysteresis_points'], 'Prior recovery observation is not healthy in the same reset epoch')
            self.set('latch', 0)
        return self.status()

    def claim_poll(self):
        """Lease one bounded provider read across cooperating processes."""
        with self.transaction():
            now = self.clock()
            lease = self.get('poll_lease', {})
            if lease.get('epoch') == self.epoch and lease.get('until', 0) > now:
                return None
            due = self.get('poll_due', {})
            if due.get('epoch') == self.epoch and due.get('at', 0) > now:
                return None
            owner = uuid.uuid4().hex
            self.set('poll_lease', dict(owner=owner, epoch=self.epoch, until=now + 25))
            return owner

    def finish_poll(self, owner, error=None):
        with self.transaction():
            lease = self.get('poll_lease', {})
            require(lease.get('owner') == owner and lease.get('epoch') == self.epoch, 'Quota poll lease lost')
            self.set('poll_lease', {})
            self.set('poll_due', dict(epoch=self.epoch, at=self.clock() + self._evaluate()['poll_seconds']))
            self.set('poll_error', str(error)[:256] if error else None)
