# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Bounded, read-only Codex account quota transport. Never starts a model turn."""

import json
import subprocess
import time

from . import compat
from .controller import require
from .quota import validate_sample


def normalize_codex(result, sequence):
    require(isinstance(result, dict), 'Invalid provider quota result')
    buckets = result.get('rateLimitsByLimitId')
    if not isinstance(buckets, dict) or not buckets:
        buckets = {'default': result.get('rateLimits')}
    windows = []
    exhausted = False
    for key, bucket in buckets.items():
        if not isinstance(bucket, dict):
            continue
        exhausted |= bool(bucket.get('rateLimitReachedType'))
        for field in ('primary', 'secondary'):
            window = bucket.get(field)
            if window is None:
                continue
            require(isinstance(window, dict), 'Invalid provider quota window')
            windows.append(dict(bucket=bucket.get('limitId') or key,
                duration_minutes=window.get('windowDurationMins'), resets_at=window.get('resetsAt'),
                used_percent=window.get('usedPercent')))
    sample = dict(v=1, sequence=sequence, windows=windows, exhausted=exhausted)
    validate_sample(sample)
    return sample


class CodexQuotaReader:
    def __init__(self, command=None, timeout=20):
        self.command = command or ['codex', 'app-server', '--stdio']
        self.timeout = timeout

    def read(self):
        process = compat.popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        reader = compat.PipeReader()
        reader.register(process.stdout)
        pending = b''
        total = 0
        deadline = time.monotonic() + self.timeout
        def send(value):
            process.stdin.write((json.dumps(value) + '\n').encode())
            process.stdin.flush()
        def receive(identifier):
            nonlocal pending, total
            while time.monotonic() < deadline:
                while b'\n' in pending:
                    line, pending = pending.split(b'\n', 1)
                    require(len(line) <= 65536, 'Provider quota line exceeds 64 KiB')
                    message = json.loads(line)
                    if isinstance(message, dict) and message.get('id') == identifier:
                        require('error' not in message, 'Provider rejected the read-only quota request')
                        return message.get('result')
                require(len(pending) <= 65536, 'Provider quota line exceeds 64 KiB')
                require(reader.open, 'Provider closed quota transport')
                for _, _, chunk in reader.read(0.1):
                    require(bool(chunk), 'Provider closed quota transport')
                    pending += chunk
                    total += len(chunk)
                    require(total <= 1024 * 1024, 'Provider quota output exceeds 1 MiB')
            raise TimeoutError('Provider quota request timed out')
        try:
            send(dict(id=1, method='initialize', params={'clientInfo': {'name': 'guardian_quota', 'version': '1.0'}}))
            receive(1)
            send(dict(method='initialized'))
            send(dict(id=2, method='account/rateLimits/read'))
            return normalize_codex(receive(2), time.time_ns())
        finally:
            if not process.stdin.closed:
                process.stdin.close()
            compat.stop_tree(process)  # Before closing stdout; see compat.PipeReader.
            reader.close()
