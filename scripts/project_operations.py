# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Read-only diagnostics and opt-in, owned monitor processes without model calls."""

import argparse
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import uuid

try:
    from . import initialize_project as bootstrap
    from .project_start import executable
    from .toolkit_distribution import ROOT, describe, require
    from .file_transactions import writer_lock
except ImportError:
    import initialize_project as bootstrap
    from project_start import executable
    from toolkit_distribution import ROOT, describe, require
    from file_transactions import writer_lock

sys.path.insert(0, str(ROOT / 'src'))
from guardian import compat


def runtime(root):
    return bootstrap.safe_path(root, '.agent-runtime/supervision')


def ledger(root):
    path = bootstrap.safe_path(root, '.agent-runtime/guardian/state.sqlite')
    if not path.is_file():
        return dict(initialized=False, configured=False, active_registered_runs=0)
    # Diagnostics must not create a ledger, migrate a schema, refresh quota or
    # change project/account observations merely by inspecting them.
    with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as database:
        metadata = dict(database.execute('SELECT key,value FROM metadata'))
        binding = json.loads(metadata.get('monitor_binding', 'null'))
        require(binding is None or isinstance(binding, dict) and isinstance(binding.get('registry'), str) and
                Path(binding['registry']).is_absolute(), 'Invalid saved monitor binding')
        count = 0
        if database.execute("SELECT 1 FROM sqlite_master WHERE name='executions'").fetchone():
            count = sum(json.loads(row[0]).get('state') in {'CLAIMED', 'RUNNING'}
                        for row in database.execute('SELECT observation FROM executions'))
    return dict(initialized=True, configured=bool(binding), active_registered_runs=count,
                registry_available=bool(binding and Path(binding['registry']).is_file()))


def watcher(root):
    folder = runtime(root)
    path = bootstrap.safe_path(root, '.agent-runtime/supervision/service.json')
    if not path.is_file():
        return dict(state='stopped', running=False)
    record = json.loads(path.read_text(encoding='utf-8'))
    require(isinstance(record, dict) and record.get('schema_version') == 1 and
            isinstance(record.get('token'), str) and len(record['token']) == 32 and
            all(c in '0123456789abcdef' for c in record['token']) and
            type(record.get('pid')) is int and record['pid'] > 0 and
            type(record.get('heartbeat')) in {int, float}, 'Invalid supervision process record')
    alive = compat.process_exists(record['pid'])
    owner_name = 'owner-' + record['token'] + '.lock'
    require(record.get('owner_lock') is None or record.get('owner_lock') == owner_name, 'Invalid supervision owner lock identity')
    lock = bootstrap.safe_path(root, '.agent-runtime/supervision/' + (owner_name if record.get('owner_lock') else 'owner.lock'))
    held = compat.lock_is_held(lock)
    age = time.monotonic() - record['heartbeat']
    fresh = record.get('boot') == compat.boot_identifier() and 0 <= age < 6
    running = record.get('state') == 'running' and held is True and fresh
    return dict(record, state='running' if running else record.get('state') if
                record.get('state') in {'stopped', 'failed'} else 'stale', running=running,
                heartbeat_age_seconds=max(0, age), owner_lock_held=held, pid_visible=alive,
                ownership='token_lock' if record.get('owner_lock') else 'legacy_owner_lock',
                observation_reason='fresh_owned_heartbeat' if running else 'owner_lock_unavailable' if held is None else
                'owner_not_running' if held is False else 'heartbeat_stale_or_terminal',
                log=str(folder / 'service.log'))


def status(root):
    answers, _ = bootstrap.read_configuration(root)
    record_path = bootstrap.safe_path(root, '.agents-monitor.json')
    record = bootstrap.load_json(record_path.read_text(encoding='utf-8')) if record_path.is_file() else {}
    require(isinstance(record, dict) and (not record or type(record.get('schema_version')) is int and
            (record['schema_version'] == 1 and record.get('mode', 'initialized') == 'initialized' or
             record['schema_version'] == 2 and record.get('mode') == 'adopted') and
            isinstance(record.get('toolkit'), dict)), 'Invalid project toolkit record')
    if record.get('mode') == 'adopted':
        answers = {key: value for key, value in answers.items()
                   if key in bootstrap.QUESTIONS or key == 'deferred_decisions'}
    bootstrap.validate_answers(answers)
    details = ledger(root)
    return dict(status='observed', target=str(root), preference=answers.get('supervision_startup', 'pending'),
                toolkit=record.get('toolkit'), configuration_complete=not bootstrap.missing_answers(answers),
                guardian=details, watcher=watcher(root),
                interactive_session_supervised=False, enforcement='registered guardian launches only', model_calls=0)


