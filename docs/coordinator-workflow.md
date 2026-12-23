<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Coordinator Workflow in a Consuming Project

How to run design-first, delegated work in a project that was initialized from this toolkit, from a Claude Code session opened **inside that project**. The toolkit repository itself stays closed; every command references it by absolute path. The worked example is `C:\Dev\GitRepos\machine-application` on Windows; replace paths for other projects or hosts.

Status of the mechanisms used here: the `exec` transport is verified live on Windows with Claude Code ([record](claude-exec-live-validation.md)); the `host` transport has fake coverage and interrupted live attempts on Windows and [Linux](claude-host-live-validation.md). Nothing in this guide accepts work or approves designs automatically.

For an incremental feature, first use [feature intake](feature-workflow.md) and [implementation-plan tracking](feature-plans.md) to preserve scope, task dependencies, review decisions and verification artifacts. These records supplement the governing requirements/HLD/LLDs and the guardian ledger; they neither replace specialist role ownership nor launch or accept a guardian assignment. Record actual approvals and evidence at each layer, and obtain explicit user acceptance of the verified feature delivery.

## 1. Two Sessions, Two Roles

| Session | Where | Role |
| --- | --- | --- |
| Project session | Claude Code opened in the project root | **Coordinator**: prepares tasks, launches specialists, reads their outputs, records verification and approval evidence, commits per policy. Never implements the delegated work itself while a specialist owns it. |
| Specialist process | `claude -p` child started by `guardian.py launch` | One bounded role (`requirements-auditor`, `hld-architect`, `hld-auditor`, `lld-architect`, `lld-auditor`, `implementer`, `tester`, `mutation-tester`, `code-reviewer`, or `guardian`) with the role instructions, write access only to declared paths, no permission prompts, no MCP servers, one turn. `requirements-analyst` is the exception: its interview needs the user, so the coordinator session adopts that role instead of launching a child, which can only queue questions. |

Both run on the same account. The project's cost policy decides concurrency; the example project allows one specialist at a time.

The project session knows the rules because `CLAUDE.md` points to root `AGENTS.md` and `PROJECT_CONFIG.md`; the saved JSON block there is the authoritative configuration (approval authorities, verification checks, branch/commit/push policy, native tools, routing).

## 2. One-Time Setup Recap

Done once per project (see the [bootstrap CLI guide](../rules/bootstrap-cli.md)):

```powershell
$T = "C:\Dev\GitRepos\agent-project-template"
python $T\scripts\initialize_project.py configure --target . --answers answers.json
python $T\scripts\initialize_project.py apply --target . --dry-run
python $T\scripts\initialize_project.py apply --target .
python $T\scripts\guardian.py --workspace . init --policy docs\agents\guardian-policy.json
python $T\scripts\guardian.py --workspace . configure-routing --from-project
```

Add `.agent-runtime/` to `.gitignore`; it holds the SQLite ledger and per-run output and must never be committed. If the saved routing in `PROJECT_CONFIG.md` changes later, rerun `configure-routing --from-project`; planning refuses stale ledgers until then.

Keep task briefs and assignment files in the repository so they are reviewable, for example under `docs/agents/tasks/` (`<ticket>-hld.task.txt`, `<ticket>-hld.assignment.json`). They are inputs, not records of completion.

## 3. The Design-First Cycle

