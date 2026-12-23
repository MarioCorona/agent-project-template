#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Inspect, configure, and initialize projects without overwriting existing work."""

import argparse
import json
from pathlib import Path
import re
import sys

try:
    from .validate_adapters import ROLES, validate
    from . import project_languages as languages
    from .toolkit_distribution import replace_file
    from .project_configuration import START, END, load_json, unique_object, managed_answers
except ImportError:
    from validate_adapters import ROLES, validate
    import project_languages as languages
    from toolkit_distribution import replace_file
    from project_configuration import START, END, load_json, unique_object, managed_answers

REPOSITORY = Path(__file__).resolve().parents[1]
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, 'reconfigure'):  # Windows consoles cannot encode every path character seen in reports.
        stream.reconfigure(errors='backslashreplace')
QUESTIONS = {
    **languages.QUESTIONS,
    'name': 'What is the project name?',
    'purpose': 'What is the project purpose?',
    'scope': 'What is the initial scope?',
    'project_type': 'What kind of project is this?',
    'technologies': 'Which technologies are selected, or explicitly not applicable?',
    'deferred_technologies': 'Which technology decisions are intentionally deferred, or None?',
    'hld_approval': 'Who approves the HLD: user or agents?',
    'hld_criteria': 'Under which criteria may agents approve the HLD?',
    'lld_approval': 'Who approves LLDs: user or agents?',
    'lld_criteria': 'Under which criteria may agents approve LLDs?',
    'verification_checks': 'Which commands or manual checks are required before completion?',
    'branch_policy': 'What branch policy applies?',
    'commit_policy': 'When may the coordinator commit?',
    'push_policy': 'When may the coordinator push?',
    'native_tools': 'Which native tools will be used: codex, claude, both, or an empty list for manual handoffs?',
    'runtime_profile': 'Should native agents inherit parent settings or use explicit per-role settings?',
    'runtime_settings': 'What model and effort should each selected provider use for each role?',
    'delegation_scope': 'What delegation is authorized?',
    'cost_policy': 'What cost limits and runtime escalation authority apply?',
    'supervision_startup': 'After session initialization, would you like to start the monitor and guardian workflow?',
    'guardian_routing': 'Which runtime profile catalog, task routes, and escalation limits are authorized for the optional guardian?',
    'guardian_monitor': 'Which shared quota/context thresholds and checkpoint reserves are authorized for the optional monitor?',
    'guardian_compaction': 'Which per-role occupied-context thresholds and bounded compaction handoff policy are authorized?',
}
LIST_FIELDS = {'verification_checks', 'native_tools'}
CONDITIONAL = {'hld_criteria', 'lld_criteria', 'runtime_profile', 'runtime_settings', 'delegation_scope', 'cost_policy', 'supervision_startup', 'guardian_routing', 'guardian_monitor', 'guardian_compaction'}
PENDING = {'pending', 'not configured', 'pending initialization'}
BASIC_FIELDS = (*languages.KEYS, 'name', 'purpose', 'native_tools')
DEFERABLE = set(QUESTIONS) - set(BASIC_FIELDS)


def fail(message):
    raise ValueError(message)


def safe_path(root, relative):
    """Reject symlinked destinations, including directory ancestors."""
    current = root
    for part in Path(relative).parts:
        if part in ('..', '/'):
            fail(f'Invalid relative path: {relative}')
        current = current / part
        if current.is_symlink():
            fail(f'Refusing symlinked destination: {current}')
    return current


def read_configuration(root):
    path = safe_path(root, 'PROJECT_CONFIG.md')
    if not path.exists():
        return {}, ''
    text = path.read_text(encoding='utf-8')
    if START not in text and END not in text:
        # Import only unambiguous legacy fields. Other notes stay untouched.
        labels = {'Name': 'name', 'Purpose': 'purpose', 'Initial scope': 'scope',
                  'Chat language': 'chat_language', 'Documentation language': 'documentation_language',
                  'Project type': 'project_type', 'Selected technologies': 'technologies',
                  'Technology decisions intentionally left open': 'deferred_technologies',
                  'Branch policy': 'branch_policy', 'Commit policy': 'commit_policy', 'Push policy': 'push_policy'}
        answers = {}
        for line in text.splitlines():
            match = re.fullmatch(r'- ([^:]+): (.+)', line)
            if match and match[1] in labels and match[2].strip().lower() not in PENDING:
                key = labels[match[1]]
                if key in answers:
                    fail(f'Duplicate legacy configuration field: {key}')
                answers[key] = match[2].strip()
        return answers, text
    return managed_answers(text), text


