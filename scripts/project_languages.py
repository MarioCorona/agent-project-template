# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Independent chat/documentation choices; English defaults without invented consent."""

import json
from pathlib import Path
import sys
import unicodedata

KEYS = ('chat_language', 'documentation_language')
DEFAULTS = {key: 'English' for key in KEYS}
QUESTIONS = {
    'chat_language': 'Which language would you like to use for chat?',
    'documentation_language': 'Which language would you like to use for project documentation?',
}
PREFERENCES = 'preferences.json'


def validate_language(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100 or not all(
            character.isalnum() or unicodedata.category(character).startswith('M') or
            character in ' -_.()（）' for character in value):
        raise ValueError('Language must be a nonempty language name or tag of at most 100 characters')
    if (not any(character.isalpha() for character in value) or value.strip().lower() in
            {'pending', 'not configured', 'pending initialization', 'yes', 'true', 'false', 'ok', 'okay', 'sure', 'y', 'n', 'sí'}):
        raise ValueError('Choose a language name or tag, such as English, Spanish or en-US; not a confirmation')
    return value.strip()


def read_preferences(prefix):
    path = Path(prefix) / PREFERENCES
    if path.is_symlink():
        raise ValueError('Language preferences cannot use symlinks')
    previous = path.read_bytes() if path.exists() else None
    if previous is None:
        return {}, previous
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate language preference key: ' + key)
            result[key] = value
        return result
    record = json.loads(previous.decode('utf-8'), object_pairs_hook=unique)
    if not isinstance(record, dict) or type(record.get('schema_version')) is not int or record['schema_version'] != 1 or set(record) - {'schema_version', *KEYS}:
        raise ValueError('Invalid saved language preferences')
    choices = {}
    for key in KEYS:
        if record.get(key) is not None:
            try:
                choices[key] = validate_language(record[key])
            except ValueError:
                print('Saved ' + key + ' is not a valid language; choose it again.', file=sys.stderr)
    return choices, previous


def installation_defaults(toolkit_root):
    root = Path(toolkit_root)
    if root.parent.name == 'versions' and (root / 'TOOLKIT.json').is_file():
        choices, _ = read_preferences(root.parent.parent)
        return {**DEFAULTS, **choices}
    return dict(DEFAULTS)


def questions(keys, defaults=None):
    defaults = DEFAULTS if defaults is None else defaults
    return [dict(key=key, question=QUESTIONS[key], default=defaults[key],
                 options=[dict(label=value, value=value) for value in
                          ('English', 'Spanish', 'French', 'German', 'Portuguese')] +
                         [dict(label='Specify another language name or tag', action='custom')]) for key in keys]


def ask(key, defaults):
    question = questions([key], defaults)[0]
    print(QUESTIONS[key] + ' [default: ' + defaults[key] + ']', file=sys.stderr)
    for index, option in enumerate(question['options'], 1):
        print(str(index) + '. ' + option['label'], file=sys.stderr)
    print('Choose a number, type a language, or press Enter for the default.', file=sys.stderr)
    value = input().strip() or defaults[key]
    if value.isdecimal():
        index = int(value) - 1
        if not 0 <= index < len(question['options']):
            raise ValueError('Choose one of the listed language numbers')
        option = question['options'][index]
        if option.get('action') == 'custom':
            print('Enter a language name or tag:', file=sys.stderr)
            value = input().strip()
        else:
            value = option['value']
    return validate_language(value)


def prompt(choices, defaults=None, save=None):
    """Collect only missing choices; callers control whether to persist partial work."""
    defaults = DEFAULTS if defaults is None else defaults
    for key in KEYS:
        if key in choices:
            continue
        while True:
            try:
                choices[key] = ask(key, defaults)
            except ValueError as error:
                print(str(error), file=sys.stderr)
                continue
            if save:
                save(choices)
            break
    return choices
