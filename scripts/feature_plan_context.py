# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Portable validation and read-only assessment of feature implementation plans."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re

try:
    from .project_configuration import START, END, managed_answers
except ImportError:
    from project_configuration import START, END, managed_answers

GATES = ('scope', 'requirements', 'hld', 'lld', 'implementation')
STATES = {'pending', 'in_progress', 'blocked', 'done'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    require(isinstance(value, str) and bool(value.strip()) and len(value) <= 4000 and
            '<!-- agents-monitor-feature:' not in value, 'Expected nonempty text of at most 4000 characters')


def identifier(value):
    require(isinstance(value, str) and len(value) <= 64 and re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', value),
            'Plan identifiers require lowercase letters, digits and single hyphens')


def strings(value):
    require(isinstance(value, list) and 0 < len(value) <= 100, 'Expected a nonempty list (at most 100 items)')
    for item in value:
        text(item)


def relative(value, directory=False):
    require(isinstance(value, str) and bool(value) and len(value) <= 500 and '\\' not in value and
            not any(c in value for c in ':\r\n\0*?[]') and not PurePosixPath(value).is_absolute() and
            '..' not in PurePosixPath(value).parts and (directory or value != '.') and
            str(PurePosixPath(value)) == value, 'Expected an exact portable project-relative path: ' + str(value))
    reserved = {'CON', 'PRN', 'AUX', 'NUL'} | {'COM' + str(i) for i in range(1, 10)} | {'LPT' + str(i) for i in range(1, 10)}
    for part in PurePosixPath(value).parts:
        require(not part.endswith(('.', ' ')) and not any(ord(c) < 32 or c in '<>"|' for c in part) and
                part.split('.')[0].upper() not in reserved, 'Path is not portable to Windows: ' + value)
    return value


def local_path(root, value, directory=False):
    relative(value, directory)
    root = Path(root).absolute()
    path = root / value
    require(not any(p.is_symlink() for p in (path, *path.parents)), 'Plan paths cannot use symlinks')
    require(not path.exists() or (path.is_dir() if directory else path.is_file()), 'Unexpected plan path type: ' + value)
    require(all(not p.exists() or p.is_dir() for p in path.parents), 'Plan path parent is not a directory')
    return path


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode()).hexdigest()


def validate_plan(plan):
    require(isinstance(plan, dict) and set(plan) == {'summary', 'affected_paths', 'design_refs', 'tasks', 'checks'},
            'Plan requires summary, affected_paths, design_refs, tasks and checks')
    text(plan['summary'])
    strings(plan['affected_paths'])
    require(len(set(plan['affected_paths'])) == len(plan['affected_paths']), 'Duplicate affected paths')
    for path in plan['affected_paths']:
        relative(path)
        require(not any(p in {'.git', '.agent-runtime', '.agents-monitor-recovery'} for p in PurePosixPath(path).parts) and
                not path.startswith('docs/features/'), 'Application scope cannot include toolkit runtime or feature records')
    require(isinstance(plan['design_refs'], list) and len(plan['design_refs']) <= 100, 'Invalid design references')
    for ref in plan['design_refs']:
        require(isinstance(ref, dict) and set(ref) == {'kind', 'path', 'reason'} and
                isinstance(ref['kind'], str) and ref['kind'] in {'requirements', 'hld', 'lld', 'adr'}, 'Invalid design reference')
        relative(ref['path'])
        require(not ref['path'].startswith('docs/features/'), 'Design references cannot point to feature records')
        text(ref['reason'])
    require(isinstance(plan['checks'], list) and 0 < len(plan['checks']) <= 50, 'Plan requires 1 to 50 checks')
    check_ids = set()
    for check in plan['checks']:
        require(isinstance(check, dict) and set(check) == {'id', 'description', 'command', 'cwd'}, 'Invalid plan check fields')
        identifier(check['id'])
        require(check['id'] not in check_ids, 'Duplicate check ID')
        check_ids.add(check['id'])
        text(check['description'])
        if check['command'] is not None:
            text(check['command'])
        relative(check['cwd'], directory=True)
    require(isinstance(plan['tasks'], list) and 0 < len(plan['tasks']) <= 100, 'Plan requires 1 to 100 tasks')
    tasks = {}
    used_paths, used_checks = set(), set()
    for task in plan['tasks']:
        require(isinstance(task, dict) and set(task) == {'id', 'title', 'depends_on', 'paths', 'acceptance_criteria', 'check_ids'},
                'Invalid plan task fields')
        identifier(task['id'])
        require(task['id'] not in tasks, 'Duplicate task ID')
        tasks[task['id']] = task
        text(task['title'])
        strings(task['paths'])
        strings(task['acceptance_criteria'])
        strings(task['check_ids'])
        require(isinstance(task['depends_on'], list) and len(task['depends_on']) <= 100, 'Invalid task dependencies')
        for values in (task['paths'], task['check_ids'], task['depends_on']):
            require(all(isinstance(v, str) for v in values) and len(set(values)) == len(values), 'Invalid or duplicate task references')
        require(set(task['paths']) <= set(plan['affected_paths']), 'Task paths must belong to affected_paths')
        require(set(task['check_ids']) <= check_ids, 'Task references an unknown check')
        used_paths.update(task['paths'])
        used_checks.update(task['check_ids'])
    require(used_paths == set(plan['affected_paths']) and used_checks == check_ids, 'Every affected path and check must belong to a task')
    pending = set(tasks)
    complete = set()
    while pending:
        ready = {key for key in pending if set(tasks[key]['depends_on']) <= complete}
        require(bool(ready), 'Task dependencies contain a cycle, self-reference or missing task')
        complete.update(ready)
        pending.difference_update(ready)


