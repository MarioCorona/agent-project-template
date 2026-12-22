<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Feature Implementation Plans and Progress

After [feature intake](feature-workflow.md), use an explicit plan to track tasks, dependencies, acceptance criteria, reviews and observed verification. The toolkit records state and inspects evidence. It does not implement application code, execute check commands, launch models or specialists, change client approvals, or grant Git/runtime authority. An assistant can continue the next authorized task through the ordinary interactive starter.

## Prepare and Inspect a Plan

Complete the feature intake, inspect relevant source and existing requirements/designs, and resolve missing decisions before preparing JSON. A plan is a proposed decomposition; saving it does not approve implementation.

```sh
agents-monitor feature . --plan /private/path/feature-plan.json --dry-run
agents-monitor feature . --plan /private/path/feature-plan.json
agents-monitor feature . --status
```

These actions use the active feature, or `feature-001` when no active pointer exists. Add `--id export-history` to address another existing feature. Tracking actions never switch the active pointer; use ordinary `feature . --id export-history` to select it for startup. They require an existing intake document and write only its managed block. Status and dry runs create no files, ignore entries, recovery objects or runtime records. Existing configuration, pins, source and notes outside the managed block stay intact.

Example plan, with illustrative Python commands rather than project defaults:

```json
{
  "summary": "Implement an authorized account-history export and its UI.",
  "affected_paths": ["src/export.py", "test/test_export.py", "src/export_view.py", "test/test_export_view.py"],
  "design_refs": [],
  "checks": [
    {"id": "check-export", "description": "Verify owner isolation and export contents.", "command": "python -m unittest discover -s test -p test_export.py -v", "cwd": "."},
    {"id": "check-view", "description": "Verify the owner can request the export.", "command": "python -m unittest discover -s test -p test_export_view.py -v", "cwd": "."}
  ],
  "tasks": [
    {"id": "export-api", "title": "Implement and test the export boundary.", "depends_on": [], "paths": ["src/export.py", "test/test_export.py"], "acceptance_criteria": ["Only records visible to the requesting owner are exported."], "check_ids": ["check-export"]},
    {"id": "export-view", "title": "Implement and test the export UI.", "depends_on": ["export-api"], "paths": ["src/export_view.py", "test/test_export_view.py"], "acceptance_criteria": ["The owner can request and obtain the export."], "check_ids": ["check-view"]}
  ]
}
```

The example's empty `design_refs` makes no claim that design review is unnecessary. Read the actual governing documents and populate references when they exist:

```json
{"kind": "hld", "path": "docs/design/HLD.md", "reason": "Review the existing ownership and authorization boundary."}
```

The exact plan keys are `summary`, `affected_paths`, `design_refs`, `tasks` and `checks`. Each design reference has `kind` (`requirements`, `hld`, `lld` or `adr`), an existing relative file `path`, and a nonempty `reason`. The task and check keys are exactly those shown in the example. `command` can be null for a manual check; otherwise it is unexecuted text. Check working directories must already exist.

IDs are lowercase letters/digits with single hyphens, at most 64 characters. Every task has observable acceptance criteria, explicit paths and at least one check. Every affected path and check belongs to at least one task. Dependencies must form an acyclic graph; missing/self dependencies and duplicate IDs/references fail before writing. Task order breaks ties between ready tasks; it does not authorize parallel execution or delegation.

Paths are exact portable relative paths using `/`; absolute paths, `..`, backslashes, globs, symlinks and incompatible path types are rejected. Future affected files are allowed. Application scope cannot include `.git`, toolkit runtime/recovery directories or feature records. Design and evidence references cannot point back into `docs/features/`. The plan supports at most 100 tasks, 50 checks, 100 affected paths and 100 design references. Text fields have at most 4000 characters.

## Record Explicit Reviews

Five gates precede implementation: `scope`, `requirements`, `hld`, `lld` and `implementation`. A gate reviews the scoped change or its impact; it does not force creation of an unnecessary HLD/LLD. Use the review note and artifacts to explain why an existing design is unchanged or why an approved amendment is needed. Requirements remain owned by the requirements analyst, with existing `REQ` IDs preserved. The task plan is not a replacement requirements document.

Save a review attestation as JSON, then record it:

```json
{
  "gate": "scope",
  "decision": "approved",
  "authority": "user",
  "actor": "Project owner",
  "note": "The owner explicitly approved this scope after reviewing the recorded revision.",
  "evidence": ["docs/reviews/export-scope.txt"]
}
```

```sh
agents-monitor feature . --record-approval /private/path/review.json
```

The exact review fields are shown above. `decision` is `approved` or `changes_requested`; `authority` is `user` or `agents`. `actor` and `note` are nonempty text. The input can also be an array of up to six unique gate records, allowing one explicitly documented user decision to cover several gates. Do not invent that decision or reuse unrelated evidence.

`scope`, `implementation` and final `delivery` require the user. Requirements follow the configured HLD authority. HLD and LLD follow their independently saved authorities; agent approval requires confirmed agent criteria for that design type. A user can approve a review delegated to agents. A managed project with missing/deferred design authority remains blocked, even for a claimed user approval: resolve its project configuration and revise the plan first. When no managed project policy exists, the recorder conservatively requires user review; the assistant must still read existing instructions and reconcile any additional requirements. Arbitrary prose policies cannot be mechanically interpreted by this CLI.

Review artifacts and identity fields are attestations, not authenticated user identities or independent proof that the claimed review happened. The assistant must obtain the actual decision through an authorized channel and inspect its evidence. Gate records confer no extra Git, delegation, cost, native-client or supervision permissions.