def validate_answers(answers):
    if not isinstance(answers, dict):
        fail('Answers must be a JSON object')
    unknown = set(answers) - set(QUESTIONS) - {'deferred_decisions'}
    if unknown:
        fail(f'Unknown answer keys: {sorted(unknown)}')
    for key, value in answers.items():
        if value is None:
            continue
        if key == 'deferred_decisions':
            if (not isinstance(value, list) or any(not isinstance(item, str) for item in value)
                    or len(set(value)) != len(value) or set(value) - DEFERABLE):
                fail('deferred_decisions must list unique optional decision keys; basic choices cannot be deferred')
            if any(answers.get(item) is not None for item in value):
                fail('Deferred decisions must have null or missing answers, not a saved policy')
        elif key in languages.KEYS:
            languages.validate_language(value)
        elif key in LIST_FIELDS:
            if not isinstance(value, list) or any(not isinstance(v, str) or not v.strip() for v in value):
                fail(f'{key} must be a list of nonempty strings')
            if key == 'native_tools' and (len(set(value)) != len(value) or set(value) - {'codex', 'claude'}):
                fail('native_tools accepts unique codex and/or claude values, or []')
        elif key == 'guardian_routing':
            if str(REPOSITORY / 'src') not in sys.path:
                sys.path.insert(0, str(REPOSITORY / 'src'))
            from guardian.routing import validate_policy
            validate_policy(value)
        elif key == 'guardian_monitor':
            if str(REPOSITORY / 'src') not in sys.path:
                sys.path.insert(0, str(REPOSITORY / 'src'))
            from guardian.quota import validate_policy
            validate_policy(value)
        elif key == 'guardian_compaction':
            if str(REPOSITORY / 'src') not in sys.path:
                sys.path.insert(0, str(REPOSITORY / 'src'))
            from guardian.compaction import validate_policy
            validate_policy(value)
        elif key == 'runtime_settings':
            if not isinstance(value, dict):
                fail('runtime_settings must be an object')
            for provider, roles in value.items():
                if provider not in {'codex', 'claude'} or not isinstance(roles, dict) or set(roles) - ROLES:
                    fail(f'Invalid runtime provider or role: {provider}')
                for role, settings in roles.items():
                    if not isinstance(settings, dict) or set(settings) - {'model', 'effort'}:
                        fail(f'Invalid runtime fields for {provider}/{role}')
                    for setting, item in settings.items():
                        if not isinstance(item, str) or not item.strip():
                            fail(f'Invalid {setting} for {provider}/{role}')
        elif not isinstance(value, str) or not value.strip():
            fail(f'{key} must be a nonempty string or null')
        if key in {'hld_approval', 'lld_approval'} and value not in {None, 'user', 'agents'}:
            fail(f'{key} must be user or agents')
        if key == 'runtime_profile' and value not in {None, 'inherit', 'explicit', 'manual'}:
            fail('runtime_profile must be inherit, explicit, or manual')
        if key == 'supervision_startup' and value not in {None, 'ask', 'enabled', 'disabled', 'later'}:
            fail('supervision_startup must be ask, enabled, disabled, later, or null')


