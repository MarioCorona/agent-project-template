#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Owned App Server bridge for the guardian launcher; never a standalone watchdog."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from guardian import Controller, compat
from guardian.checkpoint import Checkpoints
from guardian.codex_host import CodexAppServer
from guardian.codex_compaction import CompactionCycle
from guardian.controller import encoded, require
from guardian.monitor import Monitor
from guardian.routing import RuntimeRouter
from guardian.recovery import ContextRecovery


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--executable', default='codex')
    args = parser.parse_args()
    stop_file = None
    def stop():
        # Cooperative, provider-neutral interruption: the launcher writes this file
        # inside the run's own execution directory instead of sending a signal.
        return stop_file is not None and compat.stop_requested(stop_file)
    controller = client = cycle = None
    last = None
    def publish():
        nonlocal last
        summary = client.summary()
        current = encoded(summary)
        if current != last:
            Checkpoints(controller).set_meta('native_host:' + client.run_id, summary)
            print(encoded({'type': 'guardian.host', 'host': summary}), flush=True)
            last = current
    try:
        payload = json.loads(sys.stdin.read(65537))
        settings = payload.pop('host_settings')
        root = Path(settings['workspace']).resolve(strict=True)
        run_id = payload['assignment']['id']
        database = Path(settings['database']).resolve(strict=True)
        require(database.is_relative_to(root), 'Host ledger must remain inside the assigned workspace')
        stop_file = Path(settings['stop_file'])
        require(stop_file.name == compat.STOP_REQUEST and stop_file.parent.resolve(strict=True)
                .is_relative_to(root / '.agent-runtime/guardian/executions'), 'Stop request must live in the run execution directory')
        controller = Controller(database, root)
        execution = controller.db.execute('SELECT observation FROM executions WHERE run_id=?', (run_id,)).fetchone()
        require(execution and json.loads(execution[0])['state'] in {'CLAIMED', 'RUNNING'}, 'App Server bridge requires a consumed launcher claim')
        run = controller.run(run_id)
        require(run['state'] in {'STARTING', 'WORKING'}, 'App Server bridge requires an active assignment')
        router = RuntimeRouter(controller)
        plan = router.get_plan(run_id)
        require(plan['requested'] == settings['requested'] and router.policy()[1] == plan['policy_fingerprint'], 'Host runtime plan changed before model execution')
        recovery = ContextRecovery(controller).validate_plan(plan, 'app-server')
        require(payload.get('context_recovery') == recovery, 'Host recovery packet differs from the counted plan')
        Monitor(controller).admit('codex')
        client = CodexAppServer(run_id, [args.executable, 'app-server', '--stdio'], root, own_process_group=False).connect()
        client.native_context_version = settings.get('native_context_version')
        client.start_thread(settings['instructions'], settings['requested'], payload['compaction'])
        if settings.get('compaction_host'):
            require(payload['compaction']['mode'] == 'NATIVE_REQUESTED' and not recovery,
                    'Automatic host compaction requires configured compaction without recovery')
            cycle = CompactionCycle(controller, client, stop_file.parent, payload['compaction'],
                payload['compaction']['preserved_handoff']['handoff_ref']['path'], stop, publish)
        publish()
        require(not stop(), 'Host interrupted before model execution')
        Monitor(controller).admit('codex')
        client.start_turn(encoded(payload))
        publish()
        while True:
            while client.turn_status == 'inProgress':
                if stop():
                    client.timeout = 0.25
                    client.interrupt()
                    publish()
                    return 1
                client.poll()
                publish()
                capacity = client.usage and client.usage['model_context_window']
                requested_capacity = payload['compaction'].get('context_window_tokens')
                require(capacity is None or requested_capacity is None or capacity == requested_capacity,
                        'Reported native context capacity differs from the configured threshold basis')
            publish()
            require(client.turn_status == 'completed', 'Native turn failed or was interrupted')
            if not cycle or not cycle.boundary():
                break
            cycle.continue_work()
        publish()
        require(client.turn_status == 'completed', 'Native turn failed or was interrupted')
        if client.native_context_version:
            client.current_context()
        # Automatic native compaction has no trusted semantic reread acknowledgment here.
        require(not client.compactions or cycle and client.semantic_revalidation,
                'Native compaction requires host revalidation before continuation')
        usage = None
        if client.usage:
            sample = client.usage['last']
            usage = dict(input_tokens=sample['inputTokens'], output_tokens=sample['outputTokens'],
                         cached_input_tokens=sample['cachedInputTokens'])
        print(encoded({'type': 'turn.completed', 'usage': usage}), flush=True)
        return 0
    except (ValueError, OSError, TimeoutError, KeyError, TypeError, sqlite3.Error, RecursionError) as error:
        if cycle and client.compaction_control['action'] != 'CHECKPOINT':
            cycle.checkpoint(error)
        print(encoded({'type': 'guardian.checkpoint', 'reason': type(error).__name__, 'detail': str(error)[:512]}), flush=True)
        return 1
    finally:
        if client:
            client.close()
        if controller:
            controller.close()


if __name__ == '__main__':
    sys.exit(main())
