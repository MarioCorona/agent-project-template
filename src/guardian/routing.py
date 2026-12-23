# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Bound runtime selection to explicit project profiles and persistent allowances."""

import hashlib
import json
from pathlib import Path

from .controller import TERMINAL, encoded, require, text


SPECIALISTS = {'requirements-analyst', 'requirements-auditor', 'hld-architect', 'hld-auditor',
               'lld-architect', 'lld-auditor', 'implementer', 'tester', 'mutation-tester', 'code-reviewer'}
OPTIONAL_SPECIALISTS = {'mutation-tester', 'code-reviewer'}
ROUTED_ROLES = SPECIALISTS | {'guardian'}
TASK_CLASSES = {'default', 'routine', 'complex'}
AUDITORS = {'hld-auditor', 'lld-auditor'}
REVIEW_ROLES = AUDITORS | {'mutation-tester', 'code-reviewer'}


def validate_policy(policy):
    fields = {'v', 'profiles', 'routes', 'escalations', 'fallbacks', 'max_escalations_per_work_item'}
    require(isinstance(policy, dict) and set(policy) == fields, 'Invalid routing policy fields')
    require(type(policy['v']) is int and policy['v'] == 1, 'Unsupported routing policy version')
    maximum = policy['max_escalations_per_work_item']
    require(type(maximum) is int and maximum >= 0, 'Invalid escalation allowance')
    profiles = policy['profiles']
    require(isinstance(profiles, dict) and 0 < len(profiles) <= 32, 'Invalid profile catalog')
    for name, profile in profiles.items():
        text(name, 'profile name', 64)
        require(isinstance(profile, dict) and set(profile) == {'provider', 'model', 'effort', 'level', 'audit_eligible'}, 'Invalid runtime profile')
        require(profile['provider'] in ('codex', 'claude'), 'Unsupported provider')
        require(type(profile['level']) is int and profile['level'] >= 0, 'Invalid profile level')
        require(type(profile['audit_eligible']) is bool, 'audit_eligible must be explicit')
        require((profile['model'] is None) == (profile['effort'] is None), 'Select both model and effort, or inherit both')
        if profile['model'] is not None:
            text(profile['model'], 'model'); text(profile['effort'], 'effort')
            require(profile['model'] != 'inherit', 'Use null settings for inheritance')
    routes = policy['routes']
    require(isinstance(routes, dict) and ROUTED_ROLES - OPTIONAL_SPECIALISTS <= set(routes)
            and set(routes) <= ROUTED_ROLES, 'Routes must cover every required specialist and guardian; only known optional roles may be added')
    for role, choices in routes.items():
        require(isinstance(choices, dict) and 'default' in choices and set(choices) <= TASK_CLASSES, 'Invalid task-class routes')
        for choice in choices.values():
            require(isinstance(choice, str) and choice in profiles, 'Unknown routed profile')
            require(role not in REVIEW_ROLES or profiles[choice]['audit_eligible'], 'Review roles require an eligible profile')
    for field in ('escalations', 'fallbacks'):
        edges = policy[field]
        require(isinstance(edges, dict) and set(edges) <= set(profiles), 'Unknown source profile')
        for source, destinations in edges.items():
            require(isinstance(destinations, list) and all(isinstance(p, str) for p in destinations), 'Invalid profile transitions')
            require(len(destinations) == len(set(destinations)), 'Duplicate profile transition')
            for destination in destinations:
                require(destination in profiles and destination != source, 'Unknown or self-referencing transition')
                if field == 'escalations':
                    require(profiles[destination]['level'] > profiles[source]['level'], 'Escalation must increase declared profile level')
    require(len(encoded(policy).encode()) <= 16 * 1024, 'Routing policy exceeds 16 KiB')
    return hashlib.sha256(encoded(policy).encode()).hexdigest()


