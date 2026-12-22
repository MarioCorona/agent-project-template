# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Offline, versioned toolkit installation using only the Python standard library."""

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

try:
    from .file_transactions import replace_file
    from .toolkit_version import VERSION, COMPATIBILITY_VERSION, RELEASE_REF
except ImportError:
    from file_transactions import replace_file
    from toolkit_version import VERSION, COMPATIBILITY_VERSION, RELEASE_REF

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ('agents', 'templates', 'rules', 'scripts', 'src', 'docs', 'examples')
SNAPSHOT = 'TOOLKIT.json'
INSTALLATION = 'installation.json'
DEFAULT_REPOSITORY = 'https://github.com/MarioCorona/agent-project-template.git'
REPOSITORIES = {'github': DEFAULT_REPOSITORY}


def repository_environment():
    """Repository-local environment from a consuming project cannot redirect Git."""
    environment = dict(os.environ)
    for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE'):
        environment.pop(key, None)
    return environment


def repository_sources(root=ROOT):
    """Private host configuration stays outside the public source tree."""
    root = Path(root)
    private = root / '.gitea/distribution.json'
    marker = root / SNAPSHOT
    require(not private.is_symlink() and not (root / '.gitea').is_symlink(), 'Private distribution configuration cannot use symlinks')
    if private.is_file():
        extra = json.loads(private.read_text(encoding='utf-8'))
    elif marker.is_file():
        require(not marker.is_symlink(), 'Toolkit snapshot manifest cannot use symlinks')
        extra = json.loads(marker.read_text(encoding='utf-8')).get('repository_sources', {})
    else:
        extra = {}
    require(isinstance(extra, dict) and set(extra) <= {'github', 'gitea'}, 'Invalid repository source configuration')
    sources = dict(REPOSITORIES)
    for key, value in extra.items():
        require(isinstance(value, str) and '\n' not in value and '\r' not in value, 'Invalid repository source URL')
        parsed = urlsplit(value)
        require(parsed.scheme == 'https' and parsed.hostname and not parsed.username and not parsed.password and
                not parsed.query and not parsed.fragment and parsed.path.endswith('.git'),
                'Repository source must be an HTTPS Git URL without credentials')
        require(key != 'github' or value == DEFAULT_REPOSITORY, 'The public source must remain GitHub')
        sources[key] = value
    return sources


def source_repository(root=ROOT):
    """Recognize public mirrors locally; never render credentials or private hosts."""
    root = Path(root)
    sources = repository_sources(root)
    if (root / SNAPSHOT).exists():
        value = describe(root).get('source_repository')
        return value if value in sources.values() else DEFAULT_REPOSITORY
    if not (root / '.git').exists():
        return DEFAULT_REPOSITORY
    result = subprocess.run(['git', '-C', str(root), 'config', '--get', 'remote.origin.url'],
                            capture_output=True, text=True, timeout=5, check=False, env=repository_environment())
    value = result.stdout.strip() if result.returncode == 0 else ''
    try:
        if '://' in value:
            parsed = urlsplit(value)
            host, path = parsed.hostname, parsed.path.lstrip('/')
        else:
            match = re.fullmatch(r'(?:[^@/:]+@)?([^/:]+):(.+)', value)
            host, path = match.groups() if match else ('', '')
        for public in sources.values():
            parsed = urlsplit(public)
            if (host or '').lower() == parsed.hostname and path.removesuffix('.git').lower() == parsed.path.lstrip('/').removesuffix('.git').lower():
                return public
    except ValueError:
        pass
    return DEFAULT_REPOSITORY


def bootstrap_command(repository=DEFAULT_REPOSITORY, ref=RELEASE_REF, prefix=None, bin_dir=None,
                      dry_run=False, shell='posix', chat_language=None, documentation_language=None,
                      non_interactive=False):
    """Print-safe, standalone download/install command; rendering performs no I/O."""
    require(shell in {'posix', 'powershell', 'cmd'}, 'Unsupported bootstrap shell')
    require(isinstance(repository, str) and repository and not repository.startswith('-'), 'Invalid bootstrap repository')
    require(isinstance(ref, str) and ref and not ref.startswith('-'), 'Invalid bootstrap branch or tag')
    options = []
    for flag, value in (('--prefix', prefix), ('--bin-dir', bin_dir),
                        ('--chat-language', chat_language), ('--documentation-language', documentation_language)):
        if value is not None:
            require(isinstance(value, str) and value, 'Invalid bootstrap installation path')
            options.extend([flag, value])
    require(not any('\n' in value or '\r' in value for value in [repository, ref, *options]),
            'Bootstrap arguments must fit on one line')
    if dry_run:
        options.append('--dry-run')
    if non_interactive:
        options.append('--non-interactive')
    clone = ['git', 'clone', '--depth', '1', '--branch', ref, '--', repository]
    def literal(value):
        if shell == 'posix':
            # This produces Python string literals; shlex below handles shell quoting.
            return json.dumps(value, ensure_ascii=False)
        # Keep double quotes out of the native argument, including on older PowerShell.
        escaped = value.replace('\\', '\\\\').replace("'", "\\'").replace('"', '\\x22')
        if shell == 'cmd':
            # Prevent environment/delayed expansion even inside CMD double quotes.
            for character in '%!^':
                escaped = escaped.replace(character, '\\x' + format(ord(character), '02x'))
        return "'" + escaped + "'"
    def string_list(values):
        return '[' + ','.join(literal(value) for value in values) + ']'
    program = (
        'import subprocess,sys,tempfile; from pathlib import Path; '
        f'sys.version_info >= (3,11) or sys.exit({literal("Python 3.11+ is required")}); '
        f't=tempfile.TemporaryDirectory(prefix={literal("agents-monitor-download-")}); p=Path(t.name)/{literal("toolkit")}; '
        f'subprocess.run({string_list(clone)}+[str(p)],check=True,timeout=120); '
        f'subprocess.run([sys.executable,str(p/{literal("scripts/install.py")})]+{string_list(options)},check=True,timeout=120); '
        't.cleanup()'
    )
    if shell == 'powershell':
        return 'py -3 -c "' + program.replace('`', '``').replace('$', '`$') + '"'
    if shell == 'cmd':
        return 'python -c "' + program + '"'
    return shlex.join(['python3', '-c', program])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def destination(path):
    path = Path(path).expanduser().absolute()
    for part in (path, *path.parents):
        require(not part.is_symlink(), 'Installation destinations cannot use symlinks: ' + str(part))
    return path


