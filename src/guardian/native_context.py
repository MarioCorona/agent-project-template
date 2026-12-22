# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Versioned native context reporting; never reinterpret cumulative accounting.

Codex 0.179.0's TUI explicitly defines last.totalTokens as its latest active
context size. This is a native report, not an independent tokenizer measurement
or the core's fuller estimate including retained reasoning and unreported items.
"""

import subprocess

from . import compat
from .controller import require

SUPPORTED_VERSION = 'codex-cli 0.179.0'
SOURCE = 'codex-0.179.0:last.totalTokens'


def native_context_version(executable):
    try:
        result = subprocess.run(compat.resolve_command([executable, '--version']), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5, check=False)
    except subprocess.TimeoutExpired as error:
        raise ValueError('Codex native context version probe timed out') from error
    require(result.returncode == 0 and len(result.stdout) <= 1024, 'Codex native context version probe failed')
    version = result.stdout.decode('utf-8').strip()
    require(version == SUPPORTED_VERSION, 'Native context reporting requires inspected Codex 0.179.0; unsupported versions remain unknown')
    return version


def native_context_sample(usage, version, thread_id, turn_id, sequence, received_at):
    require(version == SUPPORTED_VERSION, 'Unverified native context semantics')
    require(usage is not None and usage['model_context_window'] is not None,
            'Native context observation or capacity is unavailable')
    capacity = usage['model_context_window']
    used = usage['last']['totalTokens']
    require(0 < used <= capacity, 'Native context report is zero or exceeds capacity')
    return dict(used_tokens=used, capacity=capacity, thread_id=thread_id, turn_id=turn_id,
                sequence=sequence, received_at=received_at, source=SOURCE,
                kind='native_reported_active_context', independently_verified=False)