def doctor(root):
    checks = []
    try:
        observed = status(root)
        answers, _ = bootstrap.read_configuration(root)
        checks.append(dict(name='configuration', ok=observed['configuration_complete']))
        for name in ('AGENTS.md', 'PROJECT_CONFIG.md', '.agents-monitor.json'):
            checks.append(dict(name=name, ok=bootstrap.safe_path(root, name).is_file()))
        description = describe()
        checks.append(dict(name='toolkit_pin', ok=bool(observed['toolkit']) and
                           observed['toolkit'].get('content_sha256') == description['content_sha256']))
        for provider in answers.get('native_tools') or []:
            try:
                found = str(executable(provider, root))
                checks.append(dict(name=provider + '_cli', ok=True, path=found))
            except ValueError as error:
                checks.append(dict(name=provider + '_cli', ok=False, message=str(error)))
        checks.extend(dict(name=key, ok=observed['guardian'].get(key, False))
                      for key in ('initialized', 'configured', 'registry_available'))
        checks.append(dict(name='watcher', ok=observed['watcher']['running'], state=observed['watcher']['state']))
        try:
            from .project_recovery import entries
        except ImportError:
            from project_recovery import entries
        pending = [item for item in entries(root) if item['phase'] != 'completed']
        checks.append(dict(name='file_recovery', ok=not pending, pending=pending))
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
        observed = None
        checks.append(dict(name='project', ok=False, message=str(error)))
    return dict(status='healthy' if all(check['ok'] for check in checks) else 'needs_attention',
                checks=checks, observed=observed, model_calls=0,
                next_action='Resolve reported prerequisites; monitoring remains optional and grants no extra authority.')


def write_service(folder, record):
    temporary = folder / ('service.' + record['token'] + '.tmp')
    with temporary.open('w', encoding='utf-8') as stream:
        json.dump(record, stream)
        stream.flush()
        os.fsync(stream.fileno())
    compat.replace_owned_file(temporary, folder / 'service.json')


def supervise(root, action, session_consent=False):
    if action == 'status':
        return status(root)
    folder = runtime(root)
    current = watcher(root)
    if action == 'stop':
        if not current['running']:
            return dict(status='not_running', watcher=current, model_calls=0)
        # A token-addressed request is handled by the owner. Never signal a PID
        # from a stale file, which could belong to an unrelated reused process.
        stop = folder / ('stop-' + current['token'])
        stop.touch(exist_ok=True)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            observed = watcher(root)
            if observed.get('token') != current['token'] or not observed['running']:
                return dict(status='stopped', watcher=observed, model_calls=0)
            time.sleep(0.1)
        raise ValueError('Stop requested; owner has not acknowledged it. Inspect supervision status and log.')
    require(action == 'start', 'Unknown supervision action')
    answers, _ = bootstrap.read_configuration(root)
    bootstrap.validate_answers(answers)
    require(answers.get('supervision_startup') == 'enabled' or session_consent,
            'Supervision needs saved consent or --session-consent after explicit acceptance')
    require(answers.get('supervision_startup') != 'disabled' or session_consent,
            'Supervision is disabled')
    if current['running']:
        return dict(status='already_running', watcher=current, model_calls=0)
    details = ledger(root)
    require(details['initialized'] and details['configured'] and details.get('registry_available'),
            'Configure the guardian ledger and explicit monitor binding/registry first; run doctor')
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    token = uuid.uuid4().hex
    with bootstrap.safe_path(root, '.agent-runtime/supervision/service.log').open('ab') as log:
        child = subprocess.Popen([sys.executable, str(ROOT / 'scripts/project_operations.py'),
                                  '--worker', str(root), '--token', token], cwd=root,
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log, **compat.group_kwargs())
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        current = watcher(root)
        if current['running'] and (current.get('token') == token or current.get('owner_lock')):
            return dict(status='started' if current.get('token') == token else 'already_running',
                        watcher=current, interactive_session_supervised=False, model_calls=0)
        if child.poll() is not None:
            # A simultaneous starter may own the lock but not have published its
            # first heartbeat yet. Keep waiting for the winning owner.
            if child.returncode != 3:
                raise ValueError('Watcher failed to start; inspect ' + str(folder / 'service.log'))
        time.sleep(0.1)
    raise ValueError('Watcher startup is pending; inspect supervision status and log before retrying')


def worker(root, token):
    from guardian import Controller
    from guardian.monitor import Monitor
    folder = runtime(root)
    try:
        owner_name = 'owner-' + token + '.lock'
        with writer_lock(bootstrap.safe_path(root, '.agent-runtime/supervision/owner.lock')), \
                writer_lock(bootstrap.safe_path(root, '.agent-runtime/supervision/' + owner_name)):
            record = dict(schema_version=1, token=token, pid=os.getpid(), boot=compat.boot_identifier(),
                          state='running', heartbeat=time.monotonic(), owner_lock=owner_name)
            controller = None
            try:
                details = ledger(root)
                require(details['configured'] and details.get('registry_available'), 'Monitor prerequisites changed')
                controller = Controller(root / '.agent-runtime/guardian/state.sqlite', root)
                monitor = Monitor(controller)
                while not (folder / ('stop-' + token)).exists():
                    monitor.refresh()
                    observed = monitor.status()
                    record.update(heartbeat=time.monotonic(), monitor=observed,
                                  checkpoint=monitor.checkpoint_if_safe(observed))
                    write_service(folder, record)
                    time.sleep(1)
                record['state'] = 'stopped'
            except Exception as error:
                record.update(state='failed', error=str(error))
            finally:
                if controller is not None:
                    controller.close()
                record['heartbeat'] = time.monotonic()
                write_service(folder, record)
            return 0 if record['state'] == 'stopped' else 1
    except ValueError:
        return 3


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', type=Path, required=True)
    parser.add_argument('--token', required=True)
    args = parser.parse_args()
    sys.exit(worker(args.worker.resolve(strict=True), args.token))
