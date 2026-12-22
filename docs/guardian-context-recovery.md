<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Bounded Fresh-Context Recovery

When occupied context cannot be measured reliably, a successful native compaction cannot establish recovered capacity. This optional fallback preserves the checkpoint and starts a new conversation for one bounded specialist recovery. It never declares the compacted conversation healthy or supplies invented context percentages. The existing measured-compaction path remains unchanged.

This increment supports the specialist roles through the host transport, except `requirements-analyst`, whose interview cannot be resumed without a user channel: the Codex App Server bridge or, since the [Claude stream host adapter](claude-host-adapter.md), a fresh `claude -p` session (fake-tested; no live Claude recovery has been run). Coordinators are hosted outside this launcher's routed-role catalog, and guardians retain their one-fresh-incident contract. Their lifecycle must be reconciled through their existing host; this command does not launch a replacement coordinator or guardian. The [official App Server protocol](https://learn.chatgpt.com/docs/app-server) distinguishes a fresh `thread/start` from resuming or forking history. The adapter uses the fresh path and submits one native work turn.

## Project Choice

Recovery is disabled until explicitly configured. It additionally requires an existing monitor binding with `policy.context_required: false`, meaning the project already permits operation without an occupied-context measurement. A project that requires context telemetry remains blocked until it supplies that telemetry or its owner changes the saved policy. This command never downgrades that preference. Account quota observations remain mandatory and use the existing freshness, shared-account, reserve, latch, and recovery rules.

Save a project policy using the [example](../examples/guardian/context-recovery-policy.json), then explicitly synchronize it:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project \
  configure-context-recovery --input /path/to/project/context-recovery-policy.json
```

The policy has exactly `v: 1`, `enabled` as a Boolean, and `max_seconds` as an integer from 1 through 60. It does not modify `PROJECT_CONFIG.md`, shared native settings, existing routing preferences, or another project's policy. Initialization starts no service and does not enable this feature. During configuration, the coordinator discusses this option only when the consuming project needs it and records its explicit choice.

## Recovery Flow

1. Stop and reconcile all project assignments and owned process claims. The source specialist must be `INTERRUPTED` or `FAILED`, with no accepted completion. Preserve a complete English handoff and a project checkpoint through the normal `save-work` and checkpoint flow. Finish the authorized save: files only, commit, or verified push, according to the existing Git policy. The source handoff and authorized recovery output paths must be listed in the saved work record's owned paths; automatic Git preservation includes only owned paths and managed checkpoint files.
2. Reconcile the checkpoint, actual governing sources, unresolved findings, incomplete checks, and next action. The `--reconciled` assertion belongs to the trusted coordinator; file hashes alone do not establish semantic correctness. The handoff must match the original role, run, target revision, and every assigned dependency. Its evidence references identify immutable governing inputs, not outputs that the successor is expected to edit.
3. Prepare a successor assignment by copying the original assignment, changing only the run/agent identifiers and `category` to `recovery`. Preserve the same work item, scope, task, role, revisions, and acceptance criteria. Reserve it with:

   ```sh
   python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project \
     plan-context-recovery --previous-run interrupted-run \
     --assignment /path/to/recovery-assignment.json \
     --handoff docs/handoff.json --reconciled
   ```

4. Launch that reserved run with the existing `launch` command, `--transport app-server`, a bounded task, and declared output evidence:

   ```sh
   python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project \
     launch --run replacement-run --task /path/to/recovery-task.txt \
     --transport app-server --evidence docs/audits/recovery-report.md
   ```

   The replacement run ID must match the reserved assignment, and the output path must be within that role's assigned authority. Launch promptly: the limit is the smaller of the recovery policy and the normal run limit, measured from reservation. No context-window guess or compaction threshold is required for this successor. It rereads the checkpoint, original immutable handoff, governing clauses, and findings before proceeding. It writes current results as separate assigned outputs.
5. Independently verify new evidence and completion through the normal controller commands. Starting a fresh context, rereading a handoff, and returning a provider result do not approve a design, resolve a finding, or establish completion acceptance.

The reservation atomically retires the original specialist's compaction context, reconciles project checkpoint gates, and consumes a normal launch/recovery allowance. If quota, evidence, policy, profile, or budget validation fails, the transaction restores the original gates and counters. The original run, checkpoint journal, pending compaction evidence, and attempt counts remain available. The recovery packet archives the previous context observation and checkpoint receipt. Pressure from an unrelated coordinator/context is never cleared.

The successor retains the same runtime profile. There is at most one such fallback per logical work item, independently of any remaining normal recovery capacity. A renamed run/context cannot obtain another fallback. A reservation consumes capacity even if execution is never started. Failed or timed-out launches cannot be retried using the same claim, another process, or another fallback name.

The launcher and bridge recheck the immutable handoff, governing inputs, checkpoint files, policy, and open findings before execution. The bridge creates a fresh native thread and one work turn; it has no resume/fork/fallback path. After owned processes stop, the launcher rechecks immutable sources. Source damage, failure, timeout, or an unsuccessful provider result requests another checkpoint rather than another recovery. Native automatic compaction still requires host revalidation and closes the existing bridge gate; no manual compaction is requested by this flow.

## Guarantees and Limits

The runner enforces a finite reservation, one claimed execution, one native work turn, a maximum 60-second run deadline, existing progress/output bounds, and bounded owned-process cleanup. One native turn can include multiple internal inference/tool steps or provider retries; this is not a single-inference or hard token/cost cap. Account-wide quota includes other projects and continues to be checked by the existing monitor. Fresh history does not prove a particular free-context percentage, especially when native instructions or tools add context.

The packet therefore retains `occupied_context_verified: false` and `reclaimed_space_verified: false`. It authorizes a different bounded recovery strategy only under the project's explicit optional-telemetry preference. It does not satisfy the measured compaction gate or reopen the original conversation.

Fake-server tests cover fresh-thread/one-turn execution, immutable handoffs, preserved findings and compaction attempts, independent acceptance, short deadlines, blocked quotas, strict preferences, unrelated pressure, orphaned claims, stale packets, exhausted budgets, public CLI configuration/reservation, and transaction rollback. No additional authenticated model operation was used to validate this increment. The separate earlier native smoke and compaction experiments do not constitute a live validation of this complete fallback flow.

A later [authenticated recovery validation](codex-recovery-live-validation.md) completed one real specialist recovery in 55.498 seconds after a deterministic initial interruption. It verified local checkpoint preservation, original findings, and unchanged work budgets. The initial source used no model; the complete native-initial-worker lifecycle and coordinator replacement remain outside that result.
