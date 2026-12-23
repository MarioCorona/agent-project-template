<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Project Operations and Troubleshooting

## Prepare Work in Existing Code

Use `agents-monitor feature . --dry-run --non-interactive` to preview a static inventory and unanswered feature questions without writing. `feature .` saves a resumable draft, and `start codex` / `start claude` read its active handoff automatically. Existing application code, instructions, configuration and toolkit pins are preserved. This flow does not require toolkit initialization or execute a baseline. See [the feature workflow](feature-workflow.md) for answer patches, inventory refresh, multiple plans, approval boundaries and recovery.

Use `feature . --plan FILE` to record reviewed task/check decomposition and `feature . --status` for read-only progress. Explicit reviews gate implementation; actual check artifacts gate task completion, and delivery acceptance is separate. A changed scope/policy needs `--plan FILE --revise --note REASON`; stale source/artifacts need fresh verification. Reopening a task as pending resets descendants and their check results while retaining event history. See [implementation plans](feature-plans.md) for complete schemas, file budgets, attestations and compatibility.

## Inspect Without Starting Anything

Run `agents-monitor doctor .` and `agents-monitor status .` in a consuming project. Doctor checks saved configuration, generated entry files, the exact toolkit pin, selected provider executables, ledger, binding, registry availability, watcher and pending file recovery. It exits `2` when attention is needed, including when optional monitoring is not configured. Status starts no model, creates no ledger, refreshes no quota and resets no counters. Reading SQLite can use its normal read-lock files.

Configuration and liveness are separate. A configured binding does not prove that the watcher runs. A fresh heartbeat does not prove available quota. `interactive_session_supervised: false` means that an ordinary provider client is not adopted by the guardian. Only registered guardian launches receive execution enforcement; reported active claims are ledger observations, not independent proof of each child's liveness.

## Own a Monitor Process

First configure the explicit controller policy and monitor binding described in [supervision setup](supervision-startup.md). Examples are not authorization. Account registry paths, quota sources and checkpoint Git authority remain explicit project decisions.

```sh
agents-monitor supervision start
agents-monitor supervision status
agents-monitor supervision stop
```

Start requires `supervision_startup=enabled`. After an explicitly accepted session offer, use `start --session-consent`; it saves no permanent consent. The watcher continues until stopped or the host exits. Stop it when that consenting session ends. Starting supervision calls no model; the configured monitor may read its telemetry source and apply its existing checkpoint/Git policy.

The installed process owns a kernel lock in `.agent-runtime/supervision/owner.lock`, an opaque token, PID, boot identity, monotonic heartbeat, `service.json` and `service.log`. New workers additionally hold `owner-<token>.lock`; status requires the corresponding held lock and a fresh heartbeat from the current boot. Legacy workers use the existing global owner lock. PID visibility is diagnostic, not sufficient liveness evidence: isolated execution hosts can reuse small PIDs or hide a persistent host's PID. Status exposes `owner_lock_held`, `pid_visible`, `ownership` and `observation_reason` without creating/writing lock files. Keep its installed snapshot and interpreter available. Concurrent starts cannot create two managed owners. Stop requests target the token and wait for acknowledgement; they never kill a potentially reused PID. Crashes release kernel locks. Retain lock files while toolkit writers might run. Stale heartbeats are reported as stale; inspect the log before restarting.

Heartbeat publication tolerates brief Windows sharing collisions with a bounded retry; persistent failures remain visible in status or logs.

The worker refreshes quota, evaluates gates and invokes the existing safe checkpoint integration. External quota providers still need fresh host observations; missing telemetry keeps admission closed under the saved policy. This process neither launches a guardian model nor adopts interactive clients. Legacy `guardian watch-monitor` remains available in the foreground. Managed commands do not adopt independent watchers: reconcile those before choosing one management method per project.

### Persistent Host and Provider Permissions

Run quota refresh, watcher start and subsequent inspection in a persistent host with the permissions required by the configured provider. A sandboxed command can have a read-only provider runtime directory or lose all background children when its execution namespace ends. `start` proves an owned heartbeat at that instant; verify a separate `supervision status` after the launching command has returned and again across a quota-poll cycle. A new namespace can see shared files without seeing the worker PID; owner locks distinguish that situation from a dead worker or a reused PID.

