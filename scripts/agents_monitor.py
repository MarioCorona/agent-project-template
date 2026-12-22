#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Initialize consuming projects with a shared, versioned toolkit and no model calls."""

import argparse
import json
from pathlib import Path
import runpy
import sys

import initialize_project as bootstrap
import project_languages as languages
from toolkit_distribution import ROOT, describe, replace_file, require

PROJECT_RECORD = '.agents-monitor.json'


def save_answers(root, answers, existing, previous):
    bootstrap.save_gitignore(root)
    root.mkdir(parents=True, exist_ok=True)
    path = bootstrap.safe_path(root, 'PROJECT_CONFIG.md')
    content = bootstrap.configuration_text(answers, existing).encode('utf-8')
    replace_file(path, content, previous)
    return content


def project_record(root, toolkit):
    path = bootstrap.safe_path(root, PROJECT_RECORD)
    previous = path.read_bytes() if path.exists() else None
    if previous is not None:
        record = bootstrap.load_json(previous.decode('utf-8'))
        require(isinstance(record, dict) and record.get('schema_version') == 1 and
                isinstance(record.get('toolkit'), dict), 'Invalid existing project toolkit record; preserve and reconcile it')
        require(record['toolkit'].get('content_sha256') == toolkit['content_sha256'],
                'This project is pinned to another toolkit snapshot. Use that snapshot; project upgrades are not automatic.')
    return path, previous


def initialize(target, answers_file=None, interactive=False, dry_run=False, language_choices=None):
    target = target.expanduser()
    require(not target.is_symlink(), 'Target must not be a symlink')
    root = target.absolute().resolve()
    require(not root.is_relative_to(ROOT), 'Do not initialize the toolkit itself as a consuming project')
    toolkit_markers = ('scripts/initialize_project.py', 'templates/AGENTS.md',
                       'agents/README.md', 'src/guardian/controller.py')
    require(not any(all((parent / name).is_file() for name in toolkit_markers)
                    for parent in (root, *root.parents)),
            'Do not initialize a toolkit checkout or snapshot as a consuming project')
    require(not root.exists() or root.is_dir(), 'Target must be a directory')
    answers, existing = bootstrap.read_configuration(root)
    config_path = bootstrap.safe_path(root, 'PROJECT_CONFIG.md')
    previous_config = config_path.read_bytes() if config_path.exists() else None
    bootstrap.validate_answers(answers)
    description = describe()
    toolkit = {key: description[key] for key in ('content_sha256', 'source_revision')}
    record_path, previous_record = project_record(root, toolkit)
    if answers_file is not None:
        patch = bootstrap.load_json(answers_file.read_text(encoding='utf-8'))
        bootstrap.validate_answers(patch)
        answers = bootstrap.merge_answers(answers, patch)
    if language_choices:
        bootstrap.validate_answers(language_choices)
        answers = bootstrap.merge_answers(answers, language_choices)
    missing = bootstrap.missing_answers(answers)
    defaults = languages.installation_defaults(ROOT)
    def questions(keys):
        return [dict(key=key, question=bootstrap.QUESTIONS[key],
                     **({'default': defaults[key]} if key in languages.KEYS else {})) for key in keys]
    if interactive and missing:
        print('English is the default. Choose chat and documentation languages independently.\n'
              'Enter prose answers in the selected documentation language.\n'
              'Only missing decisions are requested. EOF or Ctrl-C saves valid answers for later.\n'
              'List/object fields use JSON. No model, monitor or project check is started.', file=sys.stderr)
        try:
            while missing:
                key = missing[0]
                suffix = ' [default: ' + defaults[key] + ']' if key in languages.KEYS else ''
                print(key + ': ' + bootstrap.QUESTIONS[key] + suffix, file=sys.stderr)
                if key in bootstrap.LIST_FIELDS:
                    print('Enter a JSON array (for example [] or ["codex"]).', file=sys.stderr)
                elif key == 'runtime_settings':
                    print('Enter a JSON object keyed by provider and role, with model/effort settings.', file=sys.stderr)
                value = input().strip()
                if key in languages.KEYS:
                    value = value or defaults[key]
                try:
                    patch = {key: bootstrap.load_json(value) if key in bootstrap.LIST_FIELDS or key == 'runtime_settings' else value}
                    bootstrap.validate_answers(patch)
                    candidate = bootstrap.merge_answers(answers, patch)
                    pending = bootstrap.missing_answers(candidate)
                    require(key not in pending, 'This answer is still incomplete')
                    answers, missing = candidate, pending
                    if not dry_run:
                        previous_config = save_answers(root, answers, existing, previous_config)
                except ValueError as error:
                    print(str(error), file=sys.stderr)
        except (EOFError, KeyboardInterrupt):
            if not dry_run and answers:
                save_answers(root, answers, existing, previous_config)
            return dict(status='needs_answers', interrupted=True, questions=questions(bootstrap.missing_answers(answers)),
                target=str(root), model_calls=0, monitor_started=False)
    if missing:
        if not dry_run and answers_file is not None:
            save_answers(root, answers, existing, previous_config)
        return dict(status='needs_answers', target=str(root), answers=answers,
                    questions=questions(missing),
                    model_calls=0, monitor_started=False)
    # Preflight every destination before saving complete configuration or generating files.
    preview = bootstrap.apply_project(root, answers, dry_run=True)
    config_content = bootstrap.configuration_text(answers, existing).encode('utf-8')
    configuration = dict(path='PROJECT_CONFIG.md', action='unchanged' if config_content == previous_config else
                         'create' if previous_config is None else 'update')
    if interactive:
        print('Initialization plan:', file=sys.stderr)
        print('  ' + configuration['action'] + ' PROJECT_CONFIG.md', file=sys.stderr)
        for item in preview['files']:
            print('  ' + item['action'] + ' ' + item['path'], file=sys.stderr)
    if dry_run:
        return dict(preview, target=str(root), toolkit=toolkit, configuration=configuration,
                    project_record=PROJECT_RECORD, model_calls=0, monitor_started=False)
    save_answers(root, answers, existing, previous_config)
    result = bootstrap.apply_project(root, answers)
    record = dict(schema_version=1, toolkit=toolkit, status=result['status'])
    content = (json.dumps(record, indent=2) + '\n').encode()
    if content != previous_record:
        replace_file(record_path, content, previous_record)
    return dict(result, target=str(root), toolkit=toolkit, configuration=configuration,
                project_record=PROJECT_RECORD, model_calls=0, monitor_started=False,
                next_action='Reconcile preserved files.' if result['status'] == 'needs_reconciliation' else
                'Read PROJECT_CONFIG.md and AGENTS.md with your agent. Monitor configuration is a separate opt-in step.')


