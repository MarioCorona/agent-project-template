# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Persist explicit feature plans, review attestations and observed check evidence."""

from datetime import datetime, timezone

try:
    from .feature_context import FIELDS, active_feature, feature_id, parse_record, read_text, safe_path
    from .feature_plan_context import (Files, GATES, STATES, assess, basis, governing, identifier, local_path,
                                       require, text, validate_plan, validate_work)
    from .project_configuration import load_json
    from .project_features import render
    from .toolkit_distribution import replace_file
except ImportError:
    from feature_context import FIELDS, active_feature, feature_id, parse_record, read_text, safe_path
    from feature_plan_context import (Files, GATES, STATES, assess, basis, governing, identifier, local_path,
                                      require, text, validate_plan, validate_work)
    from project_configuration import load_json
    from project_features import render
    from toolkit_distribution import replace_file


def event(work, kind, subject, note):
    require(len(work['events']) < 1000, 'Plan history exceeds 1000 events; archive and use a new feature ID')
    work['events'].append(dict(at=datetime.now(timezone.utc).isoformat(), kind=kind, subject=subject, note=note))


def artifacts(root, names):
    require(isinstance(names, list) and 0 < len(names) <= 3 and all(isinstance(n, str) for n in names) and
            len(set(names)) == len(names), 'Provide 1 to 3 unique evidence paths')
    files = Files(root)
    result = []
    for name in names:
        require(not name.startswith('docs/features/'), 'Evidence cannot reference feature records')
        result.append(files.identity(name, required=True))
    return result


def install_plan(root, record, plan, revise=False, note=None):
    validate_plan(plan)
    require(all(record['answers'].get(key) is not None for key in FIELDS), 'Complete feature intake before recording an implementation plan')
    for name in plan['affected_paths']:
        local_path(root, name)
    for ref in plan['design_refs']:
        require(local_path(root, ref['path']).is_file(), 'Read and reference an existing governing design: ' + ref['path'])
    for check in plan['checks']:
        require(local_path(root, check['cwd'], directory=True).is_dir(), 'Check working directory does not exist')
    previous = record.get('implementation')
    if previous:
        current = assess(root, record)
        if previous['plan'] == plan and current['basis_current']:
            return
        require(revise, 'Plan or policy changed. Use --plan FILE --revise --note REASON to reset tracking explicitly')
        text(note)
    work = dict(revision=previous['revision'] + 1 if previous else 1, basis_sha256='0' * 64,
                plan=plan, approvals={}, tasks={task['id']:dict(state='pending', note='Not started.') for task in plan['tasks']},
                verification={}, events=list(previous['events']) if previous else [])
    record['schema_version'] = 2
    record['implementation'] = work
    work['basis_sha256'] = basis(record, governing(root, plan))
    event(work, 'plan_revised' if previous else 'plan_created', str(work['revision']),
          note or 'Implementation plan recorded; reviews and checks remain pending.')


def record_approval(root, record, value):
    values = value if isinstance(value, list) else [value]
    require(0 < len(values) <= 6, 'Provide 1 to 6 explicit gate reviews')
    seen = set()
    for item in values:
        require(isinstance(item, dict) and set(item) == {'gate', 'decision', 'authority', 'actor', 'note', 'evidence'},
                'Review requires gate, decision, authority, actor, note and evidence')
        gate = item['gate']
        require(isinstance(gate, str) and gate in {*GATES, 'delivery'} and gate not in seen, 'Invalid or duplicate review gate')
        seen.add(gate)
        require(isinstance(item['decision'], str) and item['decision'] in {'approved', 'changes_requested'} and
                isinstance(item['authority'], str) and item['authority'] in {'user', 'agents'}, 'Invalid review decision or authority')
        text(item['actor'])
        text(item['note'])
        status = assess(root, record)
        require(status['basis_current'], 'Review the changed intake/policy and revise the plan before recording approval')
        authority = 'user' if gate == 'delivery' else status['approval_policy'][gate]
        require(authority is not None, 'Resolve the saved project approval policy before reviewing ' + gate)
        require(item['authority'] == 'user' or item['authority'] == authority == 'agents', 'Review exceeds the saved approval authority')
        if gate == 'delivery' and item['decision'] == 'approved':
            require(not status['pending_approvals'] and all(t['state'] == 'done' for t in status['tasks'].values()) and
                    all(v == 'passed' for v in status['checks'].values()), 'Delivery requires approved gates, completed tasks and fresh passing checks')
        record['implementation']['approvals'][gate] = dict(item, evidence=artifacts(root, item['evidence']),
            basis_sha256=status['basis_sha256'], source_sha256=status['source_sha256'] if gate == 'delivery' else None)
        if gate != 'delivery':
            record['implementation']['approvals'].pop('delivery', None)
        event(record['implementation'], 'review_recorded', gate, item['note'])


