<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Guardian Launcher

The default `exec` transport of the foreground launcher executes an explicitly reserved runtime plan in a fresh Codex CLI or Claude Code process. It applies the requested profile, emits host liveness observations without extra model turns, and stops its child process tree when a run or verified-progress deadline expires. It uses Python 3.11+ standard-library modules on Linux and Windows (see [Platforms](#platforms)).

## Before Execution

Use an initialized consuming project with its saved `PROJECT_CONFIG.md`, shared role instructions, documentation rules, and appropriate `.agent-runtime/` Git exclusion. The coordinator must supply a concrete task, authorized write paths, governing design and dependency revisions, prerequisite approvals, and acceptance criteria. Required instruction files are checked for existence; their meaning, current revisions, independent review, and write ownership remain coordinator checks. The launcher does not provide per-role filesystem isolation or infer design approval from registration.

Install and authenticate the selected CLI separately. Configure explicit controller allowances and authorized routing profiles following the [controller](guardian-controller.md) and [routing](guardian-routing.md) guides. The example model identifier is a placeholder; replace it with a supported account-specific choice before using an explicit profile. An inherited profile leaves model and effort selection to that separate CLI's configuration; it does not inherit the coordinating chat's runtime settings.

After planning one assignment, execute it explicitly:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project launch --run run-id --task /path/to/task.txt --evidence docs/operations/guardian/INCIDENT-001.md
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project show-execution --run run-id
```

The UTF-8 task file is limited to 16 KiB. `launch` can make paid model calls. Planning, adapter rendering, inspection, and the automated test suite do not. Neither the initializer nor an `inspect` call starts a launcher automatically. The command remains in the foreground; use Ctrl-C for an operator interruption.

## Provider Integration

Codex uses `exec --json`, `--sandbox workspace-write`, `approval_policy="never"`, and the task-specific adapter's developer instructions. Explicit profiles supply `--model` and `model_reasoning_effort` through configuration arguments. The configured sandbox remains enforced; permission requests are denied rather than automatically granted. See the [official CLI reference](https://learn.chatgpt.com/docs/cli/reference).

Claude Code uses `--print --output-format stream-json --verbose`, `--permission-mode manual`, `--permission-prompts none`, `--strict-mcp-config`, and the adapter's instruction body through `--append-system-prompt`. `--tools` retains the adapter's builtin tool list without automatically granting tool permissions; `--strict-mcp-config` keeps the operator's user-level MCP servers and claude.ai connectors out of the specialist. The declared `--evidence` paths, plus any `--write-scope` patterns (workspace-relative, gitignore style, at most eight, never under `.git`, `.agent-runtime`, `.claude`, or `.codex`), become the only command-line file-write rules (`--allowedTools "Edit(<path>)" "Write(<path>)"`), so the write authorization travels with the assignment and does not depend on the workspace having accepted Claude Code's trust dialog, which otherwise discards project `permissions.allow` entries. Evidence paths are hashed and verified; write scopes are explicit coordinator authority for implementers and testers that must edit several files (for example `--write-scope "ServiceLayer/Source/Feature/**"`) and are recorded on the observation. Codex keeps its own workspace-write sandbox, which scopes neither widen nor narrow. Explicit profiles supply `--model` and `--effort`. Existing permission rules still apply; requests requiring an unavailable person are denied. A result listing permission denials is marked failed. The permission-prompt flag requires Claude Code 2.1.259 or later; an unsupported flag causes a recorded failure, with no automatic retry. See the [official programmatic execution guide](https://code.claude.com/docs/en/headless).

Both integrations use argument arrays, stdin task input, a fresh process, and no resume or provider fallback flags. They load the role's instruction body for this invocation without installing native agent definitions or modifying shared provider configuration. Existing host configuration, hooks, and integrations can still affect behavior. Native named-subagent discovery remains a separate unverified capability. Role instructions prohibit further delegation, commits, pushes, and self-approval; these are instruction boundaries, not a command authorization firewall.

## Observations and Limits

The immutable routing plan remains a record of selection, with `runtime_execution: NOT_RUN`. `show-execution` supplies the separate mutable launch observation. A transactional claim permits one process attempt per reservation; creation failures consume that attempt. Retrying needs a new counted plan. A stale routing policy or missing required instruction file fails before claiming execution. CLI launches also check for drift in project-owned routing preferences.

While supervising its child, the launcher updates the latest runner pulse at most every 30 seconds, or sooner for shorter configured windows. Pulses do not append history, invoke a model, or confirm progress. Provider text, tool events, and reported token use do not renew progress. The coordinator can submit milestones and `confirm-progress` through the existing CLI after examining actual evidence. Without confirmed evidence, even a busy process reaches `progress_seconds`. Choose suitable windows before starting long operations; there are no automatic long-tool exemptions.

`run_seconds` is measured from the original reservation and never extended by progress. The runner stops its child group at either deadline, when the ledger becomes terminal, on excessive output, or on operator interruption. It sends TERM and escalates to KILL after at most one second for its direct child. Polling, OS scheduling, and ledger contention can delay enforcement; this is not a hard real-time guarantee. It does not cancel arbitrary external PIDs, remote jobs, detached sessions, or provider-side requests already accepted. Cancellation is not a hard billing cap.

A successful provider terminal event plus exit code zero yields an unverified `COMPLETED` claim. Missing terminal events, nonzero exits, provider errors, and permission denials fail. A timeout yields `INTERRUPTED`. Neither exit status nor a successful response accepts evidence, passes an audit, resolves findings, or approves a design. Use the existing explicit completion verification procedure. The CLI returns zero only for an unverified successful execution and one for failed or interrupted execution.

## Final Evidence and Completion Acceptance

Declare expected output files with repeated `--evidence` arguments. Paths are relative to the workspace and identify final outputs, not unchanged governing inputs. The launcher passes the normalized paths in the task input but grants no additional write permissions. Without declarations, previous behavior is preserved: a successful process can report completion, but no final milestone is collected automatically.

Before claiming a process attempt, the launcher validates up to eight unique paths, rejects absolute paths, traversal, hidden files and symlink components, and hashes existing files to establish a baseline. Missing outputs are permitted at this stage. Each existing or final artifact is limited to 2 MiB, and the complete terminal event must fit 2 KiB. Invalid declarations fail before launching a model. Declare a short report rather than a large transcript.

After a successful process exits and its owned process group is stopped, every declared output must exist and have different bytes from its baseline, or be newly created. Missing, unchanged, oversized, or symlink outputs turn the local result into `FAILED` with a `final_evidence_error`; a provider success alone cannot satisfy the declared output contract. Failed and interrupted processes retain partial files locally but do not automatically attach a successful final-evidence milestone.

Valid artifacts are hashed and attached to the same `COMPLETED` state event through `activity_id: final-artifacts` and `evidence_refs`. The controller stores this final milestone and terminal state atomically, using its reserved terminal evidence slot even when routine milestone history is full or rate-limited. The launcher does not append evidence to a previously terminal run or reopen it. `terminal_delivery: ALREADY_TERMINAL` requires reconciliation of the existing ledger state; it supplies no new final milestone.

The execution observation contains `initial_evidence`, `final_evidence`, and `final_evidence_sequence`. `terminal_delivery: DELIVERED` indicates the event and observation committed together. Capturing hashes never confirms semantic progress, resolves findings, or accepts a handoff. After inspecting the actual report and acceptance criteria, the coordinator uses the returned sequence with `confirm-progress`, then names every verified criterion with `accept-completion`:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project confirm-progress --run run-id --sequence "$FINAL_EVIDENCE_SEQUENCE" --outcome incident-diagnosis-verified --verifier coordinator
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project accept-completion --run run-id --verifier coordinator --criterion 'The exact criterion registered in the assignment'
```

Set `FINAL_EVIDENCE_SEQUENCE` to the observed value before using this example. Repeat `--criterion` for all registered criteria. The reporting agent cannot verify itself. Changed artifacts fail hash verification; duplicate outcomes or reused content do not establish new progress. Acceptance requires confirmation of the latest milestone and rechecks its current artifact hashes: an earlier verified interim report cannot substitute for an unverified final report, and a report changed after confirmation cannot be accepted using the old verification. A verified evidence hash alone does not prove that every criterion was met: the coordinator must examine them. Acceptance still does not approve a design. The launch observation's `acceptance: UNVERIFIED` records its launch-time claim; consult controller inspection for subsequent acceptance.

Requested model and effort remain separate from observed settings. Claude's initialization event can report its resolved model. Effort remains unknown because this integration has no authoritative observation for it; Codex settings also remain unknown when its stream does not report them. Missing usage and cost remain null. Only nonnegative integer token counters and finite reported costs are retained. Usage describes the last provider terminal event, not a verified total across turns, attempts, or billing. No automatic token or monetary cap is claimed.

## Storage, Restart, and Verification

Execution claims and observations are stored in an additive SQLite table, alongside the existing controller ledger. Each attempt has a directory named by the SHA-256 of its run ID under `.agent-runtime/guardian/executions/`. It retains task input, raw stdout/stderr, and `result.json`. Protect these local files as project-sensitive material. Combined stdout/stderr retention is bounded to 64 MiB per attempt; stdout JSON lines are limited to 1 MiB, because a Claude `exec` stream carries whole tool results (one `Read` of a large file) in a single line, as the third live Claude attempt showed. Output flooding still stops the run. Launch allowances bound attempt counts within a work lineage; operators must manage long-term storage across work items.

The final observation and captured hashes are retained locally before terminal delivery to the ledger. This first copy has `terminal_delivery: PENDING` and no final evidence sequence. Successful delivery commits the milestone, terminal state, and execution observation in one transaction, then updates `result.json`. If delivery fails, inspect the retained copy and reconcile the actual process state before recording a terminal event with its captured evidence. There is no automatic replay. A disk failure after the ledger commit can leave the local copy pending; inspect the ledger before any reconciliation. A launcher crash or host restart leaves its claim consumed; this version has no durable daemon, orphan adoption, remote cancellation endpoint, or automatic crash reconciliation. Establish that the old process has ended before reserving a replacement. Never delete claims to reclaim allowance or kill a reused PID based on an old observation.

`Controller.inspect()` continues to describe the controller's checkpoint interface and unknown aggregate metering. `show-execution` describes the attached foreground process observation. It does not make every registered run continuously supervised. Guardian diagnosis and recovery remain explicit coordinator actions within reserved allowances.

### Validation

Run `python3 -m unittest discover -s test -v`. Launcher tests execute fake local CLIs to exercise argument selection, persisted claims, provider failures, permission denials, unknown metering, heartbeat without progress, process deadlines, output bounds, final artifact collection, terminal delivery failure, and explicit confirmation/acceptance across CLI processes. They do not invoke real models. The original [Codex CLI smoke test](guardian-live-validation.md) preceded final evidence collection. Later [Codex App Server](codex-host-live-validation.md), [native context reporting](codex-native-context-live-validation.md) and [Claude exec](claude-exec-live-validation.md) trials independently verified and accepted declared reports. [Claude host attempts](claude-host-live-validation.md) verified cooperative interruption at live deadlines, including productive model/tool work; successful host completion remains pending. Native named-agent discovery, independent full-context metering, the full live compaction/continuation cycle and automatic crash recovery remain unverified.

## Platforms

The launcher, monitor, quota reader, and host bridge keep every platform-specific primitive in `src/guardian/compat.py`; the supervision logic is shared. POSIX behavior is the original process-group implementation. Windows differences:

- Cancellation stops the owned child tree with `taskkill /T /F` instead of signalling a session. There is no graceful TERM phase, and descendants that already re-parented are outside the tree and cannot be found.
- Interrupting a foreground `launch` from another process uses Ctrl+Break (`CTRL_BREAK_EVENT`), which the CLI maps to the same `operator_interrupt` outcome as Ctrl+C. It requires an attached console.
- Executables named without a path honor `PATHEXT` (so npm `.cmd` shims resolve), and a `.py` entry runs under the current interpreter because shebangs are ignored.
- The checkpoint lock uses `msvcrt.locking`; directory `fsync` after an atomic rename is skipped.
- Ledger clocks are scoped to the OS boot through the prefetcher `BootId`, so CLI invocations across processes share one clock scope as on Linux.

The App Server bridge is interrupted through a cooperative stop file rather than a signal on every platform; see the [host adapter guide](codex-host-adapter.md). Fake-process tests cover both platforms. One [live Claude Code exec validation](claude-exec-live-validation.md) completed on Windows; live Codex execution on Windows is not recorded.

## Optional Host Transport

`launch --transport host` selects the provider's host bridge: the [Codex App Server adapter](codex-host-adapter.md) for Codex plans (`--transport app-server` remains its alias) or the [Claude stream host adapter](claude-host-adapter.md) for Claude plans. Both retain the same claims, supervision, and evidence checks, write their bounded summary under `native_host:<run-id>`, and are interrupted through the cooperative stop file. The Codex adapter has fake-server validation and one [authenticated smoke invocation](codex-host-live-validation.md); the Claude adapter has fake-server coverage and interrupted [live attempts](claude-host-live-validation.md), with successful host completion still pending. Both request checkpoint on unconfirmed native compaction and do not meter this conversation or establish access beyond tested invocations. Default execution remains `--transport exec`.

For Codex host plans, the optional [`--compaction-host` cycle](codex-automatic-compaction.md) connects trusted host boundary measurements, durable handoff validation, explicit native compaction, semantic revalidation and bounded continuation in the same counted run. It requires a cooperating local host. The complete cycle is simulated end to end; the optional [`--context-source codex-native` report](codex-native-context.md) has separate [live validation](codex-native-context-live-validation.md), with independent full-context metering and real compaction/continuation still pending.

## Cooperative Operator Interruption

An owned foreground launcher also accepts `.agent-runtime/guardian/executions/<run-digest>/launcher-interrupt.request`. The trusted coordinator can write it through `guardian.compat.request_stop(directory, reason, launcher=True)`. The launcher polls it, records `operator_interrupt`, stops only its owned process tree and preserves terminal evidence. This is separate from a native bridge interrupt request. It permits deterministic interruption in service/CI hosts without an attached Windows console; it neither adopts outside processes nor resets launch or recovery allowances.
