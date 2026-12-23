# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Transactional supervision; no model calls, subprocesses, or design approvals."""

from contextlib import contextmanager
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import time
import uuid


class SupervisionError(ValueError):
    """Invalid input or an exhausted assignment allowance."""


def require(condition, message):
    if not condition:
        raise SupervisionError(message)


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def text(value, name, limit=256):
    require(isinstance(value, str) and 0 < len(value) <= limit, f'Invalid {name}')
    return value


def strings(value, name, limit=32):
    require(isinstance(value, list) and len(value) <= limit, f'Invalid {name}')
    for item in value:
        text(item, name)
    require(len(value) == len(set(value)), f'Duplicate {name}')
    return value


@dataclass(frozen=True)
class Policy:
    max_launches: int
    reserved_review: int
    reserved_recovery: int
    max_guardian_calls: int
    max_nonprogress_handoffs: int
    repeated_finding_threshold: int
    liveness_seconds: int
    progress_seconds: int
    run_seconds: int
    wait_seconds: int
    milestone_interval_seconds: int
    max_milestones_per_run: int

    def __post_init__(self):
        for key, value in asdict(self).items():
            require(type(value) is int and value >= 0, f'Invalid policy field {key}')
        for key in ('max_launches', 'max_nonprogress_handoffs', 'repeated_finding_threshold', 'liveness_seconds', 'progress_seconds', 'run_seconds', 'wait_seconds', 'max_milestones_per_run'):
            require(getattr(self, key) > 0, f'{key} must be positive')
        require(self.reserved_review + self.reserved_recovery < self.max_launches, 'Reservations leave no normal launch capacity')
        require(self.max_guardian_calls <= self.reserved_recovery, 'Guardian calls must fit reserved recovery capacity')


ACTIVE = {'STARTING', 'WORKING', 'WAITING_FOR_DEPENDENCY', 'BLOCKED'}
TERMINAL = {'COMPLETED', 'INTERRUPTED', 'FAILED'}
ROLES = {'requirements-analyst', 'requirements-auditor', 'hld-architect', 'hld-auditor', 'lld-architect',
         'lld-auditor', 'implementer', 'tester', 'mutation-tester', 'code-reviewer', 'guardian', 'coordinator'}


def clock_scope():
    from .compat import boot_identifier
    boot = boot_identifier()
    return 'boot:' + boot if boot else 'process:' + str(uuid.uuid4())


