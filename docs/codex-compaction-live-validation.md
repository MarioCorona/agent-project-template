<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Native Compaction Live Validation

Date: 2026-10-21. Local Codex CLI: 0.163.0. Baseline revision: `1c1924423c094c850ca9c0dc8986fc7e5f5b7aa1`, with the diagnostic implementation published alongside this record.

Executable source hashes under test:

- `src/guardian/codex_host.py`: `e1b9228b0e9c2cd5e316baab669130e192f4985e65d9faf54951e6daa71c0b1d`.
- `scripts/validate_codex_compaction.py`: `a45d8cb43ee87e4ab361072019b407ed4a502c6290b96fd81c770d9b29f9e399`.

## Authority and Isolation

The user directed continuation of the pending real compaction test. The coordinator retained the agreed bound: one explicit native compaction request, at most 60 seconds for native setup/fork/compaction, bounded shutdown, before/after quota observations, and no host retry. There was no new agent work turn or artificial context filling.

The [diagnostic harness](codex-compaction-trial.md) branched the previously completed and independently accepted [App Server smoke conversation](codex-host-live-validation.md) at its exact terminal turn. It requested a distinct fork, metadata-only response, read-only sandbox, approval policy `never`, and the source's observed `gpt-6.1-sol`/`medium` runtime. The native response matched those settings.

The original smoke assignment was not reopened. A separate diagnostic ledger counted one coordinator recovery operation: one launch reservation, one recovery, zero guardian calls, and no numerical launch capacity remaining. This is a native transport diagnostic, not an exception allowing production guardians to compact repeatedly or reset an existing work item's allowance. The diagnostic client's API forbids starting a work turn or issuing a second compaction request.

## Native Result

One `thread/compact/start` request completed successfully in 27.331 seconds, including native connection/fork and owned-server cleanup. The adapter observed exactly one `contextCompaction` item start/completion lifecycle and a completed native turn on the distinct fork. It did not treat the immediate acknowledgment as completion.

The native server was reaped after completion. No follow-up `turn/start`, profile fallback, escalation, application implementation, design approval, source-work resumption, or host retry was performed. No claim is made about the provider's internal inference/retry implementation.

The English handoff's SHA-256 remained `d5ba7280de88a99046dce40ec43a8bb4a461140300d84290a5de4d114dd3ecf5`. All 33 protected source-fixture files matched their pre-operation inventory and hashes; no protected file was added, removed, or changed. The original smoke ledger still held one launch, one guardian call, and its accepted terminal handoff.

## Important Usage Observation

After compaction, the native snapshot reported:

| Field | Reported value |
| --- | ---: |
| `last.inputTokens` | 0 |
| `last.outputTokens` | 0 |
| `last.cachedInputTokens` | 0 |
| `last.reasoningOutputTokens` | 0 |
| `last.totalTokens` | 8603 |
| `total.totalTokens` | 181341 |
| `modelContextWindow` | 475000 |

The cumulative values matched the source thread's earlier accounting snapshot. In particular, the positive `last.totalTokens` with zero input/output counters must not be rewritten to zero, summed as an incremental bill, or assumed to establish an independently verified occupied-context measurement. A regression test preserves this observed shape. This trial did not obtain an attributable compaction token/cost total.

Account-wide weekly quota reported 2% used before and after, in the same 10080-minute window/reset epoch. The observed zero-percentage-point difference does not prove zero consumption, exact attribution, immediate accounting, or a hard cap. Concurrent activity remains possible.

## Independent Verification and Checkpoint

The coordinator verified the distinct fork, one completed native lifecycle, stopped owned server, unchanged handoff/source files, and preserved source counters. It confirmed the diagnostic result/HANDOFF artifact milestone and accepted only the criterion covering native lifecycle and file preservation. Design approval remained false.

That component acceptance did not establish semantic retention or a production continuation decision. The saved result and independent verification receipt retain:

- `occupied_context_verified: false`.
- `reclaimed_space_verified: false`.
- `semantic_revalidation: false`.
- `next_action: CHECKPOINT`.

The handoff and result are durable local diagnostic state. No additional model turn was used to ask the compacted conversation to reread sources or demonstrate retained meaning. No percentage of recovered space or successful 70%/75%/80% threshold crossing is inferred.

## Evidence and Remaining Work

The temporary diagnostic retains its one-attempt marker, handoff, before/after account observations, native host summary, result, ledger, counters, and independent verification receipt. Raw conversation/session identifiers and private runtime evidence are excluded from this repository. Temporary storage is not a permanent archive.

Native compaction lifecycle and durable file handoff preservation are now validated in one real case. Automatic reliable occupied-context measurement, reclaimed-space verification, semantic rereading, and production continuation remain unverified. The fake-server suite covers the corresponding gating behavior, but does not substitute for those observations. The one native operation authorized for this diagnostic is consumed; any further model operation requires current user authority.

A separately authorized [follow-up semantic trial](codex-semantic-live-validation.md) subsequently verified four retained facts and reconciled the durable handoff. This historical compaction result remains unchanged; occupied-context measurement, recovered-space verification, and production continuation remain pending.