def validate_work(work):
    require(isinstance(work, dict) and set(work) == {'revision', 'basis_sha256', 'plan', 'approvals', 'tasks', 'verification', 'events'},
            'Invalid implementation tracking fields')
    require(type(work['revision']) is int and work['revision'] > 0 and isinstance(work['basis_sha256'], str) and
            re.fullmatch('[0-9a-f]{64}', work['basis_sha256']), 'Invalid plan revision or binding')
    validate_plan(work['plan'])
    require(isinstance(work['tasks'], dict) and set(work['tasks']) == {t['id'] for t in work['plan']['tasks']}, 'Invalid tracked task IDs')
    for value in work['tasks'].values():
        require(isinstance(value, dict) and set(value) == {'state', 'note'} and isinstance(value['state'], str) and value['state'] in STATES, 'Invalid task tracking state')
        text(value['note'])
    require(isinstance(work['approvals'], dict) and set(work['approvals']) <= {*GATES, 'delivery'}, 'Invalid approval gates')
    require(isinstance(work['verification'], dict) and set(work['verification']) <= {c['id'] for c in work['plan']['checks']}, 'Invalid verification IDs')
    for gate, value in work['approvals'].items():
        require(isinstance(value, dict) and set(value) == {'gate', 'decision', 'authority', 'actor', 'note', 'evidence', 'basis_sha256', 'source_sha256'},
                'Invalid approval record')
        require(value['gate'] == gate and isinstance(value['decision'], str) and value['decision'] in {'approved', 'changes_requested'} and
                isinstance(value['authority'], str) and value['authority'] in {'user', 'agents'},
                'Invalid approval decision')
        text(value['actor'])
        text(value['note'])
    for value in work['verification'].values():
        require(isinstance(value, dict) and set(value) == {'result', 'note', 'evidence', 'basis_sha256', 'source_sha256'} and
                isinstance(value['result'], str) and value['result'] in {'passed', 'failed', 'blocked'}, 'Invalid check observation')
        text(value['note'])
    for value in [*work['approvals'].values(), *work['verification'].values()]:
        require(isinstance(value['basis_sha256'], str) and re.fullmatch('[0-9a-f]{64}', value['basis_sha256']) and
                (value['source_sha256'] is None or isinstance(value['source_sha256'], str) and re.fullmatch('[0-9a-f]{64}', value['source_sha256'])),
                'Invalid observation binding')
        require(isinstance(value['evidence'], list) and 0 < len(value['evidence']) <= 3, 'Expected 1 to 3 evidence artifacts')
        for artifact in value['evidence']:
            require(isinstance(artifact, dict) and set(artifact) == {'path', 'sha256', 'bytes'} and
                    isinstance(artifact['sha256'], str) and re.fullmatch('[0-9a-f]{64}', artifact['sha256']) and
                    type(artifact['bytes']) is int and 0 < artifact['bytes'] <= 16 * 1024 * 1024, 'Invalid evidence identity')
            relative(artifact['path'])
            require(not artifact['path'].startswith('docs/features/'), 'Evidence cannot reference feature records')
    require(isinstance(work['events'], list) and len(work['events']) <= 1000, 'Plan history exceeds 1000 events; archive and use a new feature ID')
    for event in work['events']:
        require(isinstance(event, dict) and set(event) == {'at', 'kind', 'subject', 'note'}, 'Invalid plan history event')
        for value in event.values():
            text(value)