class Controller:
    """Single-host trusted-runner API. Source labels are not authentication."""

    def __init__(self, database, workspace, policy=None, clock=time.monotonic, scope=None, observer_session=None):
        self.workspace = Path(workspace).resolve(strict=True)
        self.clock = clock
        self.scope = scope or clock_scope()
        self.session = observer_session or str(uuid.uuid4())
        text(self.session, 'observer session')
        database = Path(database)
        database.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(database, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS work(
                id TEXT PRIMARY KEY, scope_key TEXT NOT NULL UNIQUE,
                launches INTEGER NOT NULL DEFAULT 0, guardian_calls INTEGER NOT NULL DEFAULT 0,
                reviews INTEGER NOT NULL DEFAULT 0, recoveries INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS work_budget_extensions(
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                work_id TEXT NOT NULL REFERENCES work(id),
                previous_limit INTEGER NOT NULL, new_limit INTEGER NOT NULL,
                authority TEXT NOT NULL, reason TEXT NOT NULL, decision_ref TEXT NOT NULL,
                clock_scope TEXT NOT NULL, observed_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS runs(
                id TEXT PRIMARY KEY, work_id TEXT NOT NULL REFERENCES work(id), task_id TEXT NOT NULL,
                agent_id TEXT NOT NULL, role TEXT NOT NULL, category TEXT NOT NULL,
                target TEXT NOT NULL, dependencies TEXT NOT NULL, criteria TEXT NOT NULL,
                state TEXT NOT NULL, sequence INTEGER NOT NULL DEFAULT 0,
                clock_scope TEXT NOT NULL, started REAL NOT NULL, progress_at REAL NOT NULL,
                host_at REAL, host_session TEXT, agent_at REAL, agent_session TEXT,
                milestone_at REAL, milestone_count INTEGER NOT NULL DEFAULT 0,
                waiting_on TEXT NOT NULL DEFAULT '[]', wait_at REAL,
                terminal_order INTEGER, accepted INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS milestones(
                run_id TEXT NOT NULL REFERENCES runs(id), sequence INTEGER NOT NULL,
                evidence TEXT NOT NULL, activity TEXT NOT NULL,
                confirmed INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(run_id, sequence));
            CREATE TABLE IF NOT EXISTS progress(
                work_id TEXT NOT NULL REFERENCES work(id), outcome TEXT NOT NULL,
                signature TEXT NOT NULL, run_id TEXT NOT NULL, verifier TEXT NOT NULL,
                PRIMARY KEY(work_id, outcome), UNIQUE(work_id, signature));
            CREATE TABLE IF NOT EXISTS completion_reconciliations(
                run_id TEXT PRIMARY KEY REFERENCES runs(id),
                replacement_run_id TEXT NOT NULL REFERENCES runs(id),
                verifier TEXT NOT NULL, reason TEXT NOT NULL, criteria TEXT NOT NULL,
                original_evidence TEXT NOT NULL, replacement_evidence TEXT NOT NULL,
                decision_ref TEXT NOT NULL, clock_scope TEXT NOT NULL,
                observed_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS findings(
                work_id TEXT NOT NULL REFERENCES work(id), fingerprint TEXT NOT NULL,
                occurrences INTEGER NOT NULL, resolved INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(work_id, fingerprint));
            CREATE TABLE IF NOT EXISTS finding_reports(
                work_id TEXT NOT NULL, fingerprint TEXT NOT NULL, run_id TEXT NOT NULL,
                PRIMARY KEY(work_id,fingerprint,run_id));
            CREATE TABLE IF NOT EXISTS incidents(
                work_id TEXT NOT NULL REFERENCES work(id), cause TEXT NOT NULL,
                active INTEGER NOT NULL, details TEXT NOT NULL, occurrences INTEGER NOT NULL,
                PRIMARY KEY(work_id, cause));
        ''')
        try:
            with self.transaction():
                existing = self.db.execute("SELECT value FROM metadata WHERE key='policy'").fetchone()
                if existing:
                    schema = self.db.execute("SELECT value FROM metadata WHERE key='schema'").fetchone()
                    require(schema is not None and schema['value'] == '1', 'Unsupported ledger schema')
                    self.policy = Policy(**json.loads(existing['value']))
                    require(policy is None or policy == self.policy, 'Existing policy cannot be silently replaced')
                    saved = self.db.execute("SELECT value FROM metadata WHERE key='workspace'").fetchone()
                    require(saved['value'] == str(self.workspace), 'Ledger belongs to a different workspace')
                else:
                    require(policy is not None, 'An explicit policy is required for a new ledger')
                    self.policy = policy
                    for key, value in (('schema', '1'), ('policy', encoded(asdict(policy))), ('workspace', str(self.workspace))):
                        self.db.execute('INSERT INTO metadata VALUES (?,?)', (key, value))
            self.now()
        except BaseException:
            self.db.close()
            raise

    def launch_limit(self, work_id):
        row = self.db.execute('SELECT new_limit FROM work_budget_extensions WHERE work_id=? ORDER BY sequence DESC LIMIT 1', (work_id,)).fetchone()
        return row['new_limit'] if row else self.policy.max_launches

    def extend_work_budget(self, decision, decision_ref):
        """Apply a trusted coordinator's explicit decision without resetting state."""
        required = {'work_item_id', 'scope_key', 'previous_limit', 'new_limit', 'authority', 'reason'}
        require(isinstance(decision, dict) and set(decision) == required, 'Invalid budget decision fields')
        for key in required - {'previous_limit', 'new_limit'}:
            text(decision[key], key)
        text(decision_ref, 'decision reference', 1024)
        require(type(decision['previous_limit']) is int and type(decision['new_limit']) is int,
                'Budget limits must be integers')
        require(decision['new_limit'] > decision['previous_limit'], 'Budget extension must strictly increase the limit')
        with self.transaction():
            work = self.db.execute('SELECT * FROM work WHERE id=?', (decision['work_item_id'],)).fetchone()
            require(work is not None, 'Unknown work item')
            require(work['scope_key'] == decision['scope_key'], 'Work-item scope is immutable')
            require(self.launch_limit(work['id']) == decision['previous_limit'], 'Stale previous budget limit')
            active = self.db.execute("SELECT 1 FROM runs WHERE work_id=? AND state IN ('STARTING','WORKING','WAITING_FOR_DEPENDENCY','BLOCKED')", (work['id'],)).fetchone()
            require(active is None, 'Reconcile active runs before extending the budget')
            self.db.execute("""INSERT INTO work_budget_extensions(work_id,previous_limit,new_limit,authority,reason,decision_ref,clock_scope,observed_at)
                VALUES (?,?,?,?,?,?,?,?)""", (work['id'], decision['previous_limit'], decision['new_limit'], decision['authority'], decision['reason'], decision_ref, self.scope, self.now()))
        return {'status': 'extended', 'work_item_id': work['id'], 'scope_key': work['scope_key'],
                'previous_limit': decision['previous_limit'], 'new_limit': decision['new_limit'],
                'launches_preserved': work['launches'], 'design_approved': False}

    def close(self):
        self.db.close()

    @contextmanager
    def transaction(self):
        nested = self.db.in_transaction
        savepoint = 'sp_' + uuid.uuid4().hex
        self.db.execute('SAVEPOINT ' + savepoint if nested else 'BEGIN IMMEDIATE')
        try:
            yield
        except BaseException:
            self.db.execute('ROLLBACK TO ' + savepoint if nested else 'ROLLBACK')
            if nested:
                self.db.execute('RELEASE ' + savepoint)
            raise
        else:
            self.db.execute('RELEASE ' + savepoint if nested else 'COMMIT')

    def now(self):
        value = self.clock()
        require(isinstance(value, (int, float)) and math.isfinite(value) and value >= 0, 'Invalid monotonic clock')
        return value

    def run(self, run_id):
        row = self.db.execute('SELECT * FROM runs WHERE id=?', (run_id,)).fetchone()
        require(row is not None, 'Unknown run')
        return row

    def register(self, assignment):
        from .monitor import admission
        admission(self)
        required = {'work_item_id', 'scope_key', 'task_id', 'run_id', 'agent_id', 'role', 'category', 'target_revision', 'dependency_revisions', 'acceptance_criteria'}
        require(isinstance(assignment, dict) and set(assignment) == required, 'Invalid assignment fields')
        for key in required - {'dependency_revisions', 'acceptance_criteria'}:
            text(assignment[key], key)
        require(assignment['role'] in ROLES, 'Unknown role')
        category = assignment['category']
        require(category in {'work', 'review', 'recovery', 'guardian'}, 'Unknown launch category')
        require((category == 'guardian') == (assignment['role'] == 'guardian'), 'Guardian role/category mismatch')
        if category == 'review':
            require(assignment['role'] in {'requirements-auditor', 'hld-auditor', 'lld-auditor', 'tester', 'mutation-tester', 'code-reviewer', 'coordinator'}, 'Review reservation requires a review role')
        dependencies = assignment['dependency_revisions']
        require(isinstance(dependencies, dict) and len(dependencies) <= 32, 'Invalid dependency revisions')
        for key, value in dependencies.items():
            text(key, 'dependency'); text(value, 'dependency revision')
        criteria = strings(assignment['acceptance_criteria'], 'acceptance criteria')
        require(bool(criteria), 'Acceptance criteria are required')
        now = self.now()
        with self.transaction():
            alias = self.db.execute('SELECT id FROM work WHERE scope_key=?', (assignment['scope_key'],)).fetchone()
            require(alias is None or alias['id'] == assignment['work_item_id'], 'Scope already belongs to another work item; reuse its lineage')
            self.db.execute('INSERT OR IGNORE INTO work(id,scope_key) VALUES (?,?)', (assignment['work_item_id'], assignment['scope_key']))
            work = self.db.execute('SELECT * FROM work WHERE id=?', (assignment['work_item_id'],)).fetchone()
            require(work['scope_key'] == assignment['scope_key'], 'Work-item scope is immutable')
            require(not self.db.execute('SELECT 1 FROM runs WHERE id=?', (assignment['run_id'],)).fetchone(), 'Run already registered')
            self._evaluate(now)
            blocking = self.db.execute("SELECT cause FROM incidents WHERE work_id=? AND active=1 AND cause IN ('nonprogress_handoffs','repeated_finding','progress_stalled','dependency_cycle','missing_dependency','clock_unknown','unverified_completion','run_allowance_exceeded')", (work['id'],)).fetchall()
            require(category in {'guardian', 'recovery'} or not blocking, 'Recovery required before another ordinary launch')
            p = self.policy
            remaining = self.launch_limit(work['id']) - work['launches']
            review_reserve = max(0, p.reserved_review - work['reviews'])
            recovery_reserve = max(0, p.reserved_recovery - work['recoveries'])
            protected = recovery_reserve if category == 'review' else review_reserve if category in {'recovery', 'guardian'} else review_reserve + recovery_reserve
            require(remaining > protected, 'Launch allowance exhausted or protected for review/recovery')
            if category == 'guardian':
                require(work['guardian_calls'] < p.max_guardian_calls, 'Guardian-call allowance exhausted')
            self.db.execute('UPDATE work SET launches=launches+1, reviews=reviews+?, recoveries=recoveries+?, guardian_calls=guardian_calls+? WHERE id=?', (category == 'review', category in {'recovery', 'guardian'}, category == 'guardian', work['id']))
            self.db.execute('''INSERT INTO runs(id,work_id,task_id,agent_id,role,category,target,dependencies,criteria,state,clock_scope,started,progress_at)
                VALUES (?,?,?,?,?,?,?,?,?,'STARTING',?,?,?)''', (assignment['run_id'], work['id'], assignment['task_id'], assignment['agent_id'], assignment['role'], category, assignment['target_revision'], encoded(dependencies), encoded(criteria), self.scope, now, now))
        return {'run_id': assignment['run_id'], 'state': 'STARTING', 'launch_reserved': True}

    def ingest(self, event, source, fresh=False):
        require(source in {'runner', 'agent'}, 'Unknown source')
        require(type(fresh) is bool and (not fresh or source == 'runner'), 'Only a fresh runner observation establishes host liveness')
        require(isinstance(event, dict), 'Event must be an object')
        require(type(event.get('v')) is int and event['v'] == 1, 'Unsupported event version')
        text(event.get('run_id'), 'run_id')
        text(event.get('state'), 'state')
        kind = text(event.get('event_type'), 'event_type')
        require(kind in {'pulse', 'milestone', 'state'}, 'Unknown event type')
        limit = 512 if kind == 'pulse' else 2048
        require(len(encoded(event).encode()) <= limit, 'Event exceeds payload limit')
        base = {'v', 'run_id', 'sequence', 'event_type', 'state'}
        allowed = base if kind == 'pulse' else base | {'activity_id', 'evidence_refs', 'finding_fingerprints', 'waiting_on'}
        require(base <= set(event) and set(event) <= allowed, 'Invalid event fields')
        require(type(event['sequence']) is int and event['sequence'] > 0, 'Invalid event sequence')
        require(event['state'] in ACTIVE | TERMINAL, 'Invalid operational state')
        require(kind != 'pulse' or source == 'runner', 'Pulse requires a runner observation')
        evidence = event.get('evidence_refs', [])
        self._evidence_shape(evidence)
        findings = strings(event.get('finding_fingerprints', []), 'finding fingerprints')
        require(not findings or kind == 'milestone' or event['state'] in TERMINAL, 'Findings require a milestone or terminal handoff')
        waiting = strings(event.get('waiting_on', []), 'waiting dependencies')
        if event['state'] == 'WAITING_FOR_DEPENDENCY' and kind != 'pulse':
            require(bool(waiting), 'Dependency wait needs an owner run')
        if kind == 'milestone' or evidence:
            text(event.get('activity_id'), 'activity_id')
        now = self.now()
        with self.transaction():
            run = self.run(event['run_id'])
            if event['sequence'] <= run['sequence']:
                return {'status': 'ignored', 'reason': 'duplicate_or_out_of_order'}
            require(run['state'] in ACTIVE, 'Terminal runs cannot resume; register a new bounded launch')
            require(kind != 'pulse' or event['state'] == run['state'], 'Pulse cannot change operational state')
            if kind == 'milestone':
                require(event['state'] == run['state'], 'Milestones cannot change operational state')
                if run['clock_scope'] == self.scope and run['milestone_at'] is not None and now - run['milestone_at'] < self.policy.milestone_interval_seconds:
                    return {'status': 'rate_limited', 'retry_after_seconds': self.policy.milestone_interval_seconds - (now - run['milestone_at']), 'retain_evidence': True}
            has_milestone = kind == 'milestone' or bool(evidence)
            if has_milestone:
                require(run['milestone_count'] < self.policy.max_milestones_per_run + int(event['state'] in TERMINAL), 'Milestone history allowance exhausted')
                self.db.execute('INSERT INTO milestones(run_id,sequence,evidence,activity) VALUES (?,?,?,?)', (run['id'], event['sequence'], encoded(evidence), event['activity_id']))
                self.db.execute('UPDATE runs SET milestone_count=milestone_count+1,milestone_at=? WHERE id=?', (now, run['id']))
            # Pulses update latest observation only; they do not append event history.
            if source == 'runner' and fresh:
                self.db.execute('UPDATE runs SET host_at=?,host_session=? WHERE id=?', (now, self.session, run['id']))
            elif source == 'agent':
                self.db.execute('UPDATE runs SET agent_at=?,agent_session=? WHERE id=?', (now, self.session, run['id']))
            if kind != 'pulse':
                wait_at = run['wait_at'] if run['state'] == 'WAITING_FOR_DEPENDENCY' else now
                terminal_order = None
                if event['state'] in TERMINAL:
                    terminal_order = self.db.execute('SELECT COALESCE(MAX(terminal_order),0)+1 FROM runs').fetchone()[0]
                self.db.execute('UPDATE runs SET state=?,waiting_on=?,wait_at=?,terminal_order=? WHERE id=?', (event['state'], encoded(waiting), wait_at if event['state'] == 'WAITING_FOR_DEPENDENCY' else None, terminal_order, run['id']))
                for fingerprint in findings:
                    inserted = self.db.execute('INSERT OR IGNORE INTO finding_reports VALUES (?,?,?)', (run['work_id'], fingerprint, run['id'])).rowcount
                    if not inserted:
                        continue
                    self.db.execute('''INSERT INTO findings VALUES (?,?,1,0) ON CONFLICT(work_id,fingerprint)
                        DO UPDATE SET occurrences=occurrences+1,resolved=0''', (run['work_id'], fingerprint))
            self.db.execute('UPDATE runs SET sequence=? WHERE id=?', (event['sequence'], run['id']))
        return {'status': 'accepted', 'run_id': event['run_id'], 'sequence': event['sequence'], 'progress_confirmed': False}

    @staticmethod
    def _evidence_shape(evidence):
        require(isinstance(evidence, list) and len(evidence) <= 8, 'Invalid evidence list')
        for item in evidence:
            require(isinstance(item, dict) and set(item) == {'path', 'sha256'}, 'Evidence needs path and sha256')
            text(item['path'], 'evidence path', 512)
            require(isinstance(item['sha256'], str) and len(item['sha256']) == 64 and all(c in '0123456789abcdef' for c in item['sha256']), 'Invalid evidence hash')
        require(len({item['path'] for item in evidence}) == len(evidence), 'Duplicate evidence paths')

    def snapshot_evidence(self, paths, allow_missing=False):
        """Hash bounded workspace artifacts without claiming semantic progress."""
        require(isinstance(paths, list) and len(paths) <= 8, 'Invalid evidence paths')
        snapshots = []
        for name in paths:
            text(name, 'evidence path', 512)
            relative = Path(name)
            require(not relative.is_absolute() and '..' not in relative.parts and relative.parts, 'Evidence must stay within the workspace')
            require(not any(part.startswith('.') for part in relative.parts), 'Hidden runtime and credential files are not progress evidence')
            path = self.workspace
            for component in relative.parts:
                path = path / component
                require(not path.is_symlink(), 'Symlink evidence is not supported')
            if allow_missing and not path.exists():
                snapshots.append({'path': relative.as_posix(), 'sha256': None})
                continue
            require(path.is_file() and path.stat().st_size <= 2 * 1024 * 1024, 'Evidence is missing or exceeds 2 MiB')
            with path.open('rb') as evidence_file:
                content = evidence_file.read(2 * 1024 * 1024 + 1)
            require(len(content) <= 2 * 1024 * 1024, 'Evidence exceeds 2 MiB')
            snapshots.append({'path': relative.as_posix(), 'sha256': hashlib.sha256(content).hexdigest()})
        require(len({item['path'] for item in snapshots}) == len(snapshots), 'Duplicate evidence paths')
        return snapshots

    def _verify_evidence(self, evidence):
        require(bool(evidence), 'Progress requires referenced evidence')
        snapshots = self.snapshot_evidence([item['path'] for item in evidence])
        require(all(actual['sha256'] == claimed['sha256'] for actual, claimed in zip(snapshots, evidence)), 'Evidence changed since the reported milestone')
        signatures = [item['sha256'] for item in snapshots]
        return hashlib.sha256(encoded(sorted(set(signatures))).encode()).hexdigest()

    def confirm_progress(self, run_id, sequence, outcome_key, verifier, resolved_findings=None):
        text(outcome_key, 'outcome_key'); text(verifier, 'verifier')
        resolved = strings(resolved_findings or [], 'resolved findings')
        now = self.now()
        with self.transaction():
            run = self.run(run_id)
            require(verifier != run['agent_id'], 'The reporting agent cannot verify its own progress')
            milestone = self.db.execute('SELECT * FROM milestones WHERE run_id=? AND sequence=?', (run_id, sequence)).fetchone()
            require(milestone is not None, 'Unknown milestone')
            signature = self._verify_evidence(json.loads(milestone['evidence']))
            duplicate = self.db.execute('SELECT 1 FROM progress WHERE work_id=? AND (outcome=? OR signature=?)', (run['work_id'], outcome_key, signature)).fetchone()
            if duplicate:
                return {'status': 'duplicate_evidence', 'progress_confirmed': False}
            require(run['clock_scope'] == self.scope, 'Clock scope changed; resolve the interrupted assignment before confirming new progress')
            self.db.execute('INSERT INTO progress VALUES (?,?,?,?,?)', (run['work_id'], outcome_key, signature, run_id, verifier))
            self.db.execute('UPDATE milestones SET confirmed=1 WHERE run_id=? AND sequence=?', (run_id, sequence))
            self.db.execute('UPDATE runs SET progress_at=? WHERE work_id=? AND clock_scope=?', (now, run['work_id'], self.scope))
            for fingerprint in resolved:
                require(self.db.execute('SELECT 1 FROM findings WHERE work_id=? AND fingerprint=?', (run['work_id'], fingerprint)).fetchone(), 'Unknown finding resolution')
                self.db.execute('UPDATE findings SET resolved=1 WHERE work_id=? AND fingerprint=?', (run['work_id'], fingerprint))
        return {'status': 'confirmed', 'progress_confirmed': True, 'design_approved': False}

    def accept_completion(self, run_id, verifier, verified_criteria):
        text(verifier, 'verifier')
        strings(verified_criteria, 'verified criteria')
        with self.transaction():
            run = self.run(run_id)
            require(run['state'] == 'COMPLETED', 'Run has not reported completion')
            require(verifier != run['agent_id'], 'Completion requires a distinct verifier')
            require(set(verified_criteria) == set(json.loads(run['criteria'])), 'All assignment criteria must be explicitly verified')
            milestone = self.db.execute('SELECT * FROM milestones WHERE run_id=? ORDER BY sequence DESC LIMIT 1', (run_id,)).fetchone()
            require(milestone is not None and milestone['confirmed'], 'Completion needs confirmed evidence from the latest milestone; the verifier must also check all assignment criteria')
            self._verify_evidence(json.loads(milestone['evidence']))
            self.db.execute('UPDATE runs SET accepted=1 WHERE id=?', (run_id,))
        return {'handoff_accepted': True, 'design_approved': False}

    def reconcile_completion(self, decision, decision_ref):
        """Retain an old claim while recording its accepted same-work successor."""
        fields = {'run_id', 'replacement_run_id', 'verifier', 'reason', 'verified_criteria'}
        require(isinstance(decision, dict) and set(decision) == fields, 'Invalid completion reconciliation fields')
        for name in fields - {'verified_criteria'}:
            text(decision[name], name)
        text(decision_ref, 'decision reference', 512)
        criteria = strings(decision['verified_criteria'], 'verified criteria')
        with self.transaction():
            original = self.run(decision['run_id'])
            replacement = self.run(decision['replacement_run_id'])
            require(original['state'] == 'COMPLETED' and not original['accepted'], 'Original claim must be completed and unaccepted')
            require(original['id'] != replacement['id'] and original['work_id'] == replacement['work_id'], 'Replacement must be a distinct same-work run')
            require(replacement['state'] == 'COMPLETED' and replacement['accepted'], 'Replacement completion must already be accepted')
            require(replacement['terminal_order'] > original['terminal_order'], 'Replacement must complete after original claim')
            require(decision['verifier'] not in (original['agent_id'], replacement['agent_id']), 'Reconciliation requires a distinct verifier')
            require(set(criteria) == set(json.loads(original['criteria'])), 'All original criteria must be explicitly verified')
            require(not self.db.execute('SELECT 1 FROM completion_reconciliations WHERE run_id=?', (original['id'],)).fetchone(), 'Completion already reconciled')
            old = self.db.execute('SELECT * FROM milestones WHERE run_id=? ORDER BY sequence DESC LIMIT 1', (original['id'],)).fetchone()
            new = self.db.execute('SELECT * FROM milestones WHERE run_id=? ORDER BY sequence DESC LIMIT 1', (replacement['id'],)).fetchone()
            require(old is not None, 'Original terminal evidence is required')
            require(new is not None and new['confirmed'], 'Replacement final evidence must be confirmed')
            self._verify_evidence(json.loads(new['evidence']))
            self.db.execute('INSERT INTO completion_reconciliations VALUES (?,?,?,?,?,?,?,?,?,?)', (
                original['id'], replacement['id'], decision['verifier'], decision['reason'],
                encoded(criteria), old['evidence'], new['evidence'], decision_ref, self.scope, self.now()))
        return {'completion_reconciled': True, 'original_accepted': False, 'replacement_run_id': replacement['id'], 'design_approved': False}

    def _evaluate(self, now):
        signals = {}
        def signal(work, cause, detail):
            signals.setdefault((work, cause), []).append(detail)
        runs = self.db.execute('SELECT * FROM runs').fetchall()
        by_id = {r['id']: r for r in runs}
        waits = {}
        for run in runs:
            if run['state'] not in ACTIVE:
                reconciled = self.db.execute('SELECT 1 FROM completion_reconciliations WHERE run_id=?', (run['id'],)).fetchone()
                if run['state'] == 'COMPLETED' and not run['accepted'] and not reconciled:
                    signal(run['work_id'], 'unverified_completion', run['id'])
                continue
            if run['clock_scope'] != self.scope or now < run['started']:
                signal(run['work_id'], 'clock_unknown', run['id'])
                continue
            if now - run['started'] >= self.policy.run_seconds:
                signal(run['work_id'], 'run_allowance_exceeded', run['id'])
            observations = [run[key] for key, session_key in (('host_at', 'host_session'), ('agent_at', 'agent_session')) if run[session_key] == self.session and run[key] is not None]
            if not observations:
                signal(run['work_id'], 'liveness_unknown', run['id'])
            elif now - max(observations) >= self.policy.liveness_seconds:
                signal(run['work_id'], 'telemetry_stale', run['id'])
            if run['state'] == 'WAITING_FOR_DEPENDENCY':
                dependencies = json.loads(run['waiting_on'])
                waits[run['id']] = [dep for dep in dependencies if dep in by_id and by_id[dep]['state'] in ACTIVE]
                for dep in dependencies:
                    if dep not in by_id or (by_id[dep]['state'] in TERMINAL and not by_id[dep]['accepted']):
                        signal(run['work_id'], 'missing_dependency', f'{run["id"]}:{dep}')
                if now - run['wait_at'] >= self.policy.wait_seconds:
                    signal(run['work_id'], 'dependency_wait_exceeded', run['id'])
            elif now - run['progress_at'] >= self.policy.progress_seconds:
                signal(run['work_id'], 'progress_stalled', run['id'])
        # Reachability detects cycles without recursion-depth dependence.
        for origin in waits:
            pending = list(waits[origin]); visited = set()
            while pending:
                node = pending.pop()
                if node == origin:
                    signal(by_id[origin]['work_id'], 'dependency_cycle', origin)
                    break
                if node not in visited:
                    visited.add(node); pending.extend(waits.get(node, []))
        for work in self.db.execute('SELECT * FROM work').fetchall():
            ended = self.db.execute('''SELECT r.id, EXISTS(SELECT 1 FROM milestones m WHERE m.run_id=r.id AND m.confirmed=1) AS progressed
                FROM runs r WHERE r.work_id=? AND r.terminal_order IS NOT NULL ORDER BY r.terminal_order DESC''', (work['id'],)).fetchall()
            streak = 0
            for ended_run in ended:
                if ended_run['progressed']:
                    break
                streak += 1
            if streak >= self.policy.max_nonprogress_handoffs:
                signal(work['id'], 'nonprogress_handoffs', str(streak))
            for finding in self.db.execute('SELECT fingerprint FROM findings WHERE work_id=? AND resolved=0 AND occurrences>=?', (work['id'], self.policy.repeated_finding_threshold)):
                signal(work['id'], 'repeated_finding', finding['fingerprint'])
        self.db.execute('UPDATE incidents SET active=0 WHERE active=1')
        for (work, cause), details in signals.items():
            details = encoded(sorted(set(details)))
            self.db.execute('''INSERT INTO incidents VALUES (?,?,1,?,1) ON CONFLICT(work_id,cause)
                DO UPDATE SET active=1,details=excluded.details,occurrences=incidents.occurrences + CASE WHEN incidents.details!=excluded.details THEN 1 ELSE 0 END''', (work, cause, details))
        return [{'work_item_id': work, 'cause': cause, 'details': sorted(set(details)), 'action': 'diagnose', 'automatic_cancellation': False} for (work, cause), details in sorted(signals.items())]

    def inspect(self):
        with self.transaction():
            alerts = self._evaluate(self.now())
            work = [dict(row) for row in self.db.execute('SELECT * FROM work ORDER BY id')]
            runs = [dict(row) for row in self.db.execute('SELECT id,work_id,task_id,agent_id,role,category,state,sequence,accepted FROM runs ORDER BY id')]
            for item in work:
                item['max_launches'] = self.launch_limit(item['id'])
                item['remaining_launches'] = item['max_launches'] - item['launches']
                item['budget_extensions'] = [dict(row) for row in self.db.execute('SELECT * FROM work_budget_extensions WHERE work_id=? ORDER BY sequence', (item['id'],))]
            reconciliations = [dict(row) for row in self.db.execute('SELECT * FROM completion_reconciliations ORDER BY run_id')]
        return {'work_items': work, 'runs': runs, 'alerts': alerts, 'completion_reconciliations': reconciliations, 'observer_session': self.session,
                'supervision': 'checkpoint-based; no external runner attached',
                'in_flight_cancellation': 'unsupported', 'model_calls': 0,
                'metered_tokens': None, 'metered_cost': None}