| Step | Role | Reads | Produces (`--evidence`) | Write scope | Gate before the next step |
| --- | --- | --- | --- | --- | --- |
| 1a | `requirements-analyst` (in the coordinator session) | ticket brief, `AGENTS.md`, `docs/agents/*`, `PROJECT_CONFIG.md`, current requirements | `docs/design/requirements.md` | that file | every in-scope area has an acceptance criterion; one question asked per turn |
| 1b | `requirements-auditor` | the exact requirements revision | `docs/audits/AUDIT-<nnn>-<feature>-requirements.md` | none | audit `PASS` with no open required findings, then the configured HLD authority approves the requirements |
| 1 | `hld-architect` | approved requirements, ticket brief, `AGENTS.md`, `docs/agents/*`, existing code and docs | `docs/design/HLD-<feature>.md` (or a section of `docs/design/HLD.md`) | none beyond evidence | coordinator inspects the document |
| 2 | `hld-auditor` | the exact HLD revision | `docs/audits/AUDIT-<nnn>-<feature>-hld.md` | none | audit `PASS` with no open required findings |
| 3 | configured HLD authority (`user` in the example) | audit + HLD | approval recorded in the HLD status block (authority, date, revision hash, audit ID) | — | `Approved` |
| 4 | `lld-architect` | approved HLD | `docs/design/lld/LLD-<nn>-<feature>.md`, ADRs if needed | none | coordinator inspects |
| 5 | `lld-auditor` | exact LLD revision and its dependencies | `docs/audits/AUDIT-<nnn>-<feature>-lld.md` | none | audit `PASS` |
| 6 | configured LLD authority | audit + LLD | approval in the LLD status block | — | `Approved` |
| 7 | `implementer` | approved LLD | changed source files (list the key ones as evidence) | `--write-scope "<Domain>/Source/<area>/**"` | project verification checks pass |
| 8 | `tester` | approved LLD, implementation | test files and a test report | `--write-scope "<Domain>/Source/UnitTests/**"` | checks pass; independent of the implementer's context |
| 9 | mutation-tester, when required for critical changes or requested | passing baseline, exact code/tests, approved contracts | assigned mutation report and isolated evidence | report and disposable mutation paths only | required findings independently resolved; incomplete review is not a pass |
| 10 | code-reviewer | exact candidate/target, code, tests, contracts and docs | durable review comments, finding closure evidence and verdict | assigned review/evidence only | current PASS, no unresolved findings, matching code/documentation |
| 11 | coordinator | reviewed candidate and passing checks | integrate through Gitflow under saved Git policy | — | independent review plus project approval and acceptance policies |

Mutation review follows the [mutation-testing guide](mutation-testing.md): the tester owns test improvements, the mutation-tester verifies them independently, and the coordinator records acceptance. Existing routing policies need an explicit route for the new optional role before a launch.

Auditors never share a context with the author they audit; each launch is a fresh process by construction. An audit verdict and a design approval are two different acts: the auditor writes the verdict, the configured authority approves, and the coordinator records both.

## 4. Per-Assignment Procedure

### 4.1 Task brief

A UTF-8 text file, at most 16 KiB, that states: the ticket and goal, the governing documents to read first, the exact files to produce, the limits (no commits, no pushes, no delegation, no other models, stop after the deliverable), and the acceptance criteria in the same words as the assignment. Specialists only see this brief, the role instructions, and the project files; they do not see the coordinator's conversation.

### 4.2 Assignment file

```json
{
  "work_item_id": "PT-1234",
  "scope_key": "pt-1234:feature-name",
  "task_id": "pt-1234-hld",
  "run_id": "pt-1234-hld-run-001",
  "agent_id": "pt-1234-hld-architect",
  "role": "hld-architect",
  "category": "work",
  "target_revision": "<sha256 of the task brief, or the Git commit the work is based on>",
  "dependency_revisions": {},
  "acceptance_criteria": [
    "HLD-<feature>.md exists, follows docs/documentation-rules.md, and states requirements, interfaces, and open decisions for <feature>."
  ]
}
```

- `work_item_id` groups every launch of one piece of work; launch and review budgets count per work item (`max_launches` in the policy, 8 in the example; `reserved_review` and `reserved_recovery` keep slots for audits and recoveries).
- `run_id` must be new for every launch; a consumed reservation is never reused, even after a failure.
- `category`: `work` for architects, implementer, tester; `review` for auditors; `guardian` and `recovery` only through their dedicated flows.
- `target_revision`: an immutable identifier of what the role works on. Use the Git commit for implementers and testers; use the SHA-256 of the brief or of the governing design for architects and auditors. `dependency_revisions` names the approved documents the role depends on (`{"HLD": "<hash>"}`), which `accept-completion` later checks for the dependent run.
- `acceptance_criteria`: exact strings; `accept-completion` requires every one of them to be named back.

Compute a hash in PowerShell with `(Get-FileHash -Algorithm SHA256 file).Hash.ToLower()`.

### 4.3 Plan and launch

```powershell
$G = "python C:\Dev\GitRepos\agent-project-template\scripts\guardian.py --workspace ."
& $G plan-runtime --assignment docs\agents\tasks\pt-1234-hld.assignment.json --task-class default
& $G launch --run pt-1234-hld-run-001 --task docs\agents\tasks\pt-1234-hld.task.txt `
            --transport exec --evidence docs/design/HLD-feature.md