class Files:
    """Bound each assessment to 64 MiB and each artifact to 16 MiB."""
    def __init__(self, root):
        self.root = root
        self.remaining = 64 * 1024 * 1024
        self.cache = {}

    def identity(self, name, required=False):
        if name in self.cache:
            value = self.cache[name]
            require(not required or value is not None, 'Required evidence is missing: ' + name)
            return value
        path = local_path(self.root, name)
        if not path.exists():
            require(not required, 'Required evidence is missing: ' + name)
            self.cache[name] = None
            return None
        size = path.stat().st_size
        require(size <= 16 * 1024 * 1024 and size <= self.remaining, 'Plan assessment exceeds its file budget')
        self.remaining -= size
        with path.open('rb') as stream:
            body = stream.read(size + 1)
        require(len(body) == size, 'Artifact changed while reading: ' + name)
        value = dict(path=name, sha256=hashlib.sha256(body).hexdigest(), bytes=size)
        require(not required or size > 0, 'Evidence cannot be empty: ' + name)
        self.cache[name] = value
        return value

    def evidence_valid(self, evidence):
        return all(self.identity(item['path']) == item for item in evidence)


def governing(root, plan=None, files=None):
    policy = dict.fromkeys(GATES, 'user')
    records = {}
    for name in ('AGENTS.md', 'CLAUDE.md', 'PROJECT_CONFIG.md'):
        path = local_path(root, name)
        if not path.exists():
            records[name] = None
            continue
        require(path.stat().st_size <= 2 * 1024 * 1024, 'Project instructions exceed 2 MiB')
        body = path.read_text(encoding='utf-8')
        start, end = '<!-- guardian-checkpoint:start -->', '<!-- guardian-checkpoint:end -->'
        if start in body or end in body:
            require(body.count(start) == body.count(end) == 1 and body.index(start) < body.index(end), 'Reconcile malformed recovery instructions')
            before, tail = body.split(start)
            _, after = tail.split(end)
            body = before.rstrip() + '\n' + after.lstrip()
        if name == 'PROJECT_CONFIG.md' and (START in body or END in body):
            answers = managed_answers(body)
            before, tail = body.split(START)
            _, after = tail.split(END)
            effective = {key:value for key, value in answers.items() if key not in
                         {'chat_language', 'documentation_language', 'supervision_startup'}}
            body = before + json.dumps(effective, sort_keys=True) + after
            for kind in ('hld', 'lld'):
                authority = answers.get(kind + '_approval')
                policy[kind] = authority if isinstance(authority, str) and authority in {'user', 'agents'} else None
                if authority == 'agents' and (not isinstance(answers.get(kind + '_criteria'), str) or
                    not answers[kind + '_criteria'].strip() or answers[kind + '_criteria'].strip().lower() in
                    {'pending', 'not configured', 'pending initialization'}):
                    policy[kind] = None
            policy['requirements'] = policy['hld']
        records[name] = hashlib.sha256(body.encode('utf-8')).hexdigest()
    files = files or Files(root)
    designs = {ref['path']: files.identity(ref['path']) for ref in plan['design_refs']} if plan else {}
    return dict(policy=policy, records=records, designs=designs)


