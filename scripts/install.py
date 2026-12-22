#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Install one independent toolkit snapshot and a user-local agents-monitor command."""

import argparse
import json
import os
import subprocess
import sys

from toolkit_distribution import bootstrap_command, defaults, destination, install, replace_file, repository_sources, source_repository, RELEASE_REF
import project_languages as languages


def main():
    sources = repository_sources()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', help='Snapshot storage; defaults to user-local application data')
    parser.add_argument('--bin-dir', help='Launcher directory; no shell profile or PATH changes are made')
    parser.add_argument('--dry-run', action='store_true', help='Show installation paths without writing')
    parser.add_argument('--print-command', action='store_true', help='Print a standalone command that downloads and installs on another machine')
    origin = parser.add_mutually_exclusive_group()
    origin.add_argument('--repository', help='Bootstrap-only explicit Git URL; defaults to the recognized source host')
    origin.add_argument('--host', choices=tuple(sources), help='Bootstrap-only host override; private hosts require explicit source configuration')
    parser.add_argument('--ref', help='Bootstrap-only branch or tag; defaults to the stable release ref')
    parser.add_argument('--shell', choices=('posix', 'powershell', 'cmd'), help='Bootstrap-only target shell; defaults to PowerShell on Windows or POSIX elsewhere')
    parser.add_argument('--chat-language', help='Default chat language for new projects; independent of documentation')
    parser.add_argument('--documentation-language', help='Default documentation language for new projects')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--interactive', action='store_true', help='Ask missing language choices even with redirected stdin')
    mode.add_argument('--non-interactive', action='store_true', help='Return missing language questions as JSON without prompting')
    args = parser.parse_args()
    try:
        if sys.version_info < (3, 11):
            raise ValueError('Python 3.11 or later is required')
        if args.print_command:
            repository = args.repository if args.repository is not None else sources[args.host] if args.host else source_repository()
            print(bootstrap_command(repository,
                args.ref if args.ref is not None else RELEASE_REF, args.prefix, args.bin_dir, args.dry_run,
                args.shell or ('powershell' if os.name == 'nt' else 'posix'),
                args.chat_language, args.documentation_language, args.non_interactive))
            return 0
        if any(value is not None for value in (args.repository, args.ref, args.shell, args.host)):
            raise ValueError('--repository, --ref, --shell and --host require --print-command')
        plan = install(args.prefix, args.bin_dir, dry_run=True)
        prefix = destination(args.prefix if args.prefix is not None else defaults()[0])
        choices, previous = languages.read_preferences(prefix)
        for key in languages.KEYS:
            value = getattr(args, key)
            if value is not None:
                choices[key] = languages.validate_language(value)
        def save(values):
            nonlocal previous
            if args.dry_run:
                return
            prefix.mkdir(parents=True, exist_ok=True)
            content = (json.dumps(dict(schema_version=1, **values), indent=2) + '\n').encode()
            replace_file(prefix / languages.PREFERENCES, content, previous)
            previous = content
        if (args.interactive or sys.stdin.isatty() and not args.non_interactive and not args.dry_run) and any(key not in choices for key in languages.KEYS):
            try:
                languages.prompt(choices, save=save)
            except (EOFError, KeyboardInterrupt):
                if choices:
                    save(choices)
                print(json.dumps(dict(status='needs_answers', interrupted=True,
                    questions=languages.questions([key for key in languages.KEYS if key not in choices]),
                    language_preferences=choices, model_calls=0, monitor_started=False)), flush=True)
                return 2
        missing = [key for key in languages.KEYS if key not in choices]
        if missing and not args.dry_run:
            print(json.dumps(dict(status='needs_answers', questions=languages.questions(missing),
                language_preferences=choices, model_calls=0, monitor_started=False), indent=2))
            return 2
        result = plan if args.dry_run else install(args.prefix, args.bin_dir)
        if not args.dry_run:
            save(choices)
        result.update(language_preferences=choices, language_questions=languages.questions(missing),
                      preferences_file=str(prefix / languages.PREFERENCES))
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(json.dumps(dict(status='error', message=str(error))), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
