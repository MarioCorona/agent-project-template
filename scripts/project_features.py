# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Bounded repository survey and resumable feature intake; never execute project code."""

import json
import os
from pathlib import Path
import subprocess
import sys

try:
    from . import initialize_project as bootstrap
    from . import project_languages as languages
    from .feature_context import (ACTIVE, START, END, FIELDS, LISTS, active_feature, feature_id,
                                  parse_record, read_text, safe_path, validate_answers)
    from .toolkit_distribution import ROOT, replace_file, require, repository_environment
except ImportError:
    import initialize_project as bootstrap
    import project_languages as languages
    from feature_context import (ACTIVE, START, END, FIELDS, LISTS, active_feature, feature_id,
                                 parse_record, read_text, safe_path, validate_answers)
    from toolkit_distribution import ROOT, replace_file, require, repository_environment

SKIP = {'.git', '.hg', '.svn', '.agent-runtime', '.agents-monitor-recovery', 'node_modules',
        '.venv', 'venv', '__pycache__', 'dist', 'build', 'target', '.next', 'vendor'}
MANIFESTS = {'package.json', 'pyproject.toml', 'requirements.txt', 'Cargo.toml', 'go.mod',
             'pom.xml', 'build.gradle', 'build.gradle.kts', 'Makefile', 'CMakeLists.txt'}
QUESTIONS = {
    'title': ('What is the feature called?', 'Use a short descriptive title.', []),
    'goal': ('What should change for the user?', 'Describe the problem and desired observable behavior.', []),
    'acceptance_criteria': ('What observable results will demonstrate success?',
                          'Separate criteria with semicolons. These are draft inputs, not approved requirements.', []),
    'scope': ('How broadly should this feature change the project?', 'State inclusions and exclusions.',
              [('Smallest change that meets the criteria', 'Limit changes to the accepted feature scope.'),
               ('Keep the first delivery separate from later enhancements', 'Plan a minimal first delivery; record later enhancements separately.')]),
    'compatibility': ('Which compatibility constraints apply?', 'Record exceptions explicitly; nothing runs yet.',
                      [('Preserve existing interfaces and stored data', 'Preserve existing public interfaces and stored data.'),
                       ('I need to describe compatibility changes', None)]),
    'constraints': ('What additional constraints should the plan respect?', 'Separate constraints with semicolons.',
                    [('No additional constraints beyond project instructions', ['Follow existing project instructions; no additional feature constraints.'])]),
    'verification_checks': ('Which checks must pass before delivery?',
                            'Enter confirmed commands or checks separated by semicolons. Discovered commands are only suggestions.', []),
}


def questions(answers):
    result = []
    defaults = languages.installation_defaults(ROOT)
    for key in FIELDS:
        if answers.get(key) is not None:
            continue
        if key in languages.KEYS:
            result.extend(languages.questions([key], defaults))
            continue
        title, help_text, choices = QUESTIONS[key]
        options = [dict(label=label, **({'value': value} if value is not None else {'action': 'custom'}))
                   for label, value in choices]
        options.append(dict(label='Specify my own answer', action='custom'))
        if key not in {'title', 'goal'}:
            options.append(dict(label='Decide later (remains pending)', action='defer'))
        result.append(dict(key=key, question=title, help=help_text, options=options))
    return result


def ask(question):
    key = question['key']
    if key in languages.KEYS:
        return languages.ask(key, languages.installation_defaults(ROOT))
    print(question['question'] + '\n' + question['help'], file=sys.stderr)
    for number, option in enumerate(question['options'], 1):
        print(str(number) + '. ' + option['label'], file=sys.stderr)
    print('Choose a number, type your answer, or type later for an optional decision:', file=sys.stderr)
    value = input().strip()
    if value.lower() == 'later' and key not in {'title', 'goal'}:
        return None
    if value.isdecimal():
        index = int(value) - 1
        require(0 <= index < len(question['options']), 'Choose a listed number')
        option = question['options'][index]
        if option.get('action') == 'defer':
            return None
        if 'value' in option:
            return option['value']
        print('Enter your answer:', file=sys.stderr)
        value = input().strip()
    return [part.strip() for part in value.split(';') if part.strip()] if key in LISTS else value


