<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Shared Quota, Context, and Checkpoint Monitor

The monitor adds account-wide admission control, a separate conversation-context hook, and mechanical recovery saving to the existing [launcher](guardian-launcher.md). It implements the accepted [quota/checkpoint design](design/guardian-quota-checkpoint-proposal.md) using Python 3.11+ standard-library file locking and process control on Linux and Windows (see the launcher guide's platform notes). It makes no model call to evaluate thresholds, save state, or perform Git preservation.

Monitoring is opt-in per consuming project. This template repository does not install a user service or silently bind the current chat. A configured foreground watcher must remain running for automatic provider refreshes. The launcher independently reads shared gates and enforces interruption; it does not wait on a network quota query in its supervision loop.

The [session startup flow](supervision-startup.md) now asks for supervision consent in the chat after the LLM loads project context. `supervision_startup` records `enabled`, `disabled`, `later`, or an explicit per-session `ask` policy; missing/null choices also prompt once per new session. It does not replace the configuration below or adopt an existing interactive client. A saved opt-in is not proof of an active watcher or registered-run coverage.

## Configure a Consuming Project

Initialize its existing controller ledger first, using an explicit execution policy. Exclude `.agent-runtime/` from version control. Keep host-private state and provider credentials out of tracked recovery documents.

Copy [the binding example](../examples/guardian/monitor-binding.json) to a private local configuration file. Replace the registry path with an explicit absolute path shared by all cooperating projects on this host for the same provider account. Choose the same opaque account scope in each binding. Rebind if authentication changes to another account. The account label is a trusted host configuration, not independently verified authentication identity. Separate accounts must not reuse a scope or registry.

The binding grants concrete Git authority through `git.commit`, `git.push`, `git.remote`, and `git.branch`. The example grants neither commit nor push: set them to true only when the project's existing user authority permits checkpoint/WIP commits and the selected remote/branch. Push requires commit authority. These fields do not override repository rules, approval policies, or host sandbox permissions. Existing staged changes block automatic commits until reconciled.

This version has one account binding per consuming-project ledger. A Codex binding refuses Claude runtime plans rather than applying unrelated ChatGPT quota to them. An external host is responsible for supplying the actual selected runtime's account observations. Simultaneous protection of multiple provider accounts in one project needs a host integration or separate execution ledgers; it is not inferred from the presence of both native adapter directories.

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project configure-monitor --input /private/path/binding.json
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project save-work --input /private/path/resume-record.json
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project refresh-quota
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project watch-monitor
```

Run model tasks through the separate `launch` interface while the watcher remains active. `watch-monitor` runs in the foreground until interrupted; `--ticks N` bounds it for operational checks. It prints stage/receipt changes rather than a transcript every tick. Multiple project watchers share a transactional provider-read lease and due time. A provider failure is recorded with a delayed next attempt; it never starts a sign-in loop or purchases quota. One watcher is sufficient to refresh the shared account, but each enabled project's watcher or active launcher must participate for its own checkpoint handling.

The optional `guardian_monitor` answer in `PROJECT_CONFIG.md` stores the complete policy object from [the policy example](../examples/guardian/monitor-policy.json), not private account paths. `configure-monitor --input ... --from-project` uses that saved policy with the private binding. Changing saved preferences does not silently rebind a running watcher; explicitly reconfigure/restart the affected project. Participating bindings must use the same shared account policy. This version rejects conflicting policies rather than letting one project lower another project's reserve; an account-wide policy migration must preserve existing gates and reconcile participating projects. The initializer validates the optional preference but installs no watcher or shared registry.

## Quota and Context Signals

The live `codex` reader starts a bounded local app-server transport and sends only `initialize`, `initialized`, and `account/rateLimits/read`. Its total request deadline is 20 seconds; output is bounded. It starts no thread or model turn, reads no raw credential file, and requests no quota reset, credit purchase, or account change. See the [official app-server reference](https://learn.chatgpt.com/docs/app-server).

The execution host must permit the provider's normal startup/runtime writes. An isolated tool command with a read-only runtime can close the transport before initialization; a detached watcher may also be removed when that command's host exits. Run the provider/watcher on an explicitly authorized persistent host and verify subsequent independent status observations. The reader classifies bounded startup diagnostics without copying stderr or credentials into metadata. `refresh-quota` includes the saved `poll_error` and exits 2 for a failed poll or unobserved `UNKNOWN` quota. It never resets gates/counters or treats exit 0 from a launcher as available quota. See [host requirements and owner-lock diagnostics](project-operations.md#persistent-host-and-provider-permissions).

Provider window position is not assumed: the reader retains returned durations, reset times, and metered bucket identifiers. Windows of at least 10,080 minutes use the weekly policy; shorter windows use the short-window policy. All returned windows constrain admission. Unknown model-to-bucket mappings are handled conservatively by checking every returned bucket. A weekly-only account does not get an invented short window. Once observed, a disappearing bucket/window is unknown and inhibits work until capabilities are reconciled; it does not grant a free allowance. Plan/capability migration is not automatic.

An `external` binding accepts normalized observations from a trusted provider host without pretending to have a native Claude quota reader. Supply a current sample through:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project observe-quota --input /private/path/current-quota.json --fresh
```

The sample contains exactly `v: 1`, a positive monotonically increasing `sequence`, boolean `exhausted`, and up to sixteen `windows`. Each window contains `bucket`, `duration_minutes`, `resets_at` as Unix seconds, and `used_percent`. The complete sample is bounded to 8 KiB. `--fresh` asserts a current trusted observation, not permission to replay old data. Duplicate or out-of-order external sequences never renew freshness. An external producer must retain sequence continuity or deliberately reconcile its restart. Successful Codex reads receive a registry-allocated sequence under their current poll lease, independent of wall-clock changes. Receiver monotonic time and boot identity establish local freshness. Source labels and scope names are not authentication.

Context is a separate, project-local host hook:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project observe-context --session conversation-id --sequence 1 --remaining 28
```

Supply actual remaining context percentage, never cumulative session token totals or an account quota percentage. Context observations expire after 120 seconds. A new conversation ID does not clear a previously triggered context gate without explicit reconciliation. This monitor hook has no automatic provider observation feed. The optional [Codex native source](codex-native-context.md) supplies versioned active-context reports for owned turns and the boundary compaction cycle, but does not populate or renew this hook; Claude still needs a consuming-host telemetry source. With `context_required: false`, missing context is reported unknown while quota protection remains active. Set it true only when a host adapter supplies fresh usable observations; otherwise admission remains closed. A required context signal that expires also stops active work. The hook must be integrated by the consuming host to protect its current conversation; the toolkit cannot meter this coordinating chat automatically.

## Starting Policy and Shared Reserves

Percentages mean remaining allowance:

| Stage | Short quota | Weekly quota | Conversation context |
| --- | --- | --- | --- |
| Prepare | 30% | 25% | 30% |
| Checkpoint | 20% | 15% | 20% |
| Emergency | 10% | 10% | 10% |

Preparation is an observable early warning for the coordinator to refresh its rolling handoff and avoid long/new parallel work. This increment does not estimate task complexity or automatically summarize a conversation. The checkpoint stage blocks all new registered assignments and all fresh launcher claims, including guardian/recovery calls; it never resets work-item counters or acceptance rules.

Account usage includes other projects and devices. The registry retains at most 32 snapshots and derives a conservative maximum observed drain rate only after three samples spanning at least 30 seconds within one bucket/duration/reset epoch. It is an estimate, not a statistical p95 or guaranteed accounting rate. The checkpoint reserve is the larger of the configured floor and that rate multiplied by closure/observation time, plus measurement margin and a per-active-project burst margin. Active cooperating project leases expire after 120 seconds without renewal. Unknown external work is reflected through account observations but cannot be enumerated, stopped, or exclusively reserved by this toolkit.

The example polls every 60 seconds normally, 30 in preparation, and 15 after a checkpoint gate. After two missed expected intervals, new admission is closed; after the additional 60-second grace, active work is stopped. Unknown initial state, a clock/boot mismatch, disappeared windows, or unavailable registry conservatively closes admission. Provider-reported exhaustion or an emergency signal interrupts owned execution immediately. Observed quota changes, network delays, and other devices prevent an exact hard percentage cap.

`drain_seconds` permits an already authorized active task to finish within a bounded remaining interval after checkpoint pressure; the example uses zero for immediate preservation. It must not exceed `closure_seconds`, and emergency pressure skips it. No new implementation or model turn is launched to finish a checkpoint. Existing per-run/progress limits continue to apply.

## Durable Work and Git Preservation

Use [the resume-record example](../examples/guardian/resume-record.json) as a schema, supplying task, phase, unfinished work, next action and validation status in the selected documentation language, and explicit `owned_paths`. Keep it current at meaningful assignment and handoff boundaries through `save-work`; no extra model turn is required per heartbeat. The record is limited to 16 KiB and 64 file paths. It is the source of semantic recovery information: an emergency fallback cannot reconstruct decisions never recorded.

At interruption, the launcher first stops its own process group and records an interrupted run. The watcher or last finished launcher then performs one automatic checkpoint attempt for that incident. It waits while any locally supervised execution remains claimed/running. A crashed or orphaned claim needs reconciliation; the monitor does not kill a reused PID from an old record or commit while a writer might still be active.

The deterministic writer saves `docs/operations/guardian/RESUME.md` and matching managed blocks in both `AGENTS.md` and `CLAUDE.md`. It creates a thin Claude bridge if absent and preserves surrounding instructions. The summaries contain the current task, unfinished phase, validation status, next action, checkpoint ID, and base revision. The canonical record adds the trigger, recent run states, branch, and bounded Git change list. No semantic record produces an explicit unknown-work fallback, never an invented completion claim.

A durable phase journal and atomic file replacement support recovery from partially written entry points. New user edits after an interruption are preserved and block automatic overwriting. A checkpoint ID connects the tracked state with its commit; a commit cannot contain its own final hash. The local runtime journal records the actual resulting commit and verified remote receipt.

Authorized Git saving uses a checkpoint commit, stages only declared owned files plus the three recovery files, and preserves unrelated work. Existing staged changes, branch mismatch, hooks, permissions, or command failures can block the Git step while saved files remain local. A push is attempted once and verified with `ls-remote`. No force push or merge is attempted. Automatic failures are retained instead of retried each watcher tick. Configured Git hooks still run under their existing authority; they are outside the monitor's model-call guarantee.

When initialization excludes untracked `AGENTS.md` and `CLAUDE.md`, their managed checkpoint blocks remain local; Git preservation skips those two instruction bridges and commits the canonical `docs/operations/guardian/RESUME.md` with the declared work. Already tracked instructions are still included. Ignored declared work or an ignored canonical recovery record blocks the Git step for reconciliation; the writer never force-adds excluded files.

After examining a failure, the coordinator can explicitly retry the same journal without creating another checkpoint commit:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project checkpoint --reason 'reconcile the saved checkpoint after resolving the recorded Git failure'
```

That command is explicit mechanical preservation, not a model invocation. A post-commit crash is reconciled through the checkpoint trailer before another commit is considered. Preserve the ledger/journal; deleting them loses counters and recovery receipts. Raw runtime logs, private binding files, and provider credentials are not staged by the checkpoint writer.

## Resume and Operational Limits

Inspect first:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project inspect-monitor
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project show-work
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project inspect
```

Account checkpoint gates remain latched across restarts and a provider reset. To reopen account admission, provide two healthy fresh observations in the same recovered reset epoch, separated by at least 30 seconds and at least five percentage points above the effective checkpoint threshold. Then reconcile the work and invoke `resume-quota --reconciled`. When context capacity caused a gate, provide a fresh healthy host observation and invoke `resume-context --context-session conversation-id`. Finally use `resume-project --reconciled` for each suspended project after checking its files, outstanding verification, and Git receipt. New chats and quota resets never reset launch counters or imply accepted work.

This is cooperating single-host foreground supervision, not an installed daemon or a multi-host quota reservation service. It does not guarantee preservation of unsaved in-memory decisions, cancellation of remote/provider-side work, timely remote access, or a successful push despite host failures. External consumers can exhaust quota between samples. Mechanical preservation does not require further model access, but host/file/Git access must remain available.

## Verification

Run `python3 -m unittest discover -s test -v` and `python3 scripts/validate_adapters.py`. Tests use simulated snapshots, a fake app-server that permits no turn methods, fake model processes, and real temporary local Git remotes. They cover shared gates, dynamic burn, stale and missing windows, replay, reset hysteresis, context separation, active interruption, matching entry-point state, partial-write recovery, unrelated/staged work, failed push retention, explicit retry, and remote revision verification. No live account quota read or new model invocation was used to validate this increment.

The [lifecycle integration test](guardian-lifecycle-validation.md) also connects interruption, verified checkpoint push, fresh-process continuation, preserved findings and counters, and explicit final verification across public CLI invocations.

## Optional Compaction

The [compaction protocol](guardian-compaction.md) can request earlier recovery at 70% occupied context for the coordinator and 75% for specialists. The existing 20%-remaining checkpoint stays at 80% occupied. Any blocked compaction session also gates admission; retire it only after reconciling incomplete work and meeting its role-specific continuation requirements. Host measurements and semantic revalidation remain required. Automatic file/Git preservation still requires this monitor binding; configuration alone starts no watcher.

The [Codex App Server adapter](codex-host-adapter.md) can request a project checkpoint on native transport failure or unvalidated compaction. It uses the same writer-safe saving path. Its accounting events do not automatically feed the context hook.

## Managed Watcher Commands

The installed `agents-monitor doctor/status` and `supervision start/status/stop` commands provide explicit process ownership and distinguish saved configuration from a fresh heartbeat. They reuse this monitor, quota admission and checkpoint logic; they do not adopt interactive clients or grant model/Git authority. See [operations](project-operations.md) for prerequisites, external telemetry, cooperative shutdown and stale-process recovery.
