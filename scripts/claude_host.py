#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Owned Claude Code stream bridge for the guardian launcher; never a standalone watchdog."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from guardian import Controller, compat
from guardian.checkpoint import Checkpoints
from guardian.claude_host import ClaudeStreamHost
from guardian.controller import encoded, require
from guardian.monitor import Monitor
from guardian.routing import RuntimeRouter
from guardian.recovery import ContextRecovery


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--executable', default='claude')
    args = parser.parse_args()
    stop_file = None
    def stop():
        return stop_file is not None and compat.stop_requested(stop_file)
    controller = client = None
    last = None
    def publish():
        nonlocal last
        summary = client.summary()
        current = encoded(summary)
        if current != last:
            Checkpoints(controller).set_meta('native_host:' + client.run_id, summary)
            print(encoded({'type': 'guardian.host', 'host': summary}), flush=True)
            last = current
    def checkpoint(reason, detail=''):
        print(encoded({'type': 'guardian.checkpoint', 'reason': reason, 'detail': str(detail)[:512]}), flush=True)
        return 1
    try:
        payload = json.loads(sys.stdin.read(65537))
        settings = payload.pop('host_settings')
        require(settings.get('provider') == 'claude', 'Claude bridge received a foreign host configuration')
        root = Path(settings['workspace']).resolve(strict=True)
        run_id = payload['assignment']['id']
        database = Path(settings['database']).resolve(strict=True)
        require(database.is_relative_to(root), 'Host ledger must remain inside the assigned workspace')
        stop_file = Path(settings['stop_file'])
        require(stop_file.name == compat.STOP_REQUEST and stop_file.parent.resolve(strict=True)
                .is_relative_to(root / '.agent-runtime/guardian/executions'), 'Stop request must live in the run execution directory')
        arguments = settings['arguments']
        require(isinstance(arguments, list) and all(isinstance(a, str) for a in arguments) and
                '--append-system-prompt' in arguments and '--strict-mcp-config' in arguments and
                '--input-format' in arguments and not any(a == 'bypassPermissions' or a.startswith('--resume') for a in arguments),
                'Claude bridge arguments must keep the launcher policy flags')
        controller = Controller(database, root)
        execution = controller.db.execute('SELECT observation FROM executions WHERE run_id=?', (run_id,)).fetchone()
        require(execution and json.loads(execution[0])['state'] in {'CLAIMED', 'RUNNING'}, 'Stream bridge requires a consumed launcher claim')
        run = controller.run(run_id)
        require(run['state'] in {'STARTING', 'WORKING'}, 'Stream bridge requires an active assignment')
        router = RuntimeRouter(controller)
        plan = router.get_plan(run_id)
        require(plan['requested'] == settings['requested'] and plan['requested']['provider'] == 'claude' and
                router.policy()[1] == plan['policy_fingerprint'], 'Host runtime plan changed before model execution')
        recovery = ContextRecovery(controller).validate_plan(plan, 'host')
        require(payload.get('context_recovery') == recovery, 'Host recovery packet differs from the counted plan')
        Monitor(controller).admit('claude')
        client = ClaudeStreamHost(run_id, [args.executable, *arguments], root, own_process_group=False,
                                  expected_tools=settings['expected_tools'], requested=settings['requested'],
                                  trace=stop_file.parent / 'host-stream.jsonl').connect()
        publish()
        require(not stop(), 'Host interrupted before model execution')
        Monitor(controller).admit('claude')
        client.start_turn(encoded(payload))
        publish()
        while client.turn_status == 'inProgress':
            if stop():
                client.interrupt(settings.get('interrupt_seconds', 3))
                publish()
                return 1
            client.poll()
            publish()
            if client.quota_rejected:
                client.interrupt(settings.get('interrupt_seconds', 3))
                publish()
                return checkpoint('quota_rejected', 'provider reported a rejected rate-limit window')
        publish()
        require(client.turn_status == 'completed', 'Native turn failed or was interrupted')
        # Automatic native compaction has no trusted semantic reread acknowledgment here.
        require(not client.compactions, 'Native compaction requires host revalidation before continuation')
        print(encoded({'type': 'result', 'subtype': 'success', 'is_error': False, 'permission_denials': [],
                       'usage': client.usage or {}, 'total_cost_usd': client.cost_usd_estimate}), flush=True)
        return 0
    except (ValueError, OSError, TimeoutError, KeyError, TypeError, sqlite3.Error, RecursionError) as error:
        return checkpoint(type(error).__name__, error)
    finally:
        if client:
            client.close()
        if controller:
            controller.close()


if __name__ == '__main__':
    sys.exit(main())