def missing_answers(answers, include_deferred=False):
    validate_answers(answers)
    missing = []
    for key in QUESTIONS:
        if key in CONDITIONAL:
            continue
        value = answers.get(key)
        if value is None or (isinstance(value, str) and value.lower() in PENDING) or (key == 'verification_checks' and not value):
            missing.append(key)
    for prefix in ('hld', 'lld'):
        if answers.get(prefix + '_approval') == 'agents' and not answered(answers.get(prefix + '_criteria')):
            missing.append(prefix + '_criteria')
    tools = answers.get('native_tools')
    if tools:
        for key in ('runtime_profile', 'delegation_scope', 'cost_policy'):
            if not answered(answers.get(key)):
                missing.append(key)
        if answers.get('runtime_profile') == 'manual':
            fail('Native tools require inherit or explicit runtime_profile')
        if answers.get('runtime_profile') == 'explicit':
            settings = answers.get('runtime_settings') or {}
            if any(set(settings.get(provider, {})) != ROLES or any(set(item) != {'model', 'effort'} for item in settings.get(provider, {}).values()) for provider in tools):
                missing.append('runtime_settings')
    deferred = set() if include_deferred else set(answers.get('deferred_decisions') or [])
    return [key for key in missing if key not in deferred]


def answered(value):
    return isinstance(value, str) and bool(value.strip()) and value.lower() not in PENDING


def configuration_text(answers, existing):
    payload = {'schema_version': 1, 'answers': answers}
    block = START + '\n```json\n' + json.dumps(payload, indent=2, ensure_ascii=False) + '\n```\n' + END
    if START in existing:
        before, rest = existing.split(START, 1)
        _, after = rest.split(END, 1)
        return before + block + after
    # A partial configuration can be shared before apply installs the separate notice.
    # Keep its original toolkit boilerplate self-contained; existing user notes are preserved.
    if existing:
        prefix = existing
    else:
        license_text = (REPOSITORY / 'LICENSE').read_text(encoding='utf-8').strip()
        prefix = ('<!--\nSPDX-FileCopyrightText: 2026 Mario Corona\nSPDX-License-Identifier: MIT\n\n' +
                  license_text + '\n-->\n\n# Project Configuration\n\n')
    return prefix.rstrip() + '\n\n## Saved Initialization Answers\n\nThe managed JSON block is the authoritative configuration. Preserve other notes; reconcile legacy summaries when their meaning conflicts with these answers. Null or missing values are unanswered. Record prose in the selected documentation language; chat and documentation languages are independent. English is the default until a choice is confirmed. Preferences may change at any time.\n\nOptional choices listed in deferred_decisions remain null and grant no authority. Resolve each before dependent work; agree on verification before claiming completion. Review pending choices with agents-monitor init --advanced.\n\n' + block + '\n'


def merge_answers(current, patch):
    merged = {**current, **patch}
    if 'deferred_decisions' in current and 'deferred_decisions' not in patch:
        merged['deferred_decisions'] = [key for key in (current['deferred_decisions'] or [])
                                      if key not in patch or patch[key] is None]
    if isinstance(current.get('runtime_settings'), dict) and isinstance(patch.get('runtime_settings'), dict):
        settings = {provider: {role: dict(value) for role, value in roles.items()}
                    for provider, roles in current['runtime_settings'].items()}
        for provider, roles in patch['runtime_settings'].items():
            destination = settings.setdefault(provider, {})
            for role, values in roles.items():
                destination[role] = {**destination.get(role, {}), **values}
        merged['runtime_settings'] = settings
    return merged


def text_list(items):
    return '\n'.join('- ' + item.replace('\n', '\n  ') for item in items)


def adapter_tools(answers):
    """Pending runtime choices never become implicit provider launch settings."""
    if answers.get('runtime_profile') not in {'inherit', 'explicit'}:
        return []
    if answers['runtime_profile'] == 'explicit' and 'runtime_settings' in missing_answers(answers, include_deferred=True):
        return []
    return answers.get('native_tools') or []


