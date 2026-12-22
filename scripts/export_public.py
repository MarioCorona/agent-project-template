#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Prepare and publish a deterministic, privacy-filtered copy of Git history."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(root, *args, data=None, check=True):
    return subprocess.run(['git', *args], cwd=root, input=data, capture_output=True, check=check)


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True) + '\n').encode()


def policy(root):
    path = root / '.gitea/public-export.json'
    require(not path.is_symlink() and not path.parent.is_symlink(), 'Private export policy cannot use symlinks')
    raw = path.read_bytes()
    config = json.loads(raw)
    require(isinstance(config, dict) and set(config) == {'destination', 'branches', 'exclude_paths', 'replacements', 'forbidden_markers'}, 'Invalid private publication policy')
    destination = config['destination']
    require(isinstance(destination, str) and destination and not destination.startswith('-') and
            not any(c in destination for c in '\n\r\0'), 'Invalid publication destination')
    for key in ('branches', 'exclude_paths', 'forbidden_markers'):
        values = config[key]
        require(isinstance(values, list) and values and all(isinstance(value, str) and value for value in values) and
                len(values) == len(set(values)), 'Invalid publication ' + key)
    for branch in config['branches']:
        require(git(root, 'check-ref-format', 'refs/heads/' + branch, check=False).returncode == 0, 'Invalid published branch')
    require('.gitea' in config['exclude_paths'] and '.agent-runtime' in config['exclude_paths'], 'Private configuration and runtime paths must be excluded')
    for name in config['exclude_paths']:
        require(not name.startswith('/') and not any(part in {'', '.', '..'} for part in name.split('/')), 'Invalid excluded path')
    replacements = config['replacements']
    require(isinstance(replacements, list) and all(isinstance(pair, list) and len(pair) == 2 and
            all(isinstance(item, str) for item in pair) and pair[0] for pair in replacements), 'Invalid publication replacements')
    return config, hashlib.sha256(raw).hexdigest()


def source_refs(root, config):
    return {'refs/heads/' + branch: git(root, 'rev-parse', '--verify', 'refs/heads/' + branch).stdout.decode().strip()
            for branch in config['branches']}


def public_refs(root, destination, allowed):
    lines = git(root, 'ls-remote', '--refs', destination).stdout.decode().splitlines()
    refs = {line.split('\t', 1)[1]: line.split('\t', 1)[0] for line in lines}
    require(set(refs) <= set(allowed), 'Destination has unreviewed branches, tags or other refs; review before publishing')
    return refs


def forbidden(data, config):
    lowered = data.lower()
    return any(marker.encode().lower() in lowered for marker in config['forbidden_markers'])


def excluded(path, config):
    return any(path == name.encode() or path.startswith(name.encode() + b'/') for name in config['exclude_paths'])


def audit(repository, config, expected):
    actual = dict(line.split(' ', 1) for line in git(repository, 'for-each-ref', '--format=%(refname) %(objectname)').stdout.decode().splitlines())
    require(actual == expected, 'Prepared repository refs changed or contain unreviewed refs')
    primary = 'refs/heads/main' if 'refs/heads/main' in expected else next(iter(expected))
    require(git(repository, 'symbolic-ref', 'HEAD').stdout.decode().strip() == primary,
            'Prepared repository default branch changed')
    objects = git(repository, 'cat-file', '--batch-all-objects', '--batch-check=%(objectname) %(objecttype)').stdout.decode().splitlines()
    counts = {'commits': 0, 'trees': 0, 'blobs': 0}
    for entry in set(objects):
        oid, kind = entry.split(' ', 1)
        require(kind in {'commit', 'tree', 'blob'}, 'Unexpected object in public history')
        body = git(repository, 'cat-file', kind, oid).stdout
        require(not forbidden(body, config), 'Forbidden private marker remains in public objects')
        counts[kind + 's'] += 1
    for oid in git(repository, 'rev-list', *expected).stdout.decode().splitlines():
        names = git(repository, 'ls-tree', '-r', '-z', '--name-only', oid).stdout.split(b'\0')
        require(not any(excluded(name, config) or forbidden(name, config) for name in names if name),
                'Excluded path remains in public history')
    git(repository, 'fsck', '--no-reflogs', '--connectivity-only')
    return counts


