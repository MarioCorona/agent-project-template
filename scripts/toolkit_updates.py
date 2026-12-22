# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Stable release discovery, explicit self-update and opt-in cached notices."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid
from urllib.parse import urlsplit

try:
    from .file_transactions import writer_lock
    from .project_configuration import load_json
    from .toolkit_distribution import (ROOT, INSTALLATION, SNAPSHOT, collect, describe, destination,
                                       install, launcher_text, replace_file, require,
                                       repository_environment, repository_sources, source_repository)
except ImportError:
    from file_transactions import writer_lock
    from project_configuration import load_json
    from toolkit_distribution import (ROOT, INSTALLATION, SNAPSHOT, collect, describe, destination,
                                      install, launcher_text, replace_file, require,
                                      repository_environment, repository_sources, source_repository)

INTERVAL = 24 * 60 * 60
NETWORK_TIMEOUT = 12
VERSION_PATTERN = r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)'


def version_key(value):
    require(isinstance(value, str) and len(value) <= 64 and re.fullmatch(VERSION_PATTERN, value),
            'Expected a stable version such as 1.2.3')
    return tuple(map(int, value.split('.')))


def repository_url(value):
    require(isinstance(value, str) and value and not value.startswith('-') and
            not any(character in value for character in '\r\n\0'), 'Invalid update repository')
    parsed = urlsplit(value)
    require(parsed.scheme in {'https', 'ssh', 'file'} and not parsed.password and
            not parsed.query and not parsed.fragment and
            (parsed.scheme == 'file' or bool(parsed.hostname)) and
            (parsed.scheme != 'https' or not parsed.username),
            'Use an HTTPS, SSH or file Git URL without embedded passwords or HTTPS credentials')
    return value


def read_file(path):
    path = destination(path)
    require(not path.exists() or path.is_file(), 'Expected a regular file: ' + str(path))
    return path.read_bytes() if path.exists() else None


def installed_context(root=ROOT, verify=True):
    root = destination(root)
    require(root.parent.name == 'versions' and (root / SNAPSHOT).is_file(),
            'Run this command from an installed agents-monitor toolkit; install it first')
    prefix = destination(root.parent.parent)
    raw = read_file(prefix / INSTALLATION)
    require(raw is not None, 'Installation record is missing; rerun the installer to reconcile it')
    record = load_json(raw.decode('utf-8'))
    require(isinstance(record, dict) and type(record.get('schema_version')) is int and record['schema_version'] == 1 and
            isinstance(record.get('launcher'), str) and Path(record['launcher']).is_absolute() and
            isinstance(record.get('content_sha256'), str) and re.fullmatch('[0-9a-f]{64}', record['content_sha256']),
            'Invalid installation record; preserve it for reconciliation')
    active = destination(prefix / 'versions' / record['content_sha256'])
    if verify:
        description = describe(active)
    else:
        manifest = read_file(active / SNAPSHOT)
        require(manifest is not None, 'Active snapshot manifest is missing')
        description = load_json(manifest.decode('utf-8'))
        require(isinstance(description, dict) and description.get('content_sha256') == record['content_sha256'],
                'Invalid active snapshot manifest')
    version_key(description.get('version'))
    launcher = destination(record['launcher'])
    previous = read_file(launcher)
    require(previous is not None and hashlib.sha256(previous).hexdigest() == record.get('launcher_sha256') and
            previous == launcher_text(active).encode('utf-8'),
            'Installed launcher changed; preserve it and reconcile before updating')
    return dict(prefix=prefix, launcher=launcher, snapshot=active, description=description,
                record=record, record_bytes=raw, launcher_bytes=previous)


def selected_repository(context, repository=None, host=None):
    require(repository is None or host is None, 'Choose either --repository or --host')
    if repository is None and host is not None:
        sources = repository_sources(context['snapshot'])
        require(host in sources, 'Unknown update host for this installation')
        repository = sources[host]
    return repository_url(repository or context['record'].get('update_repository') or
                          source_repository(context['snapshot']))


def compatibility():
    sys.path.insert(0, str(ROOT / 'src'))
    from guardian import compat
    return compat