def git(root, *arguments, optional=False):
    # No hooks, network, index refresh or configured project commands are executed.
    environment = dict(repository_environment(), GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0')
    try:
        result = subprocess.run(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', '-C', str(root), *arguments],
                                capture_output=True, env=environment, timeout=12)
    except FileNotFoundError:
        if optional:
            return None
        raise
    except subprocess.TimeoutExpired:
        raise ValueError('Repository survey timed out; project files are unchanged') from None
    if optional and result.returncode:
        return None
    require(result.returncode == 0, 'Unable to inspect Git state; preserve the repository and reconcile it')
    require(len(result.stdout) <= 4 * 1024 * 1024, 'Repository listing exceeds the survey limit')
    return result.stdout


def survey(root):
    observed = git(root, 'rev-parse', '--is-inside-work-tree', optional=True)
    has_git = observed is not None and observed.strip() == b'true'
    require(has_git or not (root / '.git').exists(), 'Project Git metadata is unavailable; reconcile it before intake')
    revision = None
    changes = []
    if has_git:
        files = git(root, 'ls-files', '--cached', '--others', '--exclude-standard', '-z').decode('utf-8', 'replace').split('\0')
        # Empty repositories have no HEAD; absence of a commit is not an error.
        head = git(root, 'rev-parse', '--verify', 'HEAD', optional=True)
        revision = head.decode().strip() if head else None
        status = git(root, '-c', 'core.fsmonitor=false', 'status', '--porcelain=v1', '-z').decode('utf-8', 'replace').split('\0')
        position = 0
        while position < len(status):
            entry = status[position]
            position += 1
            if not entry:
                continue
            if not any(part in SKIP for part in Path(entry[3:]).parts) and not entry[3:].startswith('docs/features/'):
                changes.append(dict(status=entry[:2], path=entry[3:]))
            if 'R' in entry[:2] or 'C' in entry[:2]:
                position += 1
    else:
        files = []
        visited = 0
        for folder, directories, names in os.walk(root, followlinks=False):
            visited += 1
            require(visited <= 2000, 'Repository survey exceeds 2000 directories; use Git ignore rules or a smaller project root')
            directories[:] = sorted(name for name in directories if name not in SKIP and
                                     not (Path(folder) / name).is_symlink())
            files.extend((Path(folder) / name).relative_to(root).as_posix() for name in sorted(names))
            require(len(files) <= 10000, 'Repository survey exceeds 10000 files')
    files = sorted(set(name for name in files if name and not any(part in SKIP for part in Path(name).parts)
                       and not name.startswith('docs/features/')))
    require(len(files) <= 10000, 'Repository survey exceeds 10000 files')
    manifests, instructions, tests, documentation, extensions, candidates = [], [], [], [], {}, []
    for name in files:
        relative = Path(name)
        # Git entries can refer to symlinks or deleted files. Never follow them.
        try:
            path = safe_path(root, name)
        except ValueError:
            continue
        if not path.is_file():
            continue
        if relative.name in {'AGENTS.md', 'CLAUDE.md', 'PROJECT_CONFIG.md'}:
            instructions.append(name)
        if relative.name in MANIFESTS or relative.suffix in {'.sln', '.csproj'}:
            manifests.append(name)
        if any(part in {'test', 'tests', '__tests__'} for part in relative.parts):
            tests.append(name)
        if relative.suffix == '.md' and ('docs' in relative.parts or relative.name.lower().startswith('readme')):
            documentation.append(name)
        if relative.suffix in {'.py', '.js', '.ts', '.tsx', '.jsx', '.java', '.kt', '.rs', '.go', '.cs', '.cpp', '.c', '.rb', '.swift'}:
            extensions[relative.suffix] = extensions.get(relative.suffix, 0) + 1
        if relative.name == 'package.json' and path.stat().st_size <= 256 * 1024:
            try:
                package = json.loads(path.read_text(encoding='utf-8'))
                scripts = package.get('scripts', {}) if isinstance(package, dict) else {}
                if isinstance(scripts, dict):
                    candidates.extend(dict(source=name, script=key, command=value, confirmed=False)
                                      for key, value in scripts.items() if isinstance(value, str) and len(value) <= 4000 and
                                      key in {'test', 'lint', 'typecheck', 'check', 'verify'})
            except (ValueError, UnicodeError):
                pass
    return dict(kind='bounded_static_inventory', git=has_git, revision=revision, dirty=bool(changes),
                changes=changes[:100], changes_truncated=len(changes) > 100, file_count=len(files),
                manifests=manifests[:100], instructions=instructions[:100], test_files=tests[:100],
                documentation=documentation[:100], source_extensions=extensions,
                verification_candidates=candidates[:50], baseline='not_run',
                limitations='File names and selected package scripts only; source semantics, architecture and design impact require agent review. Lists are capped at 100 entries.')


def render(record, existing=None):
    # Escaping backticks and angle brackets keeps user strings inside a fixed JSON
    # fence and prevents data from introducing managed markers.
    data = json.dumps(record, indent=2, ensure_ascii=False).replace('`', '\\u0060').replace('<', '\\u003c').replace('>', '\\u003e')
    block = START + '\n```json\n' + data + '\n```\n' + END
    if existing is not None:
        before, rest = existing.split(START, 1)
        _, after = rest.split(END, 1)
        return before + block + after
    license_text = (ROOT / 'LICENSE').read_text(encoding='utf-8').strip()
    return ('<!--\nSPDX-FileCopyrightText: 2026 Mario Corona\nSPDX-License-Identifier: MIT\n\n' + license_text + '\n-->\n\n'
            '# Feature Plan: ' + record['id'] + '\n\nStatus: Draft intake; no design or implementation approval.\n\n' + block +
            '\n\n## Next Step\n\nReconcile recovery and existing instructions first. Read the source files and governing design documents referenced by the inventory. '
            'Ask one blocking question at a time in the saved chat language; preserve confirmed answers. '
            'Use the saved documentation language for project-authored prose. Null answers remain pending.\n\n'
            'Review the draft scope, observable acceptance criteria, compatibility constraints, affected components and verification plan with the user. '
            'Amend existing requirement IDs and reassess dependent HLD/LLDs under the project approval policy. '
            'Do not treat this intake as approved requirements or an approved implementation plan.\n\n'
            'The CLI has not read the source semantically, run a baseline, executed a check, changed application code, '
            'or granted Git, delegation, model, runtime or supervision authority.\n\n'
            '## Preparation Checklist\n\n'
            '- [ ] Reconcile existing instructions, recovery, Git state and unfinished work.\n'
            '- [ ] Read relevant source and map affected components and design references.\n'
            '- [ ] Resolve scope, acceptance criteria, compatibility and constraints.\n'
            '- [ ] Agree on verification and record an authorized baseline with actual evidence.\n'
            '- [ ] Reassess requirements and downstream HLD/LLDs under project approval policy.\n'
            '- [ ] Save review evidence and the next concrete authorized action.\n\n'
            '## Review Notes and Handoff\n\nPending: affected source paths and design references, baseline evidence, scope review, approvals and the next concrete action. '
            'Keep these notes current in the selected documentation language; they are preserved on resume and refresh.\n')


def feature(root, identifier=None, answers_file=None, interactive=False, dry_run=False, refresh=False):
    root = Path(root).absolute()
    require(root.is_dir(), 'An existing project directory is required')
    safe_path(root, '.gitignore')
    active = active_feature(root)
    identifier = feature_id(identifier or (active['id'] if active else 'feature-001'))
    relative = 'docs/features/' + identifier + '.md'
    path = safe_path(root, relative)
    previous = path.read_bytes() if path.exists() else None
    require(previous is None or len(previous) <= 2 * 1024 * 1024, 'Feature plan exceeds 2 MiB')
    existing = previous.decode('utf-8') if previous is not None else None
    record = parse_record(existing, identifier) if existing is not None else dict(
        schema_version=1, id=identifier, answers={}, inventory=survey(root))
    if refresh and previous is not None:
        record['inventory'] = survey(root)
    answers = record['answers']
    patch = bootstrap.load_json(read_text(answers_file)) if answers_file else {}
    validate_answers(patch)
    saved, _ = bootstrap.read_configuration(root)
    for key in languages.KEYS:
        if saved.get(key) is not None:
            value = languages.validate_language(saved[key])
            require(key not in patch or patch[key] == value, 'Change project languages in PROJECT_CONFIG.md, not through feature intake')
            answers[key] = value
    answers.update(patch)
    validate_answers(answers)
    pointer = safe_path(root, ACTIVE)
    previous_pointer = pointer.read_bytes() if pointer.exists() else None
    # Validate all destinations before the first write, including ignore changes.
    bootstrap.plan_gitignore(root, [relative])

    def save():
        nonlocal previous, existing, previous_pointer
        if dry_run:
            return
        content = render(record, existing).encode('utf-8')
        require(len(content) <= 2 * 1024 * 1024, 'Feature plan exceeds 2 MiB; reduce inputs before saving')
        bootstrap.save_gitignore(root, [relative])
        path.parent.mkdir(parents=True, exist_ok=True)
        if content != previous:
            replace_file(path, content, previous)
            previous, existing = content, content.decode('utf-8')
        pointer.parent.mkdir(parents=True, exist_ok=True)
        content = (json.dumps(dict(schema_version=1, id=identifier), indent=2) + '\n').encode()
        if content != previous_pointer:
            replace_file(pointer, content, previous_pointer)
            previous_pointer = content

    interrupted = False
    if interactive:
        print('Feature intake: existing project instructions and code are preserved.\n'
              'One question at a time; optional decisions may be deferred. EOF/Ctrl-C saves progress.\n'
              'Enter prose in the selected documentation language. No model, check or watcher is started.', file=sys.stderr)
        try:
            for question in questions(answers):
                while True:
                    try:
                        value = ask(question)
                        validate_answers({question['key']: value})
                        answers[question['key']] = value
                    except ValueError as error:
                        print(str(error), file=sys.stderr)
                        continue
                    save()
                    break
        except (EOFError, KeyboardInterrupt):
            interrupted = True
    save()
    pending = questions(answers)
    result = dict(status='needs_answers' if pending or interrupted else 'planned' if dry_run else 'draft',
                target=str(root), feature_id=identifier, document=relative, answers=answers,
                inventory=record['inventory'], questions=pending, interrupted=interrupted, dry_run=dry_run,
                saved=not dry_run, model_calls=0, checks_run=0, monitor_started=False, project_pin='unchanged',
                next_action=('Ask the next unanswered feature question; deferred answers grant no approval.' if pending else
                             'Review source and governing designs, confirm scope and verification, then follow existing approval policy.'),
                resume='agents-monitor feature . --id ' + identifier,
                start='agents-monitor start codex --target . (or start claude); reads the active feature without changing its project pin')
    if record.get('implementation') is not None:
        try:
            from .feature_plan_context import assess
        except ImportError:
            from feature_plan_context import assess
        result['progress'] = assess(root, record)
        result['next_action'] = result['progress']['next_action']
    return result