If Codex App Server cannot start on a read-only host, the quota reader reports `host_read_only`; permission denials report `host_permission_denied`. These fixed diagnostic categories never copy raw provider stderr, authentication messages or private paths into quota metadata. The reader retains at most 8 KiB of diagnostic tail bytes, rejects diagnostic streams exceeding 1 MiB, and keeps the request deadline. `guardian refresh-quota` returns exit 2 when its saved poll error is nonempty or usable quota remains `UNKNOWN`; successful command execution is not proof of an observation. The JSON includes `poll_error`. A successfully observed exhausted quota still reports its actual gate without becoming a transport error.

Use an ordinary persistent terminal or explicitly authorized host execution when an agent's tool sandbox lacks these capabilities. Do not automatically relax isolation, copy credentials, change the quota source, synthesize samples or clear counters/latches to make a check pass. The provider uses its normal authentication path; no raw credential file is read by the toolkit. Once actual telemetry and ownership are verified, reconcile an existing checkpoint separately before `resume-project --reconciled`. A recovered quota does not clear a pending project checkpoint or grant Git/model/delegation authority.

## Recover File Replacements

```sh
agents-monitor recovery list
agents-monitor recovery restore --entry PATH_FROM_LIST --dry-run
agents-monitor recovery restore --entry PATH_FROM_LIST
```

Toolkit writers coordinate with kernel locks. External editors do not honor them, so replacement first moves the actual destination inode into `.agents-monitor-recovery/<id>/previous`, checks its content, then publishes with an atomic create-if-absent hard link. A concurrent save in that gap survives and produces a conflict. Late writes through an already open descriptor remain in the retained original. On conflict, the original is restored if the destination is still absent; otherwise both versions remain available. The destination can briefly be absent. This is recoverable replacement, not a cross-file atomic transaction.

Manifests identify the destination, whether it existed and the operation phase. Inspect `prepared` and `needs_reconciliation` entries. A crashed replacement can leave a missing destination; restore its retained original. Restore requires an exact listed entry, preserves the current file in another recovery entry and rejects symlinked paths. Crashed creations with no original require reviewing the current destination and retrying the original command.

Originals are retained intentionally and can contain private configuration and late editor writes. After review and closing editors that own old descriptors, archive completed/reconciled operation directories outside the project or remove reviewed directories manually. Do not remove lock files while toolkit writers might run: deleting one can split the lock domain. Generated ignore rules exclude recovery directories at every depth. These originals supplement the updater's multi-file `.agent-runtime/toolkit-updates/` backup and version record.

The filesystem must support hard links, such as local NTFS or common Linux filesystems. Unsupported filesystems fail safely without an overwrite fallback. Windows open-file rename restrictions can safely reject updates; close the editor and retry after review. Guarantees cover concurrent saves and process interruption, not complete power-loss transactions or adversarial manipulation by another filesystem writer.

## Troubleshooting

| Observation | Action |
| --- | --- |
| Toolkit pin differs | Preview `update . --dry-run`, review conflicts, then update explicitly |
| Provider CLI missing | Install the selected provider and add its directory to PATH |
| Missing ledger/binding | Confirm execution policy and account configuration before monitoring |
| Watcher running, admission closed | Inspect quota/context freshness and checkpoint state; preserve counters |
| Stale watcher | Inspect `service.log`, reconcile independent watchers, then restart |
| Concurrent file conflict | Compare the current file and retained original before retrying |
| Configuration missing after clone | Import preferences or initialize again; generated files are ignored by design |

Use `export-config` / `import-config` to move preferences, not runtime databases or authority. Review free-form prose before sharing a profile. Import never replaces existing saved configuration.

## Tool Updates and Project Pins

Use `check-updates` to query available stable versions and `self-update` to update the shared installation. A self-update leaves each project pinned to its existing snapshot and keeps both language and startup-notice preferences. Preview/apply `update .` separately when the project should migrate. Optional startup notices are configured through `check-updates --notify-on-start` / `--no-notify-on-start`, use a daily cache and never wait for network in the foreground. See [installation updates](installation.md#check-and-update-the-installed-tool) for source selection, offline behavior and recovery.