def git(arguments, cwd, timeout=NETWORK_TIMEOUT):
    environment = dict(repository_environment(), GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never', SSH_ASKPASS_REQUIRE='never')
    compat = compatibility()
    process = compat.popen(['git', *arguments], cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        try:
            output, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            raise ValueError('Update repository request timed out; the installation is unchanged') from None
        require(process.returncode == 0, 'Update repository is unavailable; check network access and Git credentials')
        return output.decode('utf-8')
    finally:
        compat.stop_tree(process)
        for stream in (process.stdout, process.stderr):
            if stream is not None and not stream.closed:
                stream.close()


def releases(repository):
    repository_url(repository)
    with tempfile.TemporaryDirectory(prefix='agents-monitor-release-query-') as directory:
        output = git(['ls-remote', '--heads', '--', repository, 'refs/heads/release/v*'], directory)
    require(len(output) <= 1024 * 1024, 'Release listing exceeds its limit')
    found = {}
    for line in output.splitlines():
        match = re.fullmatch(r'([0-9a-f]{40}|[0-9a-f]{64})\trefs/heads/release/v(' + VERSION_PATTERN + ')', line)
        if match and len(match[2]) <= 64:
            value = match[2]
            require(value not in found, 'Duplicate stable release')
            found[value] = dict(version=value, ref='release/v' + value, revision=match[1])
    return sorted(found.values(), key=lambda item: version_key(item['version']))


def settings(context):
    raw = read_file(context['prefix'] / 'update-preferences.json')
    if raw is None:
        return dict(schema_version=1, notify_on_start=False), raw
    value = load_json(raw.decode('utf-8'))
    require(isinstance(value, dict) and set(value) == {'schema_version', 'notify_on_start'} and
            type(value['schema_version']) is int and value['schema_version'] == 1 and
            type(value['notify_on_start']) is bool, 'Invalid saved update preferences')
    return value, raw


def configure_notice(context, enabled):
    value, previous = settings(context)
    value['notify_on_start'] = enabled
    replace_file(context['prefix'] / 'update-preferences.json',
                 (json.dumps(value, indent=2) + '\n').encode(), previous)
    return dict(status='configured', notify_on_start=enabled, interval_hours=24,
                preferences_preserved=True, project_pins='unchanged', model_calls=0)


def cache_path(context):
    return destination(context['prefix'] / 'updates/cache.json')


def read_cache(context):
    raw = read_file(cache_path(context))
    try:
        value = load_json(raw.decode('utf-8')) if raw else None
        if value is None:
            return None, raw
        require(isinstance(value, dict) and value.get('schema_version') == 1 and
                type(value.get('checked_at')) in {int, float} and
                isinstance(value.get('repository'), str) and value.get('status') in {'checked', 'unavailable'} and
                isinstance(value.get('releases'), list),
                'Invalid saved update cache')
        for release in value['releases']:
            require(isinstance(release, dict), 'Invalid cached release')
            version_key(release.get('version'))
            require(release.get('ref') == 'release/v' + release['version'] and
                    isinstance(release.get('revision'), str) and re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', release['revision']),
                    'Invalid cached release identity')
    except (ValueError, UnicodeError, TypeError, KeyError):
        # Cache data is disposable; saved user preferences are never repaired implicitly.
        return None, raw
    return value, raw


def cache_is_fresh(cache, repository):
    return bool(cache and cache['repository'] == repository and 0 <= time.time() - cache['checked_at'] < INTERVAL)


def save_cache(context, record):
    folder = destination(context['prefix'] / 'updates')
    folder.mkdir(mode=0o700, exist_ok=True)
    target = cache_path(context)
    temporary = folder / ('cache-' + uuid.uuid4().hex + '.tmp')
    compat = compatibility()
    try:
        with temporary.open('x', encoding='utf-8', newline='') as stream:
            stream.write(json.dumps(record, indent=2) + '\n')
        compat.replace_owned_file(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()


def report(context, repository, available):
    current = context['description']['version']
    latest = max(available, key=lambda item: version_key(item['version'])) if available else None
    newer = bool(latest and version_key(latest['version']) > version_key(current))
    return dict(status='update_available' if newer else 'up_to_date' if latest else 'no_releases',
                current_version=current, latest=latest, repository=repository,
                update_available=newer, project_pins='unchanged', model_calls=0)


def check_updates(repository=None, host=None, root=ROOT, save=True):
    context = installed_context(root)
    selected = selected_repository(context, repository, host)
    available = releases(selected)
    result = report(context, selected, available)
    if save:
        try:
            save_cache(context, dict(schema_version=1, checked_at=time.time(), status='checked',
                                     repository=selected, releases=available))
            result['cache_saved'] = True
        except (OSError, ValueError):
            result['cache_saved'] = False
    return result


def self_update(repository=None, host=None, release=None, dry_run=False, root=ROOT):
    context = installed_context(root)
    selected = selected_repository(context, repository, host)
    if release is not None:
        version_key(release)
    available = releases(selected)
    target = next((item for item in available if item['version'] == release), None) if release else available[-1] if available else None
    require(target is not None, 'No matching stable release is available')
    current = context['description']['version']
    require(release is None or version_key(target['version']) >= version_key(current),
            'Self-update never downgrades the active installation')
    result = dict(status='planned' if dry_run else 'up_to_date', current_version=current, target=target,
                  repository=selected, prefix=str(context['prefix']), command=str(context['launcher']),
                  preferences_preserved=True, project_pins='unchanged', model_calls=0)
    if version_key(target['version']) <= version_key(current):
        return dict(result, status='up_to_date', action='none')
    if dry_run:
        return result
    folder = destination(context['prefix'] / 'updates')
    folder.mkdir(mode=0o700, exist_ok=True)
    with writer_lock(destination(folder / 'self-update.lock')):
        with tempfile.TemporaryDirectory(prefix='agents-monitor-self-update-') as directory:
            download = Path(directory) / 'toolkit'
            git(['clone', '--depth', '1', '--branch', target['ref'], '--', selected, str(download)], directory, timeout=120)
            revision = git(['rev-parse', '--verify', 'HEAD'], download).strip()
            require(revision == target['revision'], 'Release ref changed while downloading; retry after reviewing the source')
            try:
                description = describe(download)
                for name, content in collect(download).items():
                    if name.endswith('.py'):
                        compile(content, name, 'exec')
            except SyntaxError:
                raise ValueError('Release requires unsupported Python syntax; the installation is unchanged') from None
            require(description.get('version') == target['version'], 'Release declaration does not match its stable branch')
            require(description.get('compatibility_version') == context['description'].get('compatibility_version'),
                    'Release changes the installer compatibility generation; use its published bootstrap instead')
            require(read_file(context['prefix'] / INSTALLATION) == context['record_bytes'] and
                    read_file(context['launcher']) == context['launcher_bytes'],
                    'Installation changed during self-update; retry without overwriting concurrent changes')
            installed = install(context['prefix'], context['launcher'].parent, source=download,
                                update_repository=selected, expected_record=context['record_bytes'])
    return dict(result, status='updated', version=installed['version'], content_sha256=installed['content_sha256'],
                snapshot=installed['snapshot'], source_revision=revision)


def refresh_startup_cache(root=ROOT):
    context = installed_context(root)
    if not settings(context)[0]['notify_on_start']:
        return
    selected = selected_repository(context)
    folder = destination(context['prefix'] / 'updates')
    folder.mkdir(mode=0o700, exist_ok=True)
    with writer_lock(destination(folder / 'notice.lock')):
        cache, _ = read_cache(context)
        if cache_is_fresh(cache, selected):
            return
        try:
            available = releases(selected)
            value = dict(status='checked', releases=available)
        except (OSError, ValueError, subprocess.SubprocessError):
            known = cache.get('releases', []) if cache and cache['repository'] == selected else []
            value = dict(status='unavailable', releases=known)
        # A failed attempt also backs off for a day; offline starts remain quiet.
        if settings(context)[0]['notify_on_start']:
            save_cache(context, dict(schema_version=1, checked_at=time.time(), repository=selected, **value))


def startup_notice(root=ROOT):
    """Read cached metadata only; any network access belongs to a bounded worker."""
    try:
        root = Path(root)
        if root.parent.name != 'versions' or not (root / SNAPSHOT).is_file():
            return
        if not settings(dict(prefix=destination(root.parent.parent)))[0]['notify_on_start']:
            return
        context = installed_context(root, verify=False)
        if not settings(context)[0]['notify_on_start']:
            return
        selected = selected_repository(context)
        cache, _ = read_cache(context)
        fresh = cache_is_fresh(cache, selected)
        if cache and cache['repository'] == selected:
            result = report(context, selected, cache.get('releases') or [])
            if result['update_available']:
                label = ' is available' if fresh and cache['status'] == 'checked' else ' was found by a previous check'
                print('agents-monitor ' + result['latest']['version'] + label + ' (installed: ' +
                      result['current_version'] + '). Run agents-monitor self-update. Project pins stay unchanged.', file=sys.stderr)
        if fresh:
            return
        compat = compatibility()
        subprocess.Popen([sys.executable, str(root / 'scripts/toolkit_updates.py'), '--refresh-startup-cache'],
                         cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, **compat.group_kwargs())
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return  # Optional notices can never prevent the native client from opening.


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh-startup-cache', action='store_true', required=True)
    parser.parse_args()
    try:
        refresh_startup_cache()
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.exit(1)