def record_check(root, record, value):
    require(isinstance(value, dict) and set(value) == {'check_id', 'result', 'note', 'evidence'},
            'Check observation requires check_id, result, note and evidence')
    identifier(value['check_id'])
    work = record['implementation']
    require(value['check_id'] in {c['id'] for c in work['plan']['checks']}, 'Unknown plan check')
    require(isinstance(value['result'], str) and value['result'] in {'passed', 'failed', 'blocked'}, 'Invalid observed check result')
    text(value['note'])
    status = assess(root, record)
    require(status['basis_current'], 'Reconcile changed intake/policy and revise the plan before recording checks')
    work['verification'][value['check_id']] = dict(result=value['result'], note=value['note'], evidence=artifacts(root, value['evidence']),
        basis_sha256=status['basis_sha256'], source_sha256=status['source_sha256'])
    work['approvals'].pop('delivery', None)
    event(work, 'check_recorded', value['check_id'], value['note'])


def task_state(root, record, task_id, state, note):
    work = record['implementation']
    require(task_id in work['tasks'] and state in STATES, 'Unknown task or state')
    text(note)
    status = assess(root, record)
    task = next(t for t in work['plan']['tasks'] if t['id'] == task_id)
    before = work['tasks'][task_id]['state']
    if state in {'in_progress', 'done'}:
        require(status['basis_current'] and not status['pending_approvals'], 'Resolve the plan revision and explicit approval gates before implementation')
        require(all(work['tasks'][dep]['state'] == 'done' for dep in task['depends_on']), 'Task dependencies are not completed')
    if state == 'in_progress':
        require(before in {'pending', 'blocked', 'in_progress'}, 'Reopen a completed task as pending before starting again')
    elif state == 'done':
        require(before == 'in_progress', 'Start the task explicitly before marking it done')
        require(all(status['checks'][key] == 'passed' for key in task['check_ids']), 'Task completion requires fresh passing evidence for all its checks')
    elif state == 'blocked':
        require(before != 'done', 'Reopen a completed task before recording a blocker')
    if state == 'pending':
        affected = {task_id}
        while True:
            expanded = affected | {t['id'] for t in work['plan']['tasks'] if set(t['depends_on']) & affected}
            if expanded == affected:
                break
            affected = expanded
        for key in affected:
            work['tasks'][key] = dict(state='pending', note=note if key == task_id else 'Dependency reopened: ' + task_id)
        invalidated = {key for t in work['plan']['tasks'] if t['id'] in affected for key in t['check_ids']}
        work['verification'] = {key:value for key, value in work['verification'].items() if key not in invalidated}
        work['approvals'].pop('delivery', None)
    else:
        work['tasks'][task_id] = dict(state=state, note=note)
    event(work, 'task_' + state, task_id, note)


def operate(root, identifier=None, plan_file=None, status_only=False, approval_file=None, check_file=None,
            task=None, state=None, note=None, revise=False, dry_run=False):
    active = active_feature(root)
    identifier = feature_id(identifier or (active['id'] if active else 'feature-001'))
    relative = 'docs/features/' + identifier + '.md'
    path = safe_path(root, relative)
    require(path.is_file(), 'Run feature intake first; the requested feature plan does not exist')
    existing = read_text(path)
    previous = existing.encode('utf-8')
    record = parse_record(existing, identifier)
    require(not revise or plan_file is not None, '--revise requires --plan FILE')
    if not status_only:
        if plan_file is not None:
            install_plan(root, record, load_json(read_text(plan_file)), revise, note)
        else:
            require(record.get('implementation') is not None, 'Record an implementation plan with --plan FILE first')
            if approval_file is not None:
                record_approval(root, record, load_json(read_text(approval_file)))
            elif check_file is not None:
                record_check(root, record, load_json(read_text(check_file)))
            else:
                task_state(root, record, task, state, note)
        validate_work(record['implementation'])
    progress = assess(root, record)
    content = render(record, existing).encode('utf-8')
    require(len(content) <= 2 * 1024 * 1024, 'Feature history exceeds 2 MiB; archive it and use a new feature ID')
    changed = not status_only and content != previous
    if changed and not dry_run:
        replace_file(path, content, previous)
    return dict(status='inspected' if status_only else 'planned' if dry_run else 'saved',
                target=str(root), feature_id=identifier, document=relative, progress=progress,
                changed=changed, saved=changed and not dry_run, model_calls=0, checks_run=0,
                monitor_started=False, project_pin='unchanged', next_action=progress['next_action'])
