# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""List retained file replacements and explicitly restore a reviewed original."""

try:
    from .initialize_project import safe_path, load_json
    from .file_transactions import RECOVERY, replace_file
    from .toolkit_distribution import require
except ImportError:
    from initialize_project import safe_path, load_json
    from file_transactions import RECOVERY, replace_file
    from toolkit_distribution import require


def entries(root):
    result = []
    for path in root.rglob(RECOVERY + '/*/manifest.json'):
        relative = path.relative_to(root).as_posix()
        safe_path(root, relative)
        record = load_json(path.read_text(encoding='utf-8'))
        require(isinstance(record, dict) and record.get('schema_version') == 1 and
                isinstance(record.get('name'), str) and record['name'] not in {'.', '..'} and
                not any(character in record['name'] for character in '/\\\0'), 'Invalid file recovery manifest')
        target = path.parent.parent.parent / record['name']
        safe_path(root, target.relative_to(root))
        result.append(dict(entry=relative, path=target.relative_to(root).as_posix(),
                           phase=record.get('phase'), original_available=(path.parent / 'previous').is_file()))
    return sorted(result, key=lambda item: item['entry'])


def recover(root, action, entry=None, dry_run=False):
    available = entries(root)
    if action == 'list':
        return dict(status='observed', entries=available, model_calls=0)
    require(action == 'restore' and isinstance(entry, str), 'Restore requires --entry from recovery list')
    selected = next((item for item in available if item['entry'] == entry), None)
    require(selected and selected['original_available'], 'Choose an exact entry with a retained original')
    original = safe_path(root, entry).parent / 'previous'
    safe_path(root, original.relative_to(root))
    target = safe_path(root, selected['path'])
    previous = target.read_bytes() if target.exists() else None
    if not dry_run:
        replace_file(target, original.read_bytes(), previous)
    return dict(status='planned' if dry_run else 'restored', path=selected['path'], entry=entry, model_calls=0)