```

- `plan-runtime` selects the routed profile, registers the assignment, and consumes one launch reservation atomically; it prints the immutable plan. Nothing runs yet.
- `launch` renders the role adapter, verifies the required instruction files, claims the run, starts the child, pulses liveness into the ledger, enforces `run_seconds` and `progress_seconds`, and stops the process tree at the deadline. It prints the observation JSON and exits 1 unless the state is `COMPLETED`.
- `--evidence` (up to eight workspace-relative files): the only files hashed before and after; each must be created or changed by the run. For Claude they are also the write authorization.
- `--write-scope` (up to eight gitignore-style patterns): extra edit authority for implementers and testers, recorded on the observation, not hashed.
- `--transport host` is available for Claude but not yet live-verified; keep `exec` until the [adapter guide](claude-host-adapter.md) records a completed run.

### 4.4 Read the observation

Key fields of the printed JSON (also `show-execution --run <id>` later):

| Field | Meaning |
| --- | --- |
| `state` | `COMPLETED` (provider result success, no denials, evidence changed), `FAILED`, or `INTERRUPTED` |
| `reason` | `provider_result`, `missing_or_failed_result`, `final_evidence_error`, `run_timeout`, `progress_timeout`, `output_limit`, `host_checkpoint`, `operator_interrupt`, ... |
| `confirmed.model` | model reported by the CLI, not the requested profile |
| `usage`, `cost_usd` | CLI-reported counters and estimate, not a verified bill |
| `final_evidence` / `final_evidence_sequence` | hashes of the declared outputs and the ledger event to confirm |
| `acceptance` | always `UNVERIFIED` until the coordinator acts |
| `output_directory` | `.agent-runtime/guardian/executions/<hash>/` with `prompt.json`, `stdout.jsonl`, `stderr.log`, `result.json` |

Then open the deliverable and read it. Compare it against the brief and the documentation rules; check the audit verdict logic if it is an audit; run the project's verification checks if it is code.

### 4.5 Record verification and acceptance

```powershell
& $G confirm-progress --run pt-1234-hld-run-001 --sequence <final_evidence_sequence> `
     --outcome "HLD read; sections complete; two open decisions listed" --verifier coordinator
& $G accept-completion --run pt-1234-hld-run-001 --verifier coordinator `
     --criterion "HLD-<feature>.md exists, follows docs/documentation-rules.md, and states requirements, interfaces, and open decisions for <feature>."
