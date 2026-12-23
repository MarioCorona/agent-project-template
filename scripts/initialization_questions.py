# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Human-readable choices for progressive initialization; no policy inference."""

import sys

try:
    from . import initialize_project as bootstrap
    from . import project_languages as languages
except ImportError:
    import initialize_project as bootstrap
    import project_languages as languages


# Labels explain consequences; values remain compatible with confirmed answer files.
CHOICES = {
    'native_tools': [('Codex', ['codex']), ('Claude Code', ['claude']),
                     ('Both', ['codex', 'claude']), ('Manual handoffs; no provider adapters', [])],
    'project_type': [('Command-line tool', 'Command-line application'), ('Web application', 'Web application'),
                     ('Library', 'Library'), ('Mobile application', 'Mobile application')],
    'hld_approval': [('Ask me before approving the overall design (recommended)', 'user'),
                     ('Agents may approve under criteria I will specify', 'agents')],
    'lld_approval': [('Ask me before approving detailed designs (recommended)', 'user'),
                     ('Agents may approve under criteria I will specify', 'agents')],
    'runtime_profile': [('Inherit the host session settings (recommended)', 'inherit'),
                        ('Specify model and effort for every role', 'explicit')],
    'branch_policy': [('Gitflow; independent review before integration (recommended)', 'Follow Gitflow; require independent code-reviewer PASS before integration; ask before Git operations.'),
                      ('Ask before changing branches', 'Ask before changing branches.'),
                      ('Use task branches; ask before merging', 'Use task branches; ask before merging.')],
    'commit_policy': [('Ask before each commit (recommended)', 'Ask before each commit.'),
                      ('Allow commits after a task is completed and verified', 'Coordinator may commit completed and verified task changes.'),
                      ('I will manage commits', 'Do not create commits; the user manages Git.')],
    'push_policy': [('Ask before each push (recommended)', 'Ask before each push.'),
                    ('Allow pushes of completed and verified commits', 'Coordinator may push completed and verified task commits.'),
                    ('I will manage pushes', 'Do not push; the user manages remote publication.')],
    'delegation_scope': [('Ask before delegating (recommended)', 'Ask before delegating any task.'),
                         ('Allow bounded specialist tasks; no recursive delegation', 'Coordinator may delegate bounded tasks to specialist roles; no recursive delegation.')],
    'cost_policy': [('Ask before additional paid usage (recommended)', 'Ask before additional paid usage or runtime escalation.')],
}
HELP = {
    'name': 'A short name for the project; you can change it later.',
    'purpose': 'Describe the problem to solve in one sentence. Detailed requirements come later.',
    'native_tools': 'Select the assistant tools you use. This choice does not authorize delegation or model execution.',
    'scope': 'Describe what the first version includes and excludes; defer if you are still exploring.',
    'technologies': 'Choose languages/frameworks only when known; there is no automatic technology selection.',
    'deferred_technologies': 'List technology decisions intentionally left open, or enter None.',
    'hld_approval': 'HLD means the overall architecture. This decides who can approve it.',
    'lld_approval': 'LLD means a detailed component design. Its approval is independent of the HLD.',
    'verification_checks': 'List checks needed before claiming completion. No checks run during initialization.',
    'runtime_settings': 'Advanced: JSON keyed by provider and role, with model and effort strings.',
    'runtime_profile': 'Controls provider adapter settings. Deferring this postpones adapter installation.',
    'commit_policy': 'Controls whether an agent may save changes as Git commits.',
    'push_policy': 'Controls whether an agent may publish commits to a remote repository.',
    'branch_policy': 'Controls branch changes and merges.',
    'delegation_scope': 'Controls whether the coordinator may assign work to other agents.',
    'cost_policy': 'Controls additional paid usage and runtime escalation.',
    'hld_criteria': 'State the evidence required before agents may approve the overall design.',
    'lld_criteria': 'State the evidence required before agents may approve a detailed design.',
    'project_type': 'A rough category helps plan later questions; the technology stack can remain open.',
}


def describe(key, defaults):
    if key in languages.KEYS:
        return languages.questions([key], defaults)[0]
    options = [dict(label=label, value=value) for label, value in CHOICES.get(key, [])]
    options.append(dict(label='Specify my own answer', action='custom'))
    if key in bootstrap.DEFERABLE:
        options.append(dict(label='Decide later (no permission granted)', action='defer'))
    return dict(key=key, question=bootstrap.QUESTIONS[key],
                help=HELP.get(key, 'Record a confirmed decision or defer until it is needed.'), options=options)


def ask(key, defaults):
    if key in languages.KEYS:
        return languages.ask(key, defaults), False
    question = describe(key, defaults)
    print(key + ': ' + question['question'] + '\n' + question['help'], file=sys.stderr)
    for index, option in enumerate(question['options'], 1):
        print(str(index) + '. ' + option['label'], file=sys.stderr)
    print('Choose a number or type your answer.' +
          (' Enter later to defer.' if key in bootstrap.DEFERABLE else ''), file=sys.stderr)
    value = input().strip()
    if value.lower() == 'later' and key in bootstrap.DEFERABLE:
        return None, True
    if value.isdecimal():
        index = int(value) - 1
        if not 0 <= index < len(question['options']):
            raise ValueError('Choose one of the listed numbers or type your answer')
        option = question['options'][index]
        if option.get('action') == 'defer':
            return None, True
        if option.get('action') != 'custom':
            return option['value'], False
        hint = ' as text or a JSON array:' if key == 'verification_checks' else (
            ' as JSON:' if key in bootstrap.LIST_FIELDS or key == 'runtime_settings' else ':')
        print('Enter your answer' + hint, file=sys.stderr)
        value = input().strip()
    if key in {'hld_approval', 'lld_approval'} and value not in {'user', 'agents'}:
        raise ValueError('Enter user or agents; put custom approval conditions in the corresponding criteria')
    if key == 'verification_checks' and not value.startswith('['):
        if not value:
            raise ValueError('Enter a check or choose Decide later')
        value = [value]
    elif key in bootstrap.LIST_FIELDS or key == 'runtime_settings':
        value = bootstrap.load_json(value)
    return value, False


def defer_remaining(answers):
    """An explicit short initialization leaves unanswered later policies as null."""
    if any(key in bootstrap.missing_answers(answers) for key in bootstrap.BASIC_FIELDS):
        return answers
    missing = bootstrap.missing_answers(answers)
    if not missing:
        return answers
    if any(answers.get(key) is not None for key in missing):
        return answers  # Never discard partially supplied configuration to shorten setup.
    deferred = set(answers.get('deferred_decisions') or []) | set(missing)
    return dict(answers, **{key: None for key in missing}, deferred_decisions=sorted(deferred))