Approvals bind to the exact plan, feature inputs, referenced governing designs and observed instructions/policy. Changed governing designs require explicit revision; changed review artifacts invalidate those gates. The governing configuration binding excludes the language preferences and `supervision_startup` choice; other saved answers are included. Managed guardian checkpoint data does not create new approval authority or reset a plan. Malformed recovery blocks fail for reconciliation. Manual edits to the managed data are not a security boundary; preserve it and use the CLI for auditable transitions.

## Track Work and Actual Verification

After the recorded gates are resolved:

```sh
agents-monitor feature . --task export-api --state in_progress --note "Start the approved export boundary."
```

A task cannot start until its dependencies have been recorded done. Pending work grants no permission to execute commands; the assistant still follows project policy. Perform authorized implementation and checks in the host session, preserve actual output artifacts, and record each result:

```json
{
  "check_id": "check-export",
  "result": "passed",
  "note": "The recorded regression run passed for the observed source files.",
  "evidence": [".agent-runtime/checks/export-regression.log"]
}
```

```sh
agents-monitor feature . --record-check /private/path/check-result.json
agents-monitor feature . --task export-api --state done --note "Implemented and verified the agreed export behavior."
```

The exact check-observation fields are shown above. Results are `passed`, `failed` or `blocked`. Commands from the plan and its imported JSON are never run by the recorder. A passing process or an attested result is not independent proof of acceptance criteria; reviewers must assess whether the evidence actually supports them.

Each review/check references one to three unique, nonempty local artifacts. The recorder captures relative path, byte count and SHA-256 identity. Files are limited to 16 MiB each; a status assessment reads at most 64 MiB across scoped source/design files and evidence, reusing duplicate reads. Missing artifacts are stale; unsafe paths and over-budget inputs require reconciliation. Keep concise evidence artifacts or archive large logs elsewhere with a bounded, reviewed local report.

Check results also bind to the current affected files and design references. Changes to any scoped source/design file, deleted files, changed artifacts, or a new plan revision prevent stale evidence from proving completion. All plan checks must be current for delivery; work on a later task can require rerunning earlier regression checks. Historically completed tasks remain recorded, but their old checks cannot establish a current verified delivery. Sources outside the declared scope are not automatically inventoried or hashed; reviewers must ensure the plan includes all relevant files and external prerequisites. These are point-in-time observations, not an atomic snapshot of a concurrently changing repository.

Mark a blocker with `--state blocked --note REASON`. Resume it with `in_progress` after resolving the blocker and gates. Only an explicitly started task can become `done`, and all of its associated checks must have fresh passing evidence. A failed check is reported as a blocker. To reopen work, set its state to `pending`: this explicitly resets that task and all descendants, clears their check observations and removes delivery acceptance while preserving event history.

```sh
agents-monitor feature . --task export-api --state pending --note "Reopen after the owner requested a correction."
```

## Accept Delivery and Revise Plans

When all tasks are done, all five gates remain valid and every check is current/passing, status becomes `needs_acceptance`. Record an actual user review with `gate: delivery`, `authority: user` and `decision: approved` using the same review schema. It additionally binds to the observed source. Only then does status report `accepted`. Later scoped edits invalidate that acceptance and require fresh verification/review. Recording a new check observation or another pre-implementation review clears prior delivery acceptance; a later passing result cannot silently resurrect it. The recorder never claims the feature is implemented merely because flags say done, and acceptance never commits or pushes.

Replacing a changed plan, or reconciling changed feature inputs/governing policy, is explicit:

```sh
agents-monitor feature . --plan /private/path/revised-plan.json --revise --note "Reviewed the owner-requested scope change."
```

Revision increments, approvals/check observations clear, all tasks return to pending, and the event history is retained. Identical current plans are idempotent. A changed plan without `--revise` fails rather than discarding progress. Each save retains the displaced document in the normal toolkit recovery storage, including the previous full plan and evidence references. Events record UTC time, action, subject and note; history is limited to 1000 events and the document to 2 MiB. Archive reviewed history and use a new feature ID when those limits are reached; it is never silently truncated.

Intake answer corrections continue to preserve the plan but mark it `needs_reconciliation` until explicitly revised. Inventory refresh alone does not silently erase progress. Notes outside the managed block, including CRLF editor saves, remain preserved. The original intake heading/checklist is historical scaffolding; `feature --status` and its managed record determine the tracked state.

## Resume and Compatibility

```sh
agents-monitor feature . --status
agents-monitor start codex --target .
# Or: agents-monitor start claude --target .
```

Startup reconciles recovery first, reads the plan, reports its observed phase and the first five ready task IDs, and continues the next authorized planning, implementation, verification or acceptance step. The preview stays bounded for Windows command shims; `feature --status` retains the complete ready list. It does not infer consent from records or automatically execute stored commands. Supervision remains a separate project/session choice.

Legacy intake records remain schema 1 until a plan is added. Plan tracking uses feature-envelope schema 2 with an `implementation` object containing `revision`, `basis_sha256`, `plan`, `approvals`, `tasks`, `verification` and `events`. This is a feature-document upgrade, not a project-pin migration. Older toolkits/starters cannot read that schema. Use the current shared starter or explicitly migrate portable starters with `agents-monitor update .`; `feature_plan_context.py` is included in newly generated starters. Existing project preferences/pins remain unchanged.

Successful status reads report `status: inspected`; writes report `saved`; mutation previews report `planned`. All exit 0 for a valid operation, even when `progress.phase` still needs approval, verification or acceptance. Invalid data, prohibited transitions and unsafe writes exit 1. `progress.phase` is one of `intake`, `needs_reconciliation`, `needs_approval`, `ready`, `in_progress`, `blocked`, `needs_verification`, `needs_acceptance` or `accepted`. Inspect `pending_approvals`, `ready_tasks`, task details and check freshness rather than equating exit 0 with feature completion. All recorder results report zero model calls/check executions and unchanged project pins.