class RuntimeRouter:
    def __init__(self, controller):
        self.controller = controller
        self.db = controller.db
        self.db.execute('''CREATE TABLE IF NOT EXISTS runtime_plans(
            run_id TEXT PRIMARY KEY REFERENCES runs(id), work_id TEXT NOT NULL,
            escalated INTEGER NOT NULL, plan TEXT NOT NULL)''')

    def configure(self, policy):
        fingerprint = validate_policy(policy)
        with self.controller.transaction():
            self.db.execute("INSERT INTO metadata VALUES ('routing_policy',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (encoded(policy),))
        return {'routing_policy_fingerprint': fingerprint, 'existing_plans_modified': False}

    def policy(self):
        row = self.db.execute("SELECT value FROM metadata WHERE key='routing_policy'").fetchone()
        require(row is not None, 'Configure an authorized runtime policy first')
        policy = json.loads(row['value'])
        return policy, validate_policy(policy)

    def get_plan(self, run_id):
        row = self.db.execute('SELECT plan FROM runtime_plans WHERE run_id=?', (run_id,)).fetchone()
        require(row is not None, 'No runtime plan for this run')
        return json.loads(row['plan'])

    def reserve(self, assignment, task_class='default', escalate_from=None, profile=None, reason=None, unavailable=None):
        require(isinstance(assignment, dict), 'Assignment must be an object')
        for key in ('work_item_id', 'run_id', 'role'):
            text(assignment.get(key), key)
        require(isinstance(task_class, str) and task_class in TASK_CLASSES, 'Unknown task class')
        require(assignment.get('role') in ROUTED_ROLES, 'Role is not routed')
        unavailable = {} if unavailable is None else unavailable
        require(isinstance(unavailable, dict), 'Unavailable profiles must include failure reasons')
        if escalate_from is not None:
            text(escalate_from, 'previous run'); text(profile, 'escalation profile'); text(reason, 'escalation reason', 1024)
        else:
            require(profile is None, 'A profile override requires an escalation source')
        with self.controller.transaction():
            policy, fingerprint = self.policy()
            profiles = policy['profiles']
            for name, failure in unavailable.items():
                require(name in profiles, 'Unknown unavailable profile')
                text(failure, 'observed availability failure', 1024)
            role = assignment['role']
            require(role in policy['routes'], 'Configure an explicit route before using optional role ' + role)
            route = policy['routes'][role]
            selected = route.get(task_class, route['default'])
            origin = selected
            escalated = False
            selection_reason = 'configured task-class route'
            if escalate_from is not None:
                previous = self.get_plan(escalate_from)
                prior_run = self.controller.run(escalate_from)
                require(prior_run['work_id'] == assignment['work_item_id'] and prior_run['role'] == role, 'Escalation must preserve work lineage and role')
                require(prior_run['state'] in TERMINAL, 'Finish or interrupt the previous run before escalation')
                require(previous['policy_fingerprint'] == fingerprint, 'Policy changed; reconcile the previous plan before escalation')
                origin = previous['profile_name']
                require(profile in policy['escalations'].get(origin, []), 'Profile escalation is not authorized')
                selected = profile
                escalated = True
                selection_reason = reason
            visited = set()
            fallback_chain = []
            needs_audit = role in REVIEW_ROLES or assignment.get('category') == 'review'
            while selected in unavailable:
                visited.add(selected)
                fallback_chain.append({'profile': selected, 'observed_failure': unavailable[selected]})
                choices = policy['fallbacks'].get(selected, [])
                candidates = [name for name in choices if name not in visited and (not needs_audit or profiles[name]['audit_eligible'])]
                require(bool(candidates), 'No authorized suitable fallback remains')
                selected = next((name for name in candidates if name not in unavailable), candidates[0])
            chosen = profiles[selected]
            require(not needs_audit or chosen['audit_eligible'], 'Review cannot use an ineligible runtime profile')
            prior = self.db.execute('''SELECT p.plan FROM runtime_plans p JOIN runs r ON p.run_id=r.id
                WHERE p.work_id=? AND r.role=? ORDER BY p.rowid DESC LIMIT 1''', (assignment['work_item_id'], role)).fetchone()
            if prior is not None and escalate_from is None:
                require(chosen['level'] <= json.loads(prior['plan'])['profile_level'], 'Increasing a previously planned role requires explicit escalation')
            escalated = escalated or chosen['level'] > profiles[origin]['level']
            used = self.db.execute('SELECT COUNT(*) FROM runtime_plans WHERE work_id=? AND escalated=1', (assignment['work_item_id'],)).fetchone()[0]
            require(not escalated or used < policy['max_escalations_per_work_item'], 'Profile escalation allowance exhausted')
            plan = {'v': 1, 'run_id': assignment['run_id'], 'work_item_id': assignment['work_item_id'],
                    'role': role, 'task_class': task_class, 'profile_name': selected,
                    'profile_level': chosen['level'],
                    'policy_fingerprint': fingerprint, 'selection_reason': selection_reason,
                    'escalated': escalated, 'escalation_from': escalate_from,
                    'fallback_chain': fallback_chain,
                    'requested': {key: chosen[key] for key in ('provider', 'model', 'effort')},
                    'confirmed': None, 'runtime_execution': 'NOT_RUN',
                    'reservation_consumed': True}
            from .monitor import Monitor
            Monitor(self.controller).admit(chosen['provider'])
            self.controller.register(assignment)
            self.db.execute('INSERT INTO runtime_plans VALUES (?,?,?,?)', (assignment['run_id'], assignment['work_item_id'], int(escalated), encoded(plan)))
        return plan

    def render_adapter(self, run_id, repository):
        plan = self.get_plan(run_id)
        _, fingerprint = self.policy()
        require(plan['policy_fingerprint'] == fingerprint, 'Policy changed; do not execute a stale runtime plan')
        requested = plan['requested']
        provider = requested['provider']
        directory = '.codex' if provider == 'codex' else '.claude'
        suffix = '.toml' if provider == 'codex' else '.md'
        base = Path(repository) / 'templates'
        if plan['role'] == 'guardian':
            base /= 'guardian'
        template = base / directory / 'agents' / (plan['role'] + suffix)
        content = template.read_text()
        if requested['model'] is not None:
            model = json.dumps(requested['model'], ensure_ascii=False)
            effort = json.dumps(requested['effort'], ensure_ascii=False)
            if provider == 'codex':
                content = content.replace('# Model and reasoning effort intentionally inherit host settings.', '# Task-specific requested settings; execution is not yet confirmed.')
                content += '\nmodel = ' + model + '\nmodel_reasoning_effort = ' + effort + '\n'
            else:
                content = content.replace('model: inherit\n', 'model: ' + model + '\neffort: ' + effort + '\n', 1)
        return {'run_id': run_id, 'provider': provider, 'format': 'toml' if provider == 'codex' else 'markdown',
                'content': content, 'shared_configuration_modified': False, 'runtime_execution': 'NOT_RUN'}

    def incident_packet(self, work_item_id):
        text(work_item_id, 'work_item_id')
        snapshot = self.controller.inspect()
        work = next((w for w in snapshot['work_items'] if w['id'] == work_item_id), None)
        require(work is not None, 'Unknown work item')
        policy, fingerprint = self.policy()
        packet = {'v': 1, 'work_item': work, 'routing_policy_fingerprint': fingerprint,
                  'allowed_profile_names': sorted(policy['profiles']),
                  'incidents': [{'cause': a['cause']} for a in snapshot['alerts'] if a['work_item_id'] == work_item_id],
                  'recent_runs': [r for r in snapshot['runs'] if r['work_id'] == work_item_id][-8:],
                  'limits': {'max_escalations': policy['max_escalations_per_work_item'], 'max_guardian_calls': self.controller.policy.max_guardian_calls},
                  'usage': {'tokens': None, 'cost': None}, 'model_calls': 0,
                  'diagnostic_scope': 'Read actual clauses and evidence as needed; this packet is not an audit.',
                  'recent_runs_truncated': sum(r['work_id'] == work_item_id for r in snapshot['runs']) > 8}
        escalation_count = self.db.execute('SELECT COUNT(*) FROM runtime_plans WHERE work_id=? AND escalated=1', (work_item_id,)).fetchone()[0]
        packet['limits'].update(escalations_used=escalation_count,
                                escalations_remaining=max(0, policy['max_escalations_per_work_item'] - escalation_count),
                                review_reservation_remaining=max(0, self.controller.policy.reserved_review - work['reviews']),
                                recovery_reservation_remaining=max(0, self.controller.policy.reserved_recovery - work['recoveries']))
        packet['open_finding_fingerprints'] = [r['fingerprint'] for r in self.db.execute('SELECT fingerprint FROM findings WHERE work_id=? AND resolved=0 ORDER BY fingerprint LIMIT 8', (work_item_id,))]
        packet['finding_list_truncated'] = self.db.execute('SELECT COUNT(*) FROM findings WHERE work_id=? AND resolved=0', (work_item_id,)).fetchone()[0] > 8
        for run in packet['recent_runs']:
            detail = self.controller.run(run['id'])
            run['target_revision'] = detail['target']
        while len(encoded(packet).encode()) > 8192 and packet['recent_runs']:
            packet['recent_runs'].pop(0)
            packet['recent_runs_truncated'] = True
        require(len(encoded(packet).encode()) <= 8192, 'Incident packet exceeds 8 KiB; reduce registered identifier lengths')
        return packet