def render_shared_files(answers):
    """Render shared tooling only; never regenerate project-owned instructions/designs."""
    files = {}
    template = REPOSITORY / 'templates'
    for source in (REPOSITORY / 'agents').glob('*.md'):
        files['docs/agents/' + source.name] = source.read_text(encoding='utf-8')
    files['docs/documentation-rules.md'] = (REPOSITORY / 'rules/documentation.md').read_text(encoding='utf-8')
    files['docs/runtime-adapters.md'] = (REPOSITORY / 'rules/runtime-adapters.md').read_text(encoding='utf-8')
    files['docs/supervision-startup.md'] = (REPOSITORY / 'docs/supervision-startup.md').read_text(encoding='utf-8')
    files['docs/feature-workflow.md'] = (REPOSITORY / 'docs/feature-workflow.md').read_text(encoding='utf-8')
    files['docs/feature-plans.md'] = (REPOSITORY / 'docs/feature-plans.md').read_text(encoding='utf-8')
    files['docs/git-workflow.md'] = (REPOSITORY / 'docs/git-workflow.md').read_text(encoding='utf-8')
    files['scripts/validate_adapters.py'] = (REPOSITORY / 'scripts/validate_adapters.py').read_text(encoding='utf-8')
    files['docs/licenses/agents-monitor/LICENSE'] = (REPOSITORY / 'LICENSE').read_text(encoding='utf-8')
    for provider in adapter_tools(answers):
        directory = '.codex' if provider == 'codex' else '.claude'
        suffix = '.toml' if provider == 'codex' else '.md'
        for role in sorted(ROLES):
            relative = f'{directory}/agents/{role}{suffix}'
            content = (template / relative).read_text(encoding='utf-8')
            if answers.get('runtime_profile') == 'explicit':
                setting = answers['runtime_settings'][provider][role]
                quote = lambda value: json.dumps(value, ensure_ascii=False)
                if provider == 'codex':
                    content += '\nmodel = ' + quote(setting['model']) + '\nmodel_reasoning_effort = ' + quote(setting['effort']) + '\n'
                    content = content.replace('# Model and reasoning effort intentionally inherit host settings.', '# Explicit runtime settings selected in PROJECT_CONFIG.md.')
                else:
                    content = content.replace('model: inherit\n', 'model: ' + quote(setting['model']) + '\neffort: ' + quote(setting['effort']) + '\n', 1)
            files[relative] = content
    return files


def render_files(answers):
    answers = dict(answers)
    for key in ('scope', 'technologies', 'deferred_technologies'):
        if not answered(answers.get(key)):
            answers[key] = 'Pending decision; confirm when needed before dependent work.'
    if not answers.get('verification_checks'):
        answers['verification_checks'] = ['Pending: agree on completion checks before claiming completion.']
    files = {}
    template = REPOSITORY / 'templates'
    for relative in ('AGENTS.md', 'README.md', 'docs/design/requirements.md', 'docs/design/HLD.md', 'docs/design/lld/LLD-TEMPLATE.md', 'docs/design/adr/ADR-TEMPLATE.md', 'docs/audits/AUDIT-TEMPLATE.md', 'docs/agents/TASK-TEMPLATE.md', 'docs/testing/README.md'):
        files[relative] = (template / relative).read_text(encoding='utf-8')
    files.update(render_shared_files(answers))
    readme = files['README.md'].replace('<Project Name>', answers['name'])
    readme = readme.replace('<Describe the purpose and initial scope from the confirmed configuration.>', answers['purpose'] + '\n\nInitial scope: ' + answers['scope'])
    readme = readme.replace('<Document prerequisites, setup, and run commands once technologies are selected.>', 'Selected technologies: ' + answers['technologies'] + '\n\nDeferred technology decisions: ' + answers['deferred_technologies'] + '\n\nSetup and run commands remain to be documented from the selected toolchain.')
    files['README.md'] = readme.replace('<Document the checks and commands required by PROJECT_CONFIG.md.>', text_list(answers['verification_checks']))
    requirements = files['docs/design/requirements.md'].replace('<Project Name>', answers['name'])
    files['docs/design/requirements.md'] = requirements.replace('<State goals, expected outcomes, scope, and explicit exclusions from confirmed configuration.>', answers['purpose'] + '\n\nInitial scope: ' + answers['scope'] + '\n\nRequirements remain to be elicited; no requirement below is confirmed by initialization.')
    hld = files['docs/design/HLD.md'].replace('<Project Name>', answers['name'])
    files['docs/design/HLD.md'] = hld.replace('<State goals, expected outcomes, scope, and explicit exclusions from confirmed configuration.>', answers['purpose'] + '\n\nInitial scope: ' + answers['scope'] + '\n\nScope exclusions and measurable outcomes remain to be designed.')
    files['docs/testing/README.md'] += '\n## Configured Completion Checks\n\n' + text_list(answers['verification_checks']) + '\n\nThese requirements are recorded, not executed by initialization. Setup details and additional checks remain to be designed.\n'
    files['AGENTS.md'] = files['AGENTS.md'].replace('<Chat Language>', answers['chat_language']).replace(
        '<Documentation Language>', answers['documentation_language'])
    tools = answers['native_tools']
    if tools:
        files['scripts/start_agent.py'] = (REPOSITORY / 'scripts/project_start.py').read_text(encoding='utf-8')
        files['scripts/project_configuration.py'] = (REPOSITORY / 'scripts/project_configuration.py').read_text(encoding='utf-8')
        files['scripts/feature_context.py'] = (REPOSITORY / 'scripts/feature_context.py').read_text(encoding='utf-8')
        files['scripts/feature_plan_context.py'] = (REPOSITORY / 'scripts/feature_plan_context.py').read_text(encoding='utf-8')
        files['scripts/project_languages.py'] = (REPOSITORY / 'scripts/project_languages.py').read_text(encoding='utf-8')
    for provider in tools:
        files[f'start-{provider}.cmd'] = (
            '@echo off\r\n'
            'rem SPDX-FileCopyrightText: 2026 Mario Corona\r\n'
            'rem SPDX-License-Identifier: MIT\r\n'
            'setlocal DisableDelayedExpansion\r\n'
            'py -3 "%~dp0scripts\\start_agent.py" ' + provider + ' --target "%~dp0."\r\n'
            'exit /b %errorlevel%\r\n')
    if 'claude' in tools:
        files['CLAUDE.md'] = (template / 'CLAUDE.md').read_text(encoding='utf-8')
    return files


