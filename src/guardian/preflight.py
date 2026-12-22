# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Read-only native host inspection; never creates a thread or model turn."""

import time

from .codex_host import CodexAppServer
from .controller import require
from .quota_reader import normalize_codex


def probe_codex_host(workspace, command=None, timeout=20):
    client = CodexAppServer('read-only-preflight', command, workspace, timeout=timeout)
    deadline = time.monotonic() + timeout
    result = dict(v=1, status='BLOCKED', model_calls=0, threads_created=0,
                  account_present=None, authentication_kind=None, quota_read_succeeded=False,
                  quota_windows=[], exhausted=None, inference_verified=False,
                  occupied_context_status='UNAVAILABLE', error=None)
    def read(method, params):
        require(method in {'account/read', 'account/rateLimits/read'}, 'Preflight allows only account reads')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('Read-only host preflight timed out')
        client.timeout = remaining
        return client._request(method, params)
    try:
        client.connect()
        account = read('account/read', {'refreshToken': False}).get('account')
        require(account is None or isinstance(account, dict), 'Invalid native account response')
        result['account_present'] = account is not None
        kind = account.get('type') if account else None
        require(kind in {None, 'chatgpt', 'apiKey', 'amazonBedrock'}, 'Unknown native authentication type')
        result['authentication_kind'] = kind
        sample = normalize_codex(read('account/rateLimits/read', {}), 1)
        result['quota_windows'] = [{key: window[key] for key in ('duration_minutes', 'resets_at', 'used_percent')}
                                   for window in sample['windows']]
        result.update(status='OBSERVED', quota_read_succeeded=True, exhausted=sample['exhausted'])
    except (ValueError, OSError, TimeoutError, RecursionError) as error:
        result['error'] = type(error).__name__ + ': ' + str(error)[:256]
    finally:
        client.close()
    return result
