# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Portable owner of the managed configuration envelope used by both starters."""

import json
import re

START = '<!-- agent-project-config:start -->'
END = '<!-- agent-project-config:end -->'


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON key: ' + key)
        result[key] = value
    return result


def load_json(text):
    return json.loads(text, object_pairs_hook=unique_object)


def managed_answers(text):
    if text.count(START) != 1 or text.count(END) != 1 or text.index(END) < text.index(START):
        raise ValueError('Configuration must contain exactly one managed block')
    block = text.split(START, 1)[1].split(END, 1)[0].strip()
    match = re.fullmatch(r'```json\s*\n(.*?)\n```', block, re.DOTALL)
    if not match:
        raise ValueError('Invalid managed configuration JSON block')
    data = load_json(match[1])
    if (not isinstance(data, dict) or set(data) != {'schema_version', 'answers'} or
            type(data.get('schema_version')) is not int or data['schema_version'] != 1 or
            not isinstance(data.get('answers'), dict)):
        raise ValueError('Unsupported configuration schema; expected schema_version 1 and answers object')
    return data['answers']