def plan_gitignore(root, generated=()):
    """Append exact generated paths without rewriting the project's existing rules."""
    path = safe_path(root, '.gitignore')
    if path.exists() and not path.is_file():
        fail(f'File destination is not a file: {path}')
    previous = path.read_bytes() if path.exists() else None
    content = previous or b''
    lines = content.splitlines()
    last_negation = max((i for i, line in enumerate(lines) if line.startswith(b'!')), default=-1)
    patterns = set(lines[last_negation + 1:])
    names = set(generated) | {'PROJECT_CONFIG.md', '.agents-monitor.json', '.agent-runtime/'}
    additions = [('/' + name).encode('utf-8') for name in sorted(names)
                 if ('/' + name).encode('utf-8') not in patterns]
    if b'.agents-monitor-recovery/' not in patterns:
        additions.append(b'.agents-monitor-recovery/')
    if additions:
        newline = b'\r\n' if b'\r\n' in content else b'\n'
        if previous is None:
            content = newline.join([b'# SPDX-FileCopyrightText: 2026 Mario Corona',
                                    b'# SPDX-License-Identifier: MIT', b'']) + newline
        if content and not content.endswith(b'\n'):
            content += b'\n' if content.endswith(b'\r') else newline
        marker = b'# agents-monitor generated files (exact project-relative paths)'
        if marker not in content.splitlines():
            content += marker + newline
        content += newline.join(additions) + newline
    action = 'create' if previous is None else 'unchanged' if content == previous else 'update'
    return previous, content, {'path': '.gitignore', 'action': action}


def save_gitignore(root, generated=()):
    previous, content, action = plan_gitignore(root, generated)
    if action['action'] != 'unchanged':
        root.mkdir(parents=True, exist_ok=True)
        replace_file(safe_path(root, '.gitignore'), content, previous)


def plan_project(root, answers):
    missing = missing_answers(answers)
    if missing:
        fail('Configuration is incomplete: ' + ', '.join(missing))
    directories = ['docs/design/lld', 'docs/design/adr', 'docs/audits', 'docs/agents', 'docs/testing', 'src', 'test', 'scripts']
    files = render_files(answers)
    actions = []
    for relative in directories:
        path = safe_path(root, relative)
        for parent in (path, *path.parents):
            if parent == root.parent:
                break
            if parent.exists() and not parent.is_dir():
                fail(f'Directory destination is not a directory: {parent}')
    for relative, content in files.items():
        path = safe_path(root, relative)
        for parent in path.parents:
            if parent == root.parent:
                break
            if parent.exists() and not parent.is_dir():
                fail(f'Parent destination is not a directory: {parent}')
        if path.exists() and not path.is_file():
            fail(f'File destination is not a file: {path}')
        action = 'create' if not path.exists() else 'unchanged' if path.read_bytes() == content.encode('utf-8') else 'preserve'
        actions.append({'path': relative, 'action': action})
    return directories, files, actions