def basis(record, governance):
    return digest(dict(id=record['id'], answers=record['answers'], plan=record['implementation']['plan'], governance=governance))


def source_digest(plan, files):
    paths = sorted(set(plan['affected_paths']) | {ref['path'] for ref in plan['design_refs']})
    return digest({name: files.identity(name) for name in paths})


def assess(root, record):
    work = record.get('implementation')
    if work is None:
        return dict(phase='intake', next_action='Complete intake and save a task/check plan with feature --plan FILE.')
    validate_work(work)
    files = Files(root)
    governance = governing(root, work['plan'], files)
    current_basis = basis(record, governance)
    current_source = source_digest(work['plan'], files)
    valid_basis = work['basis_sha256'] == current_basis
    pending_gates = []
    for gate in GATES:
        item = work['approvals'].get(gate)
        authority = governance['policy'][gate]
        if not (valid_basis and authority and item and item['decision'] == 'approved' and
                item['basis_sha256'] == current_basis and
                (item['authority'] == 'user' or item['authority'] == authority == 'agents') and files.evidence_valid(item['evidence'])):
            pending_gates.append(gate)
    checks = {}
    for check in work['plan']['checks']:
        value = work['verification'].get(check['id'])
        checks[check['id']] = ('pending' if not value else value['result'] if valid_basis and
                              value['basis_sha256'] == current_basis and value['source_sha256'] == current_source and
                              files.evidence_valid(value['evidence']) else 'stale')
    ready = [t['id'] for t in work['plan']['tasks'] if work['tasks'][t['id']]['state'] == 'pending' and
             all(work['tasks'][dep]['state'] == 'done' for dep in t['depends_on'])]
    all_done = all(task['state'] == 'done' for task in work['tasks'].values())
    delivery = work['approvals'].get('delivery')
    accepted = bool(not pending_gates and all_done and all(value == 'passed' for value in checks.values()) and delivery and
                    delivery['decision'] == 'approved' and delivery['authority'] == 'user' and delivery['basis_sha256'] == current_basis and
                    delivery['source_sha256'] == current_source and files.evidence_valid(delivery['evidence']))
    phase, next_action = 'ready', 'Start the next ready task within existing project authority.'
    if not valid_basis:
        phase, next_action = 'needs_reconciliation', 'Intake or project policy changed. Review and explicitly revise the plan; prior approvals are stale.'
    elif pending_gates:
        phase, next_action = 'needs_approval', 'Resolve policy and record explicit review for: ' + pending_gates[0] + '.'
    elif any(value == 'failed' for value in checks.values()):
        phase, next_action = 'blocked', 'Resolve the failed check and record fresh verification evidence.'
    elif any(task['state'] == 'in_progress' for task in work['tasks'].values()):
        phase, next_action = 'in_progress', 'Continue the active task and record its actual verification evidence.'
    elif any(task['state'] == 'blocked' for task in work['tasks'].values()):
        phase, next_action = 'blocked', 'Resolve the recorded task blocker; do not infer permission from pending work.'
    elif all_done and not all(value == 'passed' for value in checks.values()):
        phase, next_action = 'needs_verification', 'Record fresh passing evidence for every plan check before delivery.'
    elif all_done and not accepted:
        phase, next_action = 'needs_acceptance', 'Request explicit user acceptance of this verified delivery.'
    elif accepted:
        phase, next_action = 'accepted', 'Delivery accepted for this plan and observed source; preserve the evidence and follow project Git policy.'
    task_view = {task['id']: dict(task, **work['tasks'][task['id']]) for task in work['plan']['tasks']}
    return dict(phase=phase, revision=work['revision'], summary=work['plan']['summary'], basis_current=valid_basis, basis_sha256=current_basis,
                source_sha256=current_source, approval_policy=governance['policy'], pending_approvals=pending_gates,
                tasks=task_view, ready_tasks=ready if valid_basis and not pending_gates else [], checks=checks,
                delivery_accepted=accepted, next_action=next_action)
