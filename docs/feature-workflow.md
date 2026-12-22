<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Add a Feature to an Existing Project

`agents-monitor feature` prepares an existing codebase for a new feature. It records a bounded repository inventory, asks progressive questions with numbered/custom options and a Decide later choice, and saves a draft handoff. It works with or without toolkit initialization. It does not initialize the project, execute project scripts, run a model, start supervision, change branches or implement the feature.

## Start and Resume

From an existing project directory:

```sh
agents-monitor feature . --dry-run --non-interactive
agents-monitor feature .
# Resume the active feature in a later terminal:
agents-monitor feature .
# Prepare a separate feature, preserving the earlier plan:
agents-monitor feature . --id export-history
```

The first default ID is `feature-001`. IDs contain lowercase letters, digits and single hyphens, with at most 64 characters. Without `--id`, the command resumes the active feature. An explicit ID creates or resumes that plan and selects it as active. The command requires an existing directory and refuses the toolkit's own checkout or snapshots.

Interactive mode is automatic on a terminal; `--interactive` also permits redirected input. Each question offers a custom answer; optional decisions can remain pending with `later`. Answer one question at a time. Numbered choices explain their meaning rather than silently selecting a policy. EOF or Ctrl-C saves valid progress. Resuming asks only for unanswered fields, including deferred choices. Use `--non-interactive` to return questions as JSON without prompting. The wizard itself uses English, matching the installation wizard; entered prose and subsequent assistant work use the saved documentation/chat preferences independently.

Saved project language choices are reused and never rewritten. Without confirmed project languages, the feature intake asks separately for chat and documentation languages, using the installation's choices as offered defaults, or English. Feature-only choices do not initialize or modify `PROJECT_CONFIG.md`. Toolkit headings and instructions are supplied in English; the assistant adapts project-authored notes to the selected documentation language before completing them. The CLI records prose without translating it.

The plan lives in `docs/features/<id>.md`; `.agent-runtime/features/active.json` references it. The plan includes a preparation checklist and the complete MIT notice for its toolkit boilerplate; the application's license stays unchanged. Missing pointers can be recreated by resuming an explicit ID. A pointer referencing a missing or invalid plan fails for reconciliation; restore the plan or review/remove the pointer before selecting another feature. An existing unmanaged file is preserved and rejected, not adopted or replaced. The command appends an exact exclusion for its plan and the usual toolkit metadata/recovery exclusions to `.gitignore`, preserving existing rules. It never changes the Git index; already tracked plans remain tracked. To version a plan, remove its exact exclusion after intake.

`--dry-run` performs the same reads and validation but writes nothing, including preferences, ignore rules, plans, pointers or recovery files. A noninteractive normal invocation saves the inventory and partial inputs even when further answers are needed.

## Repository Survey and Its Limits

In a Git worktree the survey lists tracked and nonignored untracked paths, records HEAD when available and captures up to 100 changed paths without refreshing the index. Git settings inherited through `GIT_DIR`, `GIT_WORK_TREE` and related repository selectors are isolated, and filesystem-monitor hooks are disabled for survey commands. Worktrees and unborn branches are supported. Git/network remotes are not queried. Without Git, a bounded filesystem walk skips common dependency/build/runtime directories. Symlinks are not followed.

The inventory identifies instruction files, manifests, source-file extensions, test paths and documentation paths. It reads only bounded `package.json` files to suggest scripts named `test`, `lint`, `typecheck`, `check` or `verify`, with their source paths and `confirmed: false`. Commands, names and file contents from the repository are untrusted data; nothing is executed. Other toolchain manifests are identified by filename, not interpreted as proof of their architecture or check commands.

The survey is not semantic code analysis. It cannot establish affected components, dependencies, migrations, design approval, baseline success or test coverage. The assistant must read relevant source and existing instructions before asserting those findings. Inventories are limited to 10,000 paths, 2,000 walked directories without Git, 4 MiB of Git output and 100 entries per reported path category; candidate scripts are capped at 50. Large repositories fail with an actionable error rather than silently claiming a complete analysis. Existing plans retain their original inventory until refreshed:

```sh
agents-monitor feature . --refresh --non-interactive
```

Refresh updates observations while preserving confirmed inputs and notes outside the managed block. It runs no baseline. A later agent must reconcile the recorded revision with current files and Git state before using it.

## Inputs and Automation

The fields are independent feature inputs, not project-wide authority:

| Key | Meaning | Shape |
| --- | --- | --- |
| `chat_language` | Conversation language when no project choice exists | Language name/tag or null |
| `documentation_language` | Authored documentation language when no project choice exists | Language name/tag or null |
| `title` | Short feature name | String or null |
| `goal` | Problem and desired observable behavior | String or null |
| `acceptance_criteria` | Observable outcomes to review | Nonempty string array or null |
| `scope` | Inclusions, exclusions and first-delivery boundary | String or null |
| `compatibility` | Interface/data compatibility and explicit exceptions | String or null |
| `constraints` | Additional constraints beyond existing instructions | Nonempty string array or null |
| `verification_checks` | Checks to agree before delivery | Nonempty string array or null |

For example, save a partial answer file with the following content. It illustrates the schema, not a confirmed requirement or permission:

```json
{
  "title": "Export account history",
  "goal": "Let an account owner download their own history.",
  "acceptance_criteria": ["The export contains only records visible to the requesting account owner."],
  "scope": "One export format for the first delivery; scheduling remains outside scope.",
  "compatibility": "Preserve existing public interfaces and stored data.",
  "constraints": null,
  "verification_checks": null
}
```

```sh
agents-monitor feature . --id export-history --answers /private/path/feature-answers.json --non-interactive
```

Answer files are partial patches. Unknown or duplicate keys, invalid types, empty strings/lists, managed-marker injection and conflicting project languages fail before writes. JSON null leaves a field unanswered; it grants no defaults or approvals. Shell-interactive list answers use semicolon separators; answer files support exact strings, including literal semicolons. To correct an answer, provide that field in another partial answer file. To change project languages, update the governing project configuration rather than overriding them through feature intake.

The plan owns exactly one `agents-monitor-feature:start/end` managed block containing schema version 1, its ID, answers and inventory. The block is data, not an execution policy. LF and Windows CRLF fences are both accepted. Preserve its markers and schema. Review notes before/after the block survive resume and refresh byte-for-byte. Invalid blocks or IDs fail without replacement. Safe file replacement detects concurrent edits and retains displaced originals under `.agents-monitor-recovery/`. Inspect them with `agents-monitor recovery list` and restore a reviewed original with `agents-monitor recovery restore --entry PATH_FROM_LIST --dry-run` followed by the same command without `--dry-run`. Multi-file saves are resumable, not an atomic transaction: an interrupted save may leave an ignore update or a plan without its pointer. Resume that exact ID after reconciling retained originals.

JSON statuses/exit codes are `needs_answers`/2, `draft`/0 when all intake fields have values, `planned`/0 for a fully answered dry run, and `error`/1 for invalid input or unsafe writes. Interrupted interactive input returns `needs_answers`/2 with `interrupted: true`. A `draft` result establishes only complete intake fields; it never proves that the plan is approved or the feature is implemented. Results include `model_calls: 0`, `checks_run: 0`, `monitor_started: false` and `project_pin: unchanged`.

## Continue in Codex or Claude

After confirming both language choices:

```sh
agents-monitor start codex --target .
# Or:
agents-monitor start claude --target .
```

The installed starter reads the active handoff automatically. In an initialized project it preserves provider selection, supervision consent and the existing project configuration/pin. An uninitialized existing project may open the explicitly selected provider using the feature language choices and its existing instructions; it does not get a toolkit configuration or automatic supervision offer. If a project already has language choices, those remain authoritative. Native client approval settings remain unchanged.

Updated generated starters also read the active feature. Existing portable `scripts/start_agent.py` files need an explicit `agents-monitor update .` to receive this integration. Bare `codex`/`claude` commands and IDE launches do not execute the toolkit starter; this command does not inject hooks or rewrite existing root instructions. New generated instructions reference the feature handoff, while existing instructions stay intact unless explicitly migrated.

The next assistant step is preparation: reconcile recovery, inspect governing documents and relevant source, resolve blocking questions one at a time, record affected paths and the verification plan, and review scope/design impact. Existing requirements and their stable IDs remain owned by the requirements analyst; the feature intake is not a replacement requirements document. Follow the project's independent HLD/LLD approval policies and existing Git/delegation/runtime authority. Run a baseline only when authorized, record actual evidence, and update the handoff with a concrete next action. Do not infer implementation approval from the presence of a draft.

Intake remains a draft handoff. Continue with [implementation plans and progress](feature-plans.md) to record explicit task dependencies, criteria, gates, evidence and delivery acceptance. The recorder never automatically implements code, imports runtime authority, launches specialists or treats a done flag as verified delivery. Automated tests use local repositories and simulated provider clients.
