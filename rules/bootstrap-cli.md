<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Project Bootstrap CLI

This guide describes the low-level `initialize_project.py` interface. The agent starts in English by default, asks independently for chat and documentation languages, and records prose in the selected documentation language. It then follows the saved chat preference for the conversation. This low-level CLI inspects persisted answers and applies file operations; it never prompts on stdin, executes configured commands, runs a model, commits, or pushes. Python 3.11 or later is required; the CLI uses only the standard library.

The [installed `agents-monitor init` front end](../docs/installation.md) reuses this implementation and adds a brief English wizard with numbered/custom choices, one-command preview/generation, resumable answers, and a toolkit version record. Quick setup confirms only languages, name, purpose and assistant tools, explicitly deferring later decisions. `init --advanced` reviews the remaining decisions with explanations and a Decide later option. Noninteractive use keeps the agent-led workflow below. Monitor/model execution remains a separate opt-in operation.

The installed front end also records generated-file baselines for `agents-monitor update`. Reinstalling the shared toolkit leaves project pins unchanged; use the [explicit migration workflow](../docs/installation.md#update-an-initialized-project) to preserve preferences, preview conflicts and apply an upgrade. The low-level CLI alone does not establish a toolkit version record.

For a new feature in an existing codebase, use `agents-monitor feature .` instead of reinitializing it. The separate [feature intake](../docs/feature-workflow.md) records a bounded static survey, partial answers and a draft handoff without replacing existing instructions, source, preferences or pins. It also works without toolkit initialization. Model-driven source review, requirements amendments and design approvals remain subsequent steps under existing project authority.

After intake, `feature --plan FILE` records a scoped task/check decomposition; `feature --status` inspects reviews, dependencies and evidence. Follow the [plan schema and transition rules](../docs/feature-plans.md). Plan tracking upgrades only that feature document to schema 2; project configuration/pins stay unchanged. Changed plans require explicit revision, and delivery requires fresh verification and separate user acceptance. These actions execute no project commands or models.

## 1. Inspect Context and Missing Answers

From this template repository:

```sh
python3 scripts/initialize_project.py inspect --target /path/to/project
```

This command does not create the target directory. It returns saved answers, missing question keys with explanations/options, separately deferred questions, and up to 100 existing root entries as JSON. The agent must read relevant existing project files and instructions before asking; the directory inventory alone is not a project analysis. Reuse confirmed facts and user decisions instead of asking them again. Resolve routine technical choices within existing authority and present only user-owned decisions to the user.

The first questions select `chat_language` and `documentation_language` independently, with English defaults. Existing confirmed language choices are not requested again; older configurations missing them retain their other answers and request only the missing decisions. The configuration also covers project identity and scope, technologies and deferred choices, independent HLD and LLD approval authorities, verification requirements, Git policies, and runtime selection. Agent approval criteria are requested only for a design type whose authority is `agents`. An empty `native_tools` list explicitly selects manual handoffs. Native runtime questions apply only to selected native tools.

## 2. Save Confirmed Answers

Write a JSON object of confirmed answers to a temporary file, then run:

```sh
python3 scripts/initialize_project.py configure --target /path/to/project --answers /path/to/answers.json
```

Use the [illustrative answer file](../examples/bootstrap-answers.json) for the accepted field names and types, not as project defaults or permission. Partial answers are allowed. Existing answers are retained unless the patch explicitly changes them; nested per-role runtime patches preserve other saved roles and settings. `inspect` in a new process asks only for remaining fields. Unknown keys, duplicate JSON keys, invalid types, and unsupported choices fail before writing.

The root `PROJECT_CONFIG.md` stores one authoritative JSON block between `agent-project-config:start` and `agent-project-config:end` markers, with `schema_version: 1` and an `answers` object. Null or missing fields are unanswered. The JSON is documentation and data, never executable input. Keep prose values in the selected `documentation_language`; `chat_language` controls conversation independently. Both are required choices, with English offered as the default. Preserve JSON keys and structured policy values. The CLI records preferences without detecting or translating prose.

Other configuration notes are preserved. For older configuration files, only unambiguous project identity, technology, and Git bullet fields are imported automatically. The agent reconciles remaining facts and any legacy summaries with the managed block. Do not manually duplicate or corrupt its markers. An invalid existing managed block fails without replacement.

The optional `answers.deferred_decisions` array lists unique postponed decision keys; each corresponding answer must be null or absent. Languages, name, purpose and assistant tools cannot be deferred. Saved policies cannot be hidden behind a deferral marker. New confirmed answer patches remove the corresponding marker automatically. Deferred choices permit scaffolding only: unresolved approvals, verification, Git, delegation, cost and runtime choices grant no authority. Ask when dependent work needs a decision, and agree on checks before claiming completion. Existing configurations without this array retain their full required-question behavior.

Saving partial or complete configuration also creates `.gitignore` or appends missing exclusions for `PROJECT_CONFIG.md`, `.agents-monitor.json` and `.agent-runtime/`, preserving the original rules and bytes. Inspection writes nothing.

## 3. Review and Apply

```sh
python3 scripts/initialize_project.py apply --target /path/to/project --dry-run
python3 scripts/initialize_project.py apply --target /path/to/project
```

Apply requires confirmed basic choices and either answers or explicit deferrals for other applicable required decisions. The dry run plans file operations without writing. Apply creates missing directories and files and classifies existing files as `unchanged` or `preserve`; it never replaces a differing project file. Destination symlinks and file/directory collisions are rejected during preflight, before generation. This is an initializer, not a transactional deployment system; an unexpected I/O failure may leave safely created files that a later run can inspect and complete.

The additive `.gitignore` update is reported as `create`, `update` or `unchanged`. Apply appends exact root-relative exclusions for all generated file paths, including initial README/design/testing documents, instructions, adapters and license notices. It excludes no entire source, test, documentation or provider-agent directory. `.gitignore` and future application files remain eligible for version control. Repeating apply is idempotent; already tracked files stay tracked and no Git index operation is performed. To version selected generated documents, remove their exclusions after initialization.

Reused toolkit files retain their MIT/SPDX notices. Apply copies the complete toolkit `LICENSE` to `docs/licenses/agents-monitor/LICENSE`; differing existing notices are preserved for reconciliation. A new `PROJECT_CONFIG.md` embeds the full toolkit notice so partial configuration is self-contained. Existing project notes and the application's root `LICENSE` are preserved; initialization does not choose an application license.

The generated requirements document and HLD remain `Draft`; the requirements document carries the configured purpose and scope and no elicited requirement. Purpose, scope, technologies, and completion requirements are populated where confirmed; architecture, setup details, and other unmade design decisions remain explicitly unfinished. Individual LLDs, ADRs, and audit reports are not fabricated. Their reusable templates are copied as templates, not approved records.

Install only the selected native tool adapters. `inherit` leaves their template model behavior unchanged. For `explicit`, provide `runtime_settings` keyed by provider, then each installed specialist role name, with nonempty `model` and `effort` strings. Omit unknown nested settings until confirmed; apply waits until each selected role has both. Use provider-supported choices checked in the target host. The CLI validates structure and renders strings safely; it does not establish model availability or account access.

If the runtime profile or explicit runtime settings are deferred, apply generates shared instructions without provider adapters. It never substitutes inherited settings for a pending runtime choice. Later confirmation installs missing adapters while preserving existing files for reconciliation.

The adapter validator is copied to the project. For example:

```sh
python3 /path/to/project/scripts/validate_adapters.py --project /path/to/project --providers codex claude
```

Use only the selected providers after `--providers`. An empty selection checks shared role files without expecting native adapters. Additional project agents may coexist with the required roles.

## 4. Reconcile and Resume

Exit codes:

- `0`: inspection, configuration, clean planning, or initialization completed.
- `1`: invalid configuration, an unsafe destination, or an execution error. Inspect the JSON error and preserve existing work.
- `2`: generated candidates differ from existing files, preserved adapters fail static validation, or unselected provider directories remain installed. Review the JSON result; do not report initialization as fully reconciled.

The agent reviews preserved files and merges required changes under existing authorization. It asks the user only when an actual user-owned decision is unresolved. Inspect the diff before replacing a customized file. New runtime choices do not silently overwrite existing adapters or remove old provider definitions; reconcile those files and verify their actual settings separately.

After reconciliation, project-owned content will often differ from the original template. A later apply may report it again; byte equality with a generic template is not a requirement for a mature project. Preserve intentional customizations and record what was reviewed in the task handoff rather than forcing the file back to the template.

Use `configure` with a new partial answer file whenever preferences change, or edit values within the authoritative block directly. Explain the impact on pending designs, checks, and runtime definitions. Never infer a new approval or Git permission from the example or from a successful bootstrap.

The optional `guardian_routing` answer stores a complete authorized runtime-routing policy and is validated when provided; null or absent does not block basic initialization. It does not install or start the guardian. See the [routing guide](../docs/guardian-routing.md) for synchronization with the controller and the distinct meaning of requested versus executed settings.

The optional `guardian_monitor` answer stores the complete quota/context policy validated by `guardian.quota.validate_policy`. Host-private registry paths, account scopes, and concrete Git checkpoint authority belong to a separate local binding. Initialization does not start a watcher or change existing generated files automatically; explicitly configure the consuming project's monitor using the [operating guide](../docs/guardian-monitor.md).

Two consecutive applies on an untouched generated project produce identical file bytes. Native discovery and model execution remain separate from this static bootstrap verification; see the [runtime guide](runtime-adapters.md).

The optional `guardian_compaction` answer stores a complete per-role context policy, validated by `guardian.compaction.validate_policy`. It does not change the running conversation or install native compaction hooks. Explicitly configure the controller and supply actual host capacity and observations as described in the [compaction guide](../docs/guardian-compaction.md). Existing saved preferences remain unchanged unless explicitly patched.