def collect(root):
    root = Path(root)
    files = {}
    for directory in PAYLOAD:
        folder = root / directory
        require(folder.is_dir() and not folder.is_symlink(), 'Missing toolkit directory: ' + directory)
        for path in sorted(folder.rglob('*')):
            relative = path.relative_to(root)
            if any(part in {'__pycache__', '.agents-monitor-recovery'} for part in relative.parts) or path.suffix in {'.pyc', '.pyo'}:
                continue
            require(not path.is_symlink(), 'Toolkit payload cannot contain symlinks: ' + str(relative))
            if path.is_file():
                files[relative.as_posix()] = path.read_bytes()
    for name in ('README.md', 'LICENSE'):
        path = root / name
        require(path.is_file() and not path.is_symlink(), 'Missing toolkit ' + name)
        files[name] = path.read_bytes()
    return files


def hashes(files):
    return {name: hashlib.sha256(body).hexdigest() for name, body in sorted(files.items())}


def fingerprint(file_hashes):
    return hashlib.sha256(json.dumps(file_hashes, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def release_identity(root):
    """Read the inspected payload's declaration, including historical snapshots.

    Never compare an older snapshot to the running tool's version constants or
    execute historical code just to read release metadata.
    """
    path = Path(root) / 'scripts/toolkit_version.py'
    if not path.exists():
        return {}
    values = {}
    for node in ast.parse(path.read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in {'VERSION', 'COMPATIBILITY_VERSION'}:
                require(name not in values, 'Duplicate toolkit release declaration')
                values[name] = ast.literal_eval(node.value)
    require(isinstance(values.get('VERSION'), str) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', values['VERSION']) and
            type(values.get('COMPATIBILITY_VERSION')) is int and values['COMPATIBILITY_VERSION'] > 0,
            'Invalid toolkit release declaration')
    return dict(version=values['VERSION'], compatibility_version=values['COMPATIBILITY_VERSION'])


def describe(root=ROOT, files=None):
    root = Path(root)
    files = collect(root) if files is None else files
    file_hashes = hashes(files)
    digest = fingerprint(file_hashes)
    marker = root / SNAPSHOT
    if marker.exists():
        require(not marker.is_symlink(), 'Toolkit snapshot manifest cannot use symlinks')
        record = json.loads(marker.read_text(encoding='utf-8'))
        require(isinstance(record, dict) and type(record.get('schema_version')) is int and
                record.get('schema_version') == 1 and record.get('files') == file_hashes and
                record.get('content_sha256') == digest, 'Installed toolkit snapshot has changed or is incomplete')
        identity = release_identity(root)
        require(all(record.get(key, value) == value and type(record.get(key, value)) is type(value)
                    for key, value in identity.items()) and
                not (set(record) & {'version', 'compatibility_version'} - set(identity)),
                'Installed toolkit release metadata differs from its implementation')
        return record
    revision = None
    if (root / '.git').exists():
        result = subprocess.run(['git', '-C', str(root), 'rev-parse', '--verify', 'HEAD'],
                                capture_output=True, text=True, timeout=5, check=False, env=repository_environment())
        if result.returncode == 0:
            revision = result.stdout.strip()
    return dict(schema_version=1, content_sha256=digest, source_revision=revision,
                **release_identity(root),
                source_repository=source_repository(root), repository_sources=repository_sources(root), files=file_hashes)


def defaults():
    if os.environ.get('AGENTS_MONITOR_DATA_DIR'):
        prefix = Path(os.environ['AGENTS_MONITOR_DATA_DIR']).expanduser().absolute()
        return prefix, prefix / 'bin'
    if os.name == 'nt':
        prefix = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / 'agents-monitor'
        return prefix, prefix / 'bin'
    return Path.home() / '.local/share/agents-monitor', Path.home() / '.local/bin'


def launcher_text(snapshot):
    script = snapshot / 'scripts/agents_monitor.py'
    if os.name == 'nt':
        require(not any(c in str(sys.executable) + str(script) for c in ('"', '\n', '\r')),
                'Unsupported character in launcher paths')
        interpreter = str(sys.executable).replace('%', '%%')
        target = str(script).replace('%', '%%')
        return ('@echo off\r\nsetlocal DisableDelayedExpansion\r\n'
                'set PYTHONDONTWRITEBYTECODE=1\r\n"' + interpreter + '" "' + target + '" %*\r\n')
    return ('#!/bin/sh\n# Managed by agents-monitor install.\n'
            'export PYTHONDONTWRITEBYTECODE=1\nexec ' + shlex.quote(sys.executable) + ' ' +
            shlex.quote(str(script)) + ' "$@"\n')


def install(prefix=None, bin_dir=None, dry_run=False, source=ROOT, *, update_repository=None, expected_record=None):
    default_prefix, default_bin = defaults()
    prefix = destination(prefix if prefix is not None else default_prefix)
    bin_dir = destination(bin_dir if bin_dir is not None else default_bin)
    source = Path(source).resolve()
    require(not prefix.is_relative_to(source) and not bin_dir.is_relative_to(source),
            'Install outside the source toolkit checkout')
    for path in (prefix, bin_dir):
        require(not path.exists() or path.is_dir(), 'Installation destination must be a directory: ' + str(path))
    payload = collect(source)
    description = describe(source, payload)
    version = description['content_sha256']
    versions = destination(prefix / 'versions')
    snapshot = destination(versions / version)
    marker = destination(prefix / INSTALLATION)
    launcher = destination(bin_dir / ('agents-monitor.cmd' if os.name == 'nt' else 'agents-monitor'))
    content = launcher_text(snapshot).encode('utf-8')
    old_record = marker.read_bytes() if marker.exists() else None
    old_launcher = launcher.read_bytes() if launcher.exists() else None
    require(expected_record is None or old_record == expected_record,
            'Installation changed during self-update; retry without overwriting concurrent changes')
    previous_repository = None
    if old_record is not None:
        record = json.loads(old_record)
        previous_repository = record.get('update_repository')
        require(isinstance(record, dict) and record.get('schema_version') == 1 and record.get('launcher') == str(launcher),
                'Existing installation does not match this launcher directory')
        require(old_launcher is None or old_launcher == content or
                hashlib.sha256(old_launcher).hexdigest() == record.get('launcher_sha256'),
                'Installed launcher was edited; preserve it and reconcile manually')
    else:
        require(old_launcher is None or old_launcher == content,
                'Refusing to replace an unrelated agents-monitor command')
    if snapshot.exists():
        require(snapshot.is_dir() and (snapshot / SNAPSHOT).is_file(), 'Existing snapshot is incomplete')
        require(describe(snapshot)['content_sha256'] == version, 'Existing snapshot differs from its version')
    result = dict(status='planned' if dry_run else 'installed', command=str(launcher), prefix=str(prefix),
                  snapshot=str(snapshot), content_sha256=version, source_revision=description['source_revision'],
                  version=description.get('version'), compatibility_version=description.get('compatibility_version'),
                  path_directory=str(bin_dir), python=sys.executable,
                  monitor_started=False, model_calls=0)
    if dry_run:
        return result
    versions.mkdir(parents=True, exist_ok=True)
    bin_dir.mkdir(parents=True, exist_ok=True)
    if not snapshot.exists():
        staging = Path(tempfile.mkdtemp(prefix='.snapshot-', dir=versions))
        try:
            for relative, body in payload.items():
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(body)
            (staging / SNAPSHOT).write_text(json.dumps(description, indent=2) + '\n', encoding='utf-8')
            staging.rename(snapshot)
        finally:
            if staging.exists():
                shutil.rmtree(staging)
    record = dict(schema_version=1, launcher=str(launcher), launcher_sha256=hashlib.sha256(content).hexdigest(),
                  content_sha256=version, update_repository=update_repository or previous_repository or description.get('source_repository', DEFAULT_REPOSITORY))
    try:
        replace_file(launcher, content, old_launcher, executable=os.name != 'nt')
        replace_file(marker, (json.dumps(record, indent=2) + '\n').encode(), old_record)
    except (OSError, ValueError):
        # Self-update has a known original installation. Roll back only our own
        # launcher when its marker is still original; never clobber a rival writer.
        if expected_record is not None and old_launcher is not None:
            try:
                if marker.read_bytes() == old_record and launcher.read_bytes() == content:
                    replace_file(launcher, old_launcher, content, executable=os.name != 'nt')
            except (OSError, ValueError):
                raise ValueError('Self-update activation needs reconciliation; inspect retained installation recovery files') from None
        raise
    return result
