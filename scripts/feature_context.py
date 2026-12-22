# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Portable feature handoff reader shared by installed and generated starters."""

from pathlib import Path
import re

try:
    from .project_configuration import load_json
    from .project_languages import validate_language
except ImportError:
    from project_configuration import load_json
    from project_languages import validate_language

START = '<!-- agents-monitor-feature:start -->'
END = '<!-- agents-monitor-feature:end -->'
ACTIVE = '.agent-runtime/features/active.json'
FIELDS = ('chat_language', 'documentation_language', 'title', 'goal', 'acceptance_criteria',
          'scope', 'compatibility', 'constraints', 'verification_checks')
LISTS = {'acceptance_criteria', 'constraints', 'verification_checks'}


def feature_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', value) or len(value) > 64:
        raise ValueError('Feature ID must contain lowercase letters, digits and single hyphens (at most 64 characters)')
    return value


def safe_path(root, relative):
    root = Path(root).absolute()
    if Path(relative).is_absolute() or '..' in Path(relative).parts:
        raise ValueError('Feature path must be relative to the project')
    path = root / relative
    if not path.is_relative_to(root) or any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError('Feature paths cannot escape the project or use symlinks')
    for parent in path.parents:
        if parent.exists() and not parent.is_dir():
            raise ValueError('Feature path parent is not a directory')
    if path.exists() and not path.is_file():
        raise ValueError('Feature destination is not a regular file')
    return path


def read_text(path):
    if path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError('Feature input exceeds 2 MiB')
    return path.read_bytes().decode('utf-8')


def validate_answers(answers):
    if not isinstance(answers, dict) or set(answers) - set(FIELDS):
        raise ValueError('Unknown feature answer fields')
    for key, value in answers.items():
        if value is None:
            continue
        if key in LISTS:
            if not isinstance(value, list) or not value or len(value) > 100:
                raise ValueError(key + ' must be a nonempty list of strings or null')
            items = value
        else:
            items = [value]
        if any(not isinstance(item, str) or not item.strip() or len(item) > 4000 or
               any(marker in item for marker in (START, END)) for item in items):
            raise ValueError('Invalid feature answer: ' + key)
        if key in {'chat_language', 'documentation_language'}:
            validate_language(value)


def parse_record(text, identifier):
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise ValueError('Feature plan must contain exactly one managed block; preserve and reconcile it')
    block = text.split(START, 1)[1].split(END, 1)[0].strip()
    match = re.fullmatch(r'```json\r?\n(.*?)\r?\n```', block, re.DOTALL)
    if not match:
        raise ValueError('Invalid feature managed block')
    record = load_json(match[1])
    schema = record.get('schema_version') if isinstance(record, dict) else None
    fields = {'schema_version', 'id', 'answers', 'inventory'} | ({'implementation'} if schema == 2 else set())
    if (not isinstance(record, dict) or set(record) != fields or
            type(schema) is not int or schema not in {1, 2} or
            record.get('id') != feature_id(identifier) or not isinstance(record.get('inventory'), dict)):
        raise ValueError('Unsupported feature plan schema or mismatched ID')
    validate_answers(record['answers'])
    if schema == 2:
        try:
            from .feature_plan_context import validate_work
        except ImportError:
            from feature_plan_context import validate_work
        validate_work(record['implementation'])
    return record


def active_feature(root):
    pointer = safe_path(root, ACTIVE)
    if not pointer.exists():
        return None
    value = load_json(read_text(pointer))
    if (not isinstance(value, dict) or set(value) != {'schema_version', 'id'} or
            type(value['schema_version']) is not int or value['schema_version'] != 1):
        raise ValueError('Invalid active feature pointer; preserve and reconcile it')
    identifier = feature_id(value['id'])
    relative = 'docs/features/' + identifier + '.md'
    path = safe_path(root, relative)
    if not path.is_file():
        raise ValueError('Active feature plan is missing; reconcile the pointer before starting')
    return dict(path=relative, **parse_record(read_text(path), identifier))
