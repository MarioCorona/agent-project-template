# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Portable preferences exclude machine bindings, runtime state and authority."""

import json
from pathlib import Path
import tempfile

try:
    from . import initialize_project as bootstrap
    from .toolkit_distribution import VERSION, replace_file, require
except ImportError:
    import initialize_project as bootstrap
    from toolkit_distribution import VERSION, replace_file, require

PORTABLE = {'chat_language', 'documentation_language', 'name', 'purpose', 'scope',
            'project_type', 'technologies', 'deferred_technologies', 'native_tools',
            'runtime_profile', 'runtime_settings', 'verification_checks'}


def export_config(root, output, dry_run=False):
    answers, _ = bootstrap.read_configuration(root)
    bootstrap.validate_answers(answers)
    selected = {key: value for key, value in answers.items() if key in PORTABLE}
    record = dict(schema_version=1, kind='agents-monitor-preferences', toolkit_version=VERSION, answers=selected)
    require(not output.exists() and not output.is_symlink(), 'Profile output must be a new file')
    if not dry_run:
        require(output.parent.is_dir(), 'Profile output directory must already exist')
        replace_file(output, (json.dumps(record, indent=2, ensure_ascii=False) + '\n').encode())
    return dict(status='planned' if dry_run else 'exported', output=str(output), keys=sorted(selected),
                authority='excluded', machine_bindings='excluded', model_calls=0)


def import_config(target, profile, initialize, dry_run=False):
    require(profile.is_file() and not profile.is_symlink() and profile.stat().st_size <= 1024 * 1024,
            'Profile must be a regular JSON file of at most 1 MiB')
    record = bootstrap.load_json(profile.read_text(encoding='utf-8'))
    require(isinstance(record, dict) and set(record) == {'schema_version', 'kind', 'toolkit_version', 'answers'} and
            type(record['schema_version']) is int and record['schema_version'] == 1 and
            record['kind'] == 'agents-monitor-preferences' and isinstance(record['answers'], dict) and
            set(record['answers']) <= PORTABLE, 'Invalid portable preferences; authority and bindings cannot be imported')
    bootstrap.validate_answers(record['answers'])
    require(not (target / 'PROJECT_CONFIG.md').exists() and not (target / '.agents-monitor.json').exists(),
            'Import requires a project without saved toolkit configuration; existing preferences are never replaced')
    with tempfile.TemporaryDirectory(prefix='agents-monitor-profile-') as temporary:
        answers = Path(temporary) / 'answers.json'
        answers.write_text(json.dumps(record['answers']), encoding='utf-8')
        result = initialize(target, answers_file=answers, dry_run=dry_run)
    result['imported_from_version'] = record['toolkit_version']
    result['authority'] = 'pending; configure explicitly on this project'
    return result