```

`confirm-progress` re-hashes the evidence; a file changed after the run invalidates it. `accept-completion` requires the confirmed final milestone, every criterion by exact text, and accepted dependencies; it returns `design_approved: false` on purpose. Design approval is recorded in the document's status block by the configured authority, following `docs/documentation-rules.md`.

To record a finding resolved by a later run, pass `--resolved-finding <fingerprint>` to `confirm-progress`; findings are registered by agents through `event --source agent` milestones and stay open until a verifier resolves them.

## 5. Failure Modes and Remedies

| Symptom | Cause | Remedy |
| --- | --- | --- |
| `FAILED`, `permission_denials` in `stdout.jsonl` | the specialist tried to write outside `--evidence`/`--write-scope`, or to run Bash | add the scope or evidence; the brief should name the exact outputs; new `run_id`, new `plan-runtime` |
| `FAILED`, `final_evidence_error: ... created or changed` | the declared output was not produced or is byte-identical | check the brief names the right path; the specialist may have written elsewhere |
| `INTERRUPTED`, `run_timeout` or `progress_timeout` | work exceeded the policy windows | split the task, or raise `run_seconds`/`progress_seconds` in the policy and `init` a new ledger only if the project agrees; never extend a running attempt |
| `Run already claimed` / `Only a reserved STARTING run can be launched` | reused `run_id` or launch after a prior claim | new `run_id`, `plan-runtime` again |
| `Project routing preferences changed` | `PROJECT_CONFIG.md` routing edited | `configure-routing --from-project` |
| `Quota/context admission is closed` | a checkpoint gate is latched (monitor, compaction, host failure) | `inspect-monitor`, reconcile, then `resume-project --reconciled` (and `resume-quota`/`retire-compaction` as applicable) |
| `Evidence changed` on confirm or accept | the file was edited after the run | decide: re-run, or register a new assignment for the revised work; terminal evidence is never rewritten |
| `Ignoring permissions.allow ... not trusted` in `stderr.log` | expected on untrusted workspaces | harmless; writes are granted through the command line |

Every failed launch still consumes its reservation. When `remaining_launches` for a work item reaches zero, the work item needs a new registration with a new `work_item_id` or an explicit policy decision; the ledger does not reset.

## 6. Budgets and Time

`docs/agents/guardian-policy.json` (copied from the toolkit example) in the worked project:

| Field | Value | Effect |
| --- | --- | --- |
| `max_launches` | 8 | launches per work item, all roles and attempts |
| `reserved_review` / `reserved_recovery` | 1 / 2 | slots that only review or recovery categories may consume |
| `max_guardian_calls` | 1 | diagnostic guardian launches per work item |
| `run_seconds` / `progress_seconds` | 1800 / 600 | hard wall clock per launch; stop when no verified progress for 10 minutes |
| `liveness_seconds` | 90 | pulse interval basis (pulses are not progress) |
| `milestone_interval_seconds` / `max_milestones_per_run` | 60 / 64 | rate and count limits for agent milestones |

Choose windows before a launch; the launcher never extends a running attempt.

## 7. Quota, Checkpoints, and Interruption

- Claude exposes no account quota API. If the project enables the monitor, feed `observe-quota --fresh` samples from a trusted source; otherwise the gates stay unknown and admission is open. The `host` transport parses the stream's `rate_limit_event`, but ingestion into the monitor is a pending increment.
- Operator interruption: Ctrl+C (or Ctrl+Break on Windows) in the terminal running `launch` records `operator_interrupt` and stops the tree.
- Automatic checkpoint commit/push requires an explicit monitor binding with Git authority and a current `save-work` record ([monitor guide](guardian-monitor.md)); without it, the coordinator preserves work by hand under the project's commit policy.

## 8. Worked Example: `machine-application`

Saved preferences: approvals by the user for HLD and LLD; task branches from `caligula`, merge only through merge requests; only the coordinator commits, after `logmake` build and domain tests plus clang-format, with `type(PT-####|PI3-###): subject`; push only on explicit instruction; Claude only, inherited profile, no escalation; one specialist at a time.

Typical first cycle for a ticket in the HAL:

1. Brief `docs/agents/tasks/<ticket>-hld.task.txt`: the behavior to add, the files that describe the current behavior (`CLAUDE.md` sections, existing drivers), output `docs/design/HLD-<feature>.md`, no code changes.
2. `plan-runtime` + `launch --transport exec --evidence docs/design/HLD-<feature>.md`.
3. Read the HLD; `confirm-progress`; `accept-completion`.
4. Auditor: brief naming the HLD hash; evidence `docs/audits/AUDIT-001-<feature>-hld.md`; `category: review`.
5. User approval recorded in the HLD; then LLD and its audit the same way.
6. Implementer: `--write-scope "HardwareAbstractionLayer/Source/Drivers/BASE_HIGH_68035723/**"` plus the main files as evidence; brief forbids editing generated Rhapsody code and requires model edits where applicable.
7. Tester: `--write-scope "HardwareAbstractionLayer/Source/UnitTests/**"`, evidence the new test file and a short report.
8. Coordinator runs `logmake` for the product, clang-format, reviews the diff, commits on the task branch; the user decides the merge request.

Opening prompt for the project session:

```
Act as coordinator per AGENTS.md and PROJECT_CONFIG.md. Ticket <PT-xxxx>: <description>. Main domain: <path>.
First prepare the hld-architect brief and assignment (evidence docs/design/HLD-<feature>.md), show them to me,
then run the cycle with the guardian toolkit (C:\Dev\GitRepos\agent-project-template\scripts\guardian.py --workspace .):
plan-runtime → launch --transport exec → I review → confirm-progress → accept-completion. One specialist at a time;
never launch without showing me the assignment.
```

## Gitflow and Code Review

Follow [the change workflow](git-workflow.md) for every change. Code-reviewer checks code against current documentation, leaves comments and independently verifies repairs before integration. Configure an explicit routing profile and compaction threshold before requesting those guardian operations for this role; legacy saved policies remain unchanged. A missing route or unavailable independent reviewer blocks integration, not a reason to self-approve.
