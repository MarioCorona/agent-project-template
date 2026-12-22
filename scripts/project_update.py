# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Conservative project migration with original baselines and recoverable writes."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

try:
    from . import initialize_project as bootstrap
    from . import initialization_questions as wizard
    from .toolkit_distribution import ROOT, defaults, describe, destination, hashes, replace_file, require
except ImportError:
    import initialize_project as bootstrap
    import initialization_questions as wizard
    from toolkit_distribution import ROOT, defaults, describe, destination, hashes, replace_file, require

RECORD = '.agents-monitor.json'


def original_hashes(root, record, answers, from_snapshot):
    baseline = record.get('generated_files')
    if baseline is not None:
        require(isinstance(baseline, dict) and all(isinstance(name, str) and isinstance(value, str) and
                re.fullmatch('[0-9a-f]{64}', value) for name, value in baseline.items()),
                'Invalid generated-file baseline; preserve the project record for reconciliation')
        return baseline, 'project_record'
    version = record['toolkit']['content_sha256']
    require(isinstance(version, str) and re.fullmatch('[0-9a-f]{64}', version), 'Invalid pinned toolkit content hash')
    candidates = [from_snapshot] if from_snapshot is not None else [ROOT.parent / version,
        defaults()[0] / 'versions' / version]
    snapshot = next((destination(path) for path in candidates if Path(path).exists()), None)
    if snapshot is None:
        return None, 'missing_snapshot'
    require((snapshot / 'TOOLKIT.json').is_file(), 'Legacy migration requires an installed snapshot manifest')
    require(describe(snapshot)['content_sha256'] == version, 'Older snapshot does not match the project version')
    # Run the verified historical renderer in isolation, never project code. Its
    # output is the legacy baseline, not authorization to run configured checks.
    program = ('import json,sys; sys.path.insert(0,sys.argv[1]); '
               'import initialize_project as bootstrap; '
               'print(json.dumps(bootstrap.render_files(json.load(sys.stdin))))')
    with tempfile.TemporaryDirectory(prefix='agents-monitor-baseline-') as temporary:
        result = subprocess.run([sys.executable, '-c', program, str(snapshot / 'scripts')],
                                input=json.dumps(answers), text=True, capture_output=True, cwd=temporary,
                                env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'), timeout=30)
    require(result.returncode == 0, 'Older snapshot cannot reconstruct this configuration; restore its original configuration for reconciliation')
    files = bootstrap.load_json(result.stdout)
    require(isinstance(files, dict) and all(isinstance(name, str) and isinstance(body, str)
            for name, body in files.items()), 'Invalid historical renderer output')
    return hashes({name: body.encode('utf-8') for name, body in files.items()}), 'verified_older_snapshot'


def read_file(root, name):
    path = bootstrap.safe_path(root, name)
    require(not path.exists() or path.is_file(), 'File destination is not a file: ' + str(path))
    return path.read_bytes() if path.exists() else None


def update(root, dry_run=False, from_snapshot=None, keep=()):
    record_bytes = read_file(root, RECORD)
    require(record_bytes is not None, 'Project has no toolkit version record; initialize it before updating')
    record = bootstrap.load_json(record_bytes.decode('utf-8'))
    require(isinstance(record, dict) and type(record.get('schema_version')) is int and
            record['schema_version'] == 1 and isinstance(record.get('toolkit'), dict) and
            isinstance(record['toolkit'].get('content_sha256'), str) and
            re.fullmatch('[0-9a-f]{64}', record['toolkit']['content_sha256']), 'Invalid existing project toolkit record')
    config_bytes = read_file(root, 'PROJECT_CONFIG.md')
    require(config_bytes is not None, 'Project configuration is missing; restore it before updating')
    answers, _ = bootstrap.read_configuration(root)
    missing = bootstrap.missing_answers(answers)
    description = describe()
    toolkit = {key: description[key] for key in ('content_sha256', 'source_revision')}
    report = dict(target=str(root), dry_run=dry_run, from_toolkit=record['toolkit'], to_toolkit=toolkit,
                  model_calls=0, monitor_started=False, configuration='preserved', files=[], conflicts=[])
    if missing:
        return dict(report, status='needs_answers', questions=[wizard.describe(key, bootstrap.languages.DEFAULTS) for key in missing],
                    next_action='Complete configuration using the pinned toolkit before migration; no files were changed.')
    baseline, origin = original_hashes(root, record, answers, from_snapshot)
    if baseline is None:
        return dict(report, status='needs_reconciliation', baseline=origin,
                    next_action='Restore the pinned snapshot or provide --from-snapshot PATH. No project files were changed.')
    directories, rendered, _ = bootstrap.plan_project(root, answers)
    desired = {name: body.encode('utf-8') for name, body in rendered.items()}
    desired_hashes = hashes(desired)
    previous = {name: read_file(root, name) for name in desired}
    keep = set(keep)
    require(keep <= set(desired) and all(previous[name] is not None for name in keep),
            '--keep requires exact project-relative generated file paths that still exist')
    report['kept'] = sorted(keep)
    actions = []
    for name, body in desired.items():
        current = previous[name]
        if current == body:
            action = 'unchanged'
        elif name in keep:
            action = 'preserve'
        elif current is None:
            action = 'conflict' if name in baseline else 'create'
        elif hashes({name: current})[name] == baseline.get(name):
            action = 'update'
        elif desired_hashes[name] == baseline.get(name):
            action = 'preserve'
        else:
            action = 'conflict'
        actions.append(dict(path=name, action=action))
    for name in sorted(set(baseline) - set(desired)):
        retired_adapter = re.fullmatch(r'\.(codex|claude)/agents/[a-z0-9-]+\.(toml|md)', name)
        action = 'conflict' if retired_adapter and read_file(root, name) is not None else 'retain'
        actions.append(dict(path=name, action=action))
    old_ignore, new_ignore, ignore_action = bootstrap.plan_gitignore(root, desired)
    actions.append(ignore_action)
    report.update(files=actions, conflicts=[item['path'] for item in actions if item['action'] == 'conflict'], baseline=origin)
    if report['conflicts']:
        return dict(report, status='needs_reconciliation',
                    next_action='Reconcile listed files against the old and new snapshots, then retry. No project files were changed.')
    # Check the exact planned result, including preserved custom adapters, before
    # any project mutation. This invokes only the static contract validator.
    with tempfile.TemporaryDirectory(prefix='agents-monitor-update-') as temporary:
        staged = Path(temporary)
        action_by_name = {item['path']: item['action'] for item in actions}
        for name, body in dict(desired, **{'PROJECT_CONFIG.md': config_bytes}).items():
            path = staged / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(previous[name] if action_by_name.get(name) == 'preserve' else body)
        try:
            bootstrap.validate(staged, staged / 'docs/agents', project=True, providers=bootstrap.adapter_tools(answers))
        except ValueError as error:
            return dict(report, status='needs_reconciliation', validation_error=str(error),
                        next_action='Reconcile the static adapter contract before migration. No project files were changed.')
    new_record = dict(record, toolkit=toolkit, generated_files=desired_hashes, status='initialized')
    new_record_bytes = (json.dumps(new_record, indent=2) + '\n').encode('utf-8')
    changes = {item['path']: desired[item['path']] for item in actions if item['action'] in {'create', 'update'} and item['path'] in desired}
    if old_ignore != new_ignore:
        changes['.gitignore'] = new_ignore
        previous['.gitignore'] = old_ignore
    if new_record_bytes != record_bytes:
        changes[RECORD] = new_record_bytes
        previous[RECORD] = record_bytes
    report['project_record'] = dict(path=RECORD, action='update' if RECORD in changes else 'unchanged')
    if dry_run:
        return dict(report, status='planned', backup=None)
    if not changes:
        return dict(report, status='up_to_date', backup=None)
    expected = dict(previous, **{'PROJECT_CONFIG.md': config_bytes, RECORD: record_bytes})
    for name, body in expected.items():
        require(read_file(root, name) == body, 'Destination changed during update: ' + name)
    backup = bootstrap.safe_path(root, '.agent-runtime/toolkit-updates/' + uuid.uuid4().hex)
    backup.mkdir(parents=True, mode=0o700)
    manifest = dict(from_toolkit=record['toolkit'], to_toolkit=toolkit, phase='prepared',
                    files=[dict(path=name, existed=previous.get(name) is not None) for name in changes])
    for name in changes:
        if previous.get(name) is not None:
            path = backup / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(previous[name])
    manifest_path = backup / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    # The version record is deliberately last. An interrupted migration retains
    # its old pin and backup; a retry accepts files already at the new content.
    try:
        for relative in directories:
            bootstrap.safe_path(root, relative).mkdir(parents=True, exist_ok=True)
        for name, body in changes.items():
            if name == RECORD:
                continue
            path = bootstrap.safe_path(root, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            mode = path.stat().st_mode & 0o777 if path.exists() else None
            replace_file(path, body, previous.get(name))
            if mode is not None:
                path.chmod(mode)
        require(read_file(root, 'PROJECT_CONFIG.md') == config_bytes, 'Configuration changed during migration')
        bootstrap.validate(root, root / 'docs/agents', project=True, providers=bootstrap.adapter_tools(answers))
        if RECORD in changes:
            replace_file(bootstrap.safe_path(root, RECORD), new_record_bytes, record_bytes)
        manifest['phase'] = 'completed'
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    except (OSError, ValueError) as error:
        return dict(report, status='needs_reconciliation', backup=str(backup), error=str(error),
                    next_action='Inspect the backup and project version record before retrying; some files may already be updated.')
    return dict(report, status='updated', backup=str(backup))