def prepare(root, output):
    config, digest = policy(root)
    require(not git(root, 'status', '--porcelain').stdout, 'Commit source changes before preparing an export')
    refs = source_refs(root, config)
    before = public_refs(root, config['destination'], refs)
    require(not output.exists() and not output.is_symlink(), 'Publication output must be a new directory')
    require(not output.is_relative_to(root) or output.is_relative_to(root / '.agent-runtime'),
            'Keep publication artifacts outside tracked source paths')
    output.mkdir(parents=True, mode=0o700)
    original = output / 'previous-public.git'
    git(output, 'init', '--bare', str(original))
    if before:
        git(original, 'fetch', '--no-tags', config['destination'], *[ref + ':' + ref for ref in before])
        original_refs = dict(line.split(' ', 1) for line in git(original, 'for-each-ref', '--format=%(refname) %(objectname)').stdout.decode().splitlines())
        require(original_refs == before, 'Destination changed while capturing its backup; prepare again')
        git(original, 'bundle', 'create', str(output / 'before-public.bundle'), '--all')
    git(root, 'bundle', 'create', str(output / 'source.bundle'), *refs)
    repository = output / 'public.git'
    git(output, 'init', '--bare', str(repository))
    mappings, blob_cache, tree_cache = {}, {}, {}
    patterns = [(re.compile(re.escape(old.encode()), re.I), new.encode())
                for old, new in sorted(config['replacements'], key=lambda pair: len(pair[0]), reverse=True)]

    def scrub(body):
        result = body
        for pattern, replacement in patterns:
            result = pattern.sub(lambda match: replacement, result)
        require(not forbidden(result, config), 'A private marker has no safe replacement')
        return result

    def blob(oid):
        if oid not in blob_cache:
            body = git(root, 'cat-file', 'blob', oid).stdout
            filtered = scrub(body)
            if filtered != body:
                body.decode('utf-8')  # Never silently corrupt a binary artifact.
            blob_cache[oid] = git(repository, 'hash-object', '-t', 'blob', '-w', '--stdin', data=filtered).stdout.decode().strip()
        return blob_cache[oid]

    def tree(oid, prefix=b''):
        key = (oid, prefix)
        if key not in tree_cache:
            entries = []
            for item in git(root, 'ls-tree', '-z', oid).stdout.split(b'\0'):
                if not item:
                    continue
                header, name = item.split(b'\t', 1)
                mode, kind, child = header.split(b' ')
                path = prefix + name
                if excluded(path, config):
                    continue
                require(not forbidden(path, config), 'A retained filename contains a private marker')
                child = child.decode()
                target = tree(child, path + b'/') if kind == b'tree' else blob(child) if kind == b'blob' else child
                entries.append(b' '.join((mode, kind, target.encode())) + b'\t' + name + b'\0')
            tree_cache[key] = git(repository, 'mktree', '-z', data=b''.join(entries)).stdout.decode().strip()
        return tree_cache[key]

    commits = git(root, 'rev-list', '--reverse', '--topo-order', *refs).stdout.decode().splitlines()
    for oid in commits:
        raw = git(root, 'cat-file', 'commit', oid).stdout
        headers, message = raw.split(b'\n\n', 1)
        new_headers = []
        for line in headers.split(b'\n'):
            if line.startswith(b'tree '):
                line = b'tree ' + tree(line[5:].decode()).encode()
            elif line.startswith(b'parent '):
                line = b'parent ' + mappings[line[7:].decode()].encode()
            new_headers.append(line)
        filtered = b'\n'.join(new_headers) + b'\n\n' + scrub(message)
        require(not forbidden(filtered, config), 'Private marker in commit identity or metadata requires review')
        require(filtered == raw or not any(line.startswith((b'gpgsig ', b'mergetag ')) for line in headers.split(b'\n')),
                'A signed commit requires separate handling before rewriting')
        mappings[oid] = git(repository, 'hash-object', '-t', 'commit', '-w', '--stdin', data=filtered).stdout.decode().strip()
    public = {ref: mappings[oid] for ref, oid in refs.items()}
    git(repository, 'update-ref', '--stdin', data=(''.join(f'update {ref} {oid}\n' for ref, oid in public.items())).encode())
    git(repository, 'symbolic-ref', 'HEAD', 'refs/heads/main' if 'refs/heads/main' in public else next(iter(public)))
    counts = audit(repository, config, public)
    git(repository, 'bundle', 'create', str(output / 'public.bundle'), '--all')
    manifest = dict(schema_version=1, phase='prepared', policy_sha256=digest, source_refs=refs,
                    previous_public_refs=before, public_refs=public, counts=counts, mapping=mappings)
    (output / 'manifest.json').write_bytes(encoded(manifest))
    return dict(status='prepared', output=str(output), public_refs=public, scanned=counts,
                private_source_refs_unchanged=source_refs(root, config) == refs)


def publish(root, output):
    config, digest = policy(root)
    manifest_path = output / 'manifest.json'
    require(not output.is_symlink() and not manifest_path.is_symlink(), 'Prepared publication cannot use symlinks')
    manifest = json.loads(manifest_path.read_bytes())
    require(manifest.get('schema_version') == 1 and manifest.get('phase') == 'prepared', 'Expected an unpublished prepared export')
    require(manifest['policy_sha256'] == digest, 'Publication policy changed; prepare a new export')
    require(source_refs(root, config) == manifest['source_refs'], 'Source refs changed; prepare a new export')
    repository = output / 'public.git'
    require(not repository.is_symlink(), 'Prepared Git repository cannot use a symlink')
    counts = audit(repository, config, manifest['public_refs'])
    require(public_refs(root, config['destination'], manifest['source_refs']) == manifest['previous_public_refs'],
            'Destination refs changed; preserve concurrent work and prepare again')
    leases = ['--force-with-lease=' + ref + ':' + manifest['previous_public_refs'].get(ref, '') for ref in manifest['public_refs']]
    git(repository, 'push', '--atomic', *leases, config['destination'],
        *[oid + ':' + ref for ref, oid in manifest['public_refs'].items()])
    observed = public_refs(root, config['destination'], manifest['source_refs'])
    require(observed == manifest['public_refs'], 'Public ref verification failed; inspect both destinations before retrying')
    require(source_refs(root, config) == manifest['source_refs'], 'Source refs changed during publication; inspect before continuing')
    manifest.update(phase='published_verified', scanned=counts)
    manifest_path.write_bytes(encoded(manifest))
    return dict(status='published_verified', output=str(output), public_refs=observed, scanned=counts,
                private_source_refs_unchanged=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--output', type=Path, help='New private directory for a prepared export and backups')
    mode.add_argument('--prepared', type=Path, help='Previously reviewed publication directory')
    parser.add_argument('--publish', action='store_true', help='Publish only a previously prepared and revalidated export')
    args = parser.parse_args()
    try:
        require(args.publish == bool(args.prepared), 'Use --prepared together with --publish, or --output to prepare')
        output = (args.prepared or args.output).expanduser().absolute()
        result = publish(ROOT, output) if args.publish else prepare(ROOT, output)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(json.dumps(dict(status='error', message=str(error))), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
