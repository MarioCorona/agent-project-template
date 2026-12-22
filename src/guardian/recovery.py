# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Opt-in, budgeted fresh-context recovery without invented occupancy measurements."""

import hashlib
import json

from .checkpoint import Checkpoints, runtime_path, safe_path, digest
from .controller import ACTIVE, encoded, require
from .compaction import Compaction
from .monitor import Monitor
from .routing import RuntimeRouter, SPECIALISTS


def policy_fingerprint(policy):
    return hashlib.sha256(encoded(policy).encode()).hexdigest()


class ContextRecovery:
    def __init__(self, controller):
        self.controller = controller
        self.checkpoints = Checkpoints(controller)

    def configure(self, policy):
        require(isinstance(policy, dict) and set(policy) == {'v', 'enabled', 'max_seconds'} and
                type(policy['v']) is int and policy['v'] == 1 and type(policy['enabled']) is bool and
                type(policy['max_seconds']) is int and 1 <= policy['max_seconds'] <= 60,
                'Invalid context recovery policy; use an explicit 1..60 second bound')
        self.checkpoints.set_meta('context_recovery_policy', policy)
        return dict(configured=True, enabled=policy['enabled'], model_calls=0)

    def policy(self):
        policy = self.checkpoints.meta('context_recovery_policy')
        require(policy and policy['enabled'], 'Explicitly enable bounded fresh-context recovery first')
        return policy

    def validate_plan(self, plan, transport):
        recovery = plan.get('context_recovery')
        if not recovery:
            return None
        provider = plan['requested']['provider']
        fresh_host = (transport in {'app-server', 'host'} and provider == 'codex') or (transport == 'host' and provider == 'claude')
        require(fresh_host, 'Context recovery requires one fresh host conversation (Codex App Server or Claude stream); resume/fork/exec are not supported')
        require(recovery['policy_fingerprint'] == policy_fingerprint(self.policy()), 'Context recovery policy changed')
        binding = self.checkpoints.meta('monitor_binding')
        require(binding and binding['policy']['context_required'] is False,
                'Strict context measurement remains required by this project')
        self.verify_sources(recovery)
        findings = [row[0] for row in self.controller.db.execute(
            'SELECT fingerprint FROM findings WHERE work_id=? AND resolved=0 ORDER BY fingerprint', (plan['work_item_id'],))]
        require(findings == recovery['open_findings'], 'Open findings changed; reconcile the reserved recovery packet')
        return recovery

    def verify_sources(self, recovery):
        self.controller._verify_evidence([recovery['handoff_ref']])
        if recovery['evidence_refs']:
            self.controller._verify_evidence(recovery['evidence_refs'])
        self.controller._verify_evidence(recovery['checkpoint_refs'])

    def reserve(self, previous_run, assignment, handoff_path, reconciled=False):
        require(reconciled is True, 'Reconcile the checkpoint, incomplete work, and handoff before recovery')
        policy = self.policy()
        c, cp = self.controller, self.checkpoints
        router, compactor = RuntimeRouter(c), Compaction(c)
        # Retiring old gates and reserving the counted successor are one transaction.
        # Quota, source, or allowance failure restores every old gate and counter.
        with c.transaction():
            binding = cp.meta('monitor_binding')
            require(binding and binding['policy']['context_required'] is False,
                    'Strict context measurement remains required by this project')
            require(not any(dict(row)['state'] in ACTIVE for row in c.db.execute('SELECT state FROM runs')),
                    'An active project assignment still exists')
            if c.db.execute("SELECT 1 FROM sqlite_master WHERE name='executions'").fetchone():
                require(not any(json.loads(row[0])['state'] in {'CLAIMED', 'RUNNING'} for row in c.db.execute('SELECT observation FROM executions')),
                        'Reconcile active or orphaned process claims first')
            old = c.run(previous_run)
            require(old['role'] in SPECIALISTS and old['state'] in {'INTERRUPTED', 'FAILED'} and not old['accepted'],
                    'Recovery requires an interrupted or failed specialist assignment')
            require(isinstance(assignment, dict), 'Recovery assignment must be an object')
            lineage = dict(work_item_id=old['work_id'], task_id=old['task_id'], role=old['role'], category='recovery',
                target_revision=old['target'], dependency_revisions=json.loads(old['dependencies']),
                acceptance_criteria=json.loads(old['criteria']),
                scope_key=c.db.execute('SELECT scope_key FROM work WHERE id=?', (old['work_id'],)).fetchone()[0])
            require(all(assignment.get(k) == v for k, v in lineage.items()), 'Recovery must preserve the work, scope, task, role, revisions, and acceptance criteria')
            plans = [json.loads(row[0]) for row in c.db.execute('SELECT plan FROM runtime_plans WHERE work_id=?', (old['work_id'],))]
            require(not any(p.get('context_recovery') for p in plans), 'Only one bounded context recovery is allowed per logical work item')
            prior = router.get_plan(previous_run)
            require(prior['requested']['provider'] == 'codex' and prior['policy_fingerprint'] == router.policy()[1],
                    'Reconcile provider or routing policy changes before context recovery')
            identifier = cp.meta('active_checkpoint')
            require(identifier, 'Preserve a project checkpoint before preparing recovery')
            journal = json.loads(runtime_path(c.workspace, 'checkpoints/' + identifier + '.json').read_text())
            phase = 'PUSHED' if binding['git']['push'] else 'COMMITTED' if binding['git']['commit'] else 'FILES_SAVED'
            require(journal['phase'] == phase and journal['error'] is None and
                    (phase != 'PUSHED' or journal['push_verified']), 'Finish and reconcile the authorized checkpoint save first')
            for name, item in journal['files'].items():
                # Compare exact bytes: text-mode reads would normalize CRLF and change the hash.
                require(digest(safe_path(c.workspace, name).read_bytes().decode('utf-8')) == item['after'], 'Managed checkpoint changed; reconcile it first')
            require(handoff_path in journal['record']['owned_paths'], 'The recovery handoff must be owned by the preserved checkpoint')
            handoff = compactor.handoff(handoff_path, old['role'], previous_run)
            retired = []
            for row in c.db.execute('SELECT data FROM compaction_sessions WHERE run_id=?', (previous_run,)):
                state = json.loads(row[0])
                require(not state.get('retired'), 'The source context was already retired')
                if state.get('pending'):
                    c._verify_evidence([state['pending']['handoff_ref']])
                    if state['pending']['evidence_refs']:
                        c._verify_evidence(state['pending']['evidence_refs'])
                compactor.retire(state['session'], reconciled=True)
                retired.append(state['session'])
            observation = cp.meta('context_observation')
            # Never clear pressure belonging to an unrelated coordinator/context.
            if observation and observation['session'] in retired:
                cp.set_meta('context_observation', None)
                cp.set_meta('context_latch', 0)
            Monitor(c).resume_project(reconciled=True)
            plan = router.reserve(assignment, task_class=prior['task_class'])
            require(plan['profile_name'] == prior['profile_name'], 'Fresh-context recovery cannot change the model profile')
            findings = [row[0] for row in c.db.execute('SELECT fingerprint FROM findings WHERE work_id=? AND resolved=0 ORDER BY fingerprint', (old['work_id'],))]
            recovery = dict(v=1, previous_run=previous_run, checkpoint_id=identifier, checkpoint_receipt=Checkpoints.receipt(journal),
                retired_contexts=retired, archived_context_observation=observation,
                policy_fingerprint=policy_fingerprint(policy), max_seconds=min(policy['max_seconds'], c.policy.run_seconds),
                max_native_turns=1, occupied_context_verified=False, reclaimed_space_verified=False,
                checkpoint_refs=c.snapshot_evidence(list(journal['files'])),
                open_findings=findings, next_action=journal['record']['next_action'], **handoff)
            require(len(encoded(recovery).encode()) <= 16 * 1024, 'Recovery packet exceeds 16 KiB')
            plan['context_recovery'] = recovery
            c.db.execute('UPDATE runtime_plans SET plan=? WHERE run_id=?', (encoded(plan), assignment['run_id']))
        return plan