def apply_project(root, answers, dry_run=False):
    directories, files, actions = plan_project(root, answers)
    previous_ignore, ignore_content, ignore_action = plan_gitignore(root, files)
    preserved = [item['path'] for item in actions if item['action'] == 'preserve']
    unselected = [directory + '/agents' for provider, directory in (('codex', '.codex'), ('claude', '.claude'))
                  if provider not in answers['native_tools'] and (root / directory / 'agents').exists()]
    if not dry_run:
        root.mkdir(parents=True, exist_ok=True)
        if ignore_action['action'] != 'unchanged':
            replace_file(safe_path(root, '.gitignore'), ignore_content, previous_ignore)
        for relative in directories:
            safe_path(root, relative).mkdir(parents=True, exist_ok=True)
        for item in actions:
            if item['action'] == 'create':
                path = safe_path(root, item['path'])
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('x', encoding='utf-8', newline='') as output:
                    output.write(files[item['path']])
        try:
            validate(root, root / 'docs/agents', project=True, providers=adapter_tools(answers))
        except (OSError, ValueError) as error:
            return {'status': 'needs_reconciliation', 'files': actions + [ignore_action], 'preserved': preserved,
                    'validation_error': str(error), 'runtime_execution': 'NOT_RUN',
                    'verification_commands': 'NOT_RUN'}
    return {'status': 'needs_reconciliation' if preserved or unselected else 'planned' if dry_run else 'initialized',
            'dry_run': dry_run, 'files': actions + [ignore_action], 'preserved': preserved,
            'unselected_adapter_directories': unselected,
            'runtime_execution': 'NOT_RUN', 'verification_commands': 'NOT_RUN'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('inspect', 'configure', 'apply'):
        command = sub.add_parser(name)
        command.add_argument('--target', type=Path, required=True)
        if name == 'configure':
            command.add_argument('--answers', type=Path, required=True, help='Confirmed answers in a JSON object; use the selected documentation language for prose')
        if name == 'apply':
            command.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    try:
        if args.target.is_symlink():
            fail('Target must not be a symlink')
        root = args.target.absolute()
        if root.exists() and not root.is_dir():
            fail('Target must be a directory')
        # Resolve existing ancestors before constraining generated paths.
        root = root.resolve()
        answers, existing = read_configuration(root)
        validate_answers({key: value for key, value in answers.items() if key not in languages.KEYS})
        if args.command == 'configure':
            patch = load_json(args.answers.read_text(encoding='utf-8'))
            validate_answers(patch)
            answers = merge_answers(answers, patch)
            missing = missing_answers(answers)
            save_gitignore(root)
            root.mkdir(parents=True, exist_ok=True)
            safe_path(root, 'PROJECT_CONFIG.md').write_text(configuration_text(answers, existing), encoding='utf-8', newline='')
            result = {'status': 'configured' if not missing else 'partial', 'missing': missing}
        elif args.command == 'inspect':
            try:
                from .initialization_questions import describe as question
            except ImportError:
                from initialization_questions import describe as question
            missing = missing_answers(answers)
            defaults = languages.installation_defaults(REPOSITORY)
            result = {'answers': answers, 'questions': [question(key, defaults) for key in missing],
                      'deferred_questions': [question(key, defaults) for key in missing_answers(answers, include_deferred=True)
                                             if key in (answers.get('deferred_decisions') or [])],
                      'existing_root_entries': sorted(p.name for p in root.iterdir())[:100] if root.exists() else [],
                      'status': 'ready' if not missing else 'needs_answers'}
        else:
            result = apply_project(root, answers, args.dry_run)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2 if result['status'] == 'needs_reconciliation' else 0
    except (OSError, ValueError) as error:
        print(json.dumps({'status': 'error', 'message': str(error)}), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