def main():
    argv = sys.argv[1:]
    if argv and argv[0] == 'guardian':
        sys.argv = [str(ROOT / 'scripts/guardian.py'), *argv[1:]]
        runpy.run_path(sys.argv[0], run_name='__main__')
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='store_true', help='Show the exact toolkit content version')
    sub = parser.add_subparsers(dest='command')
    command = sub.add_parser('init', help='Inspect, collect missing answers, preview and initialize a project')
    command.add_argument('target', nargs='?', type=Path, default=Path.cwd())
    command.add_argument('--answers', type=Path, help='Confirmed configuration as JSON; prose uses the selected documentation language')
    command.add_argument('--dry-run', action='store_true', help='Preview without saving answers or creating files')
    command.add_argument('--chat-language', help='Explicit project chat language; overrides the saved choice')
    command.add_argument('--documentation-language', help='Explicit project documentation language; overrides the saved choice')
    mode = command.add_mutually_exclusive_group()
    mode.add_argument('--interactive', action='store_true', help='Ask missing questions even when stdin is redirected')
    mode.add_argument('--non-interactive', action='store_true', help='Return missing questions as JSON; never prompt')
    sub.add_parser('guardian', help='Forward arguments to the installed guardian CLI')
    args = parser.parse_args(argv)
    try:
        require(sys.version_info >= (3, 11), 'Python 3.11 or later is required')
        if args.version:
            description = describe()
            print(json.dumps({key: description[key] for key in ('content_sha256', 'source_revision')}, indent=2))
            return 0
        if args.command != 'init':
            parser.print_help()
            return 0
        result = initialize(args.target, args.answers,
                            args.interactive or sys.stdin.isatty() and not args.non_interactive, args.dry_run,
                            {key: getattr(args, key) for key in languages.KEYS if getattr(args, key) is not None})
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2 if result['status'] in {'needs_answers', 'needs_reconciliation'} else 0
    except (OSError, ValueError) as error:
        print(json.dumps(dict(status='error', message=str(error))), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
