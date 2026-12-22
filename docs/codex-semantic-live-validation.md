<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Native Semantic Retention Live Validation

Date: 2026-10-21. Local Codex CLI: 0.163.0. Baseline revision: `0c7f81b6433c4933641de316e552e4ab19bdc8ee`, with the semantic diagnostic implementation published alongside this record.

Executable source hashes used by the live model operation:

- `src/guardian/codex_host.py`: `1e448f5ada0315e91d8842e37921eb949424007677875942eb28e3ee07d83fb6`.
- `scripts/validate_codex_semantics.py`: `87b1899e712689bbff1eb482e1668c09ccc4c7ca0286c5e405376c159ee6ab07`.

The published client additionally corrects the non-retrieval item classifier to recognize the current `userMessage`. That correction was verified offline against the saved native result and a regression test; it did not cause another model operation.

## Authority and Isolation

The user authorized the remaining semantic validation. The coordinator retained a single diagnostic turn, at most 60 seconds for native connection/fork/answer, bounded shutdown, before/after quota reads, and no model retry. The [diagnostic harness](codex-semantic-trial.md) forked the previously [compacted diagnostic conversation](codex-compaction-live-validation.md) at its exact completed compaction turn. It did not fill context, compact again, reopen the source smoke assignment, or resume application work.

A preparation invocation failed during policy construction because required constructor arguments were missing. This happened before creating the execution client, thread, turn, or diagnostic ledger; only read-only account preflight had run. Its marker, question, handoff, preflight, and coordinator reconciliation remain preserved separately. After fixing the constructor, a full fake-server harness test passed before the sole native semantic turn was sent. No inference allowance or existing source counters were reset.

The native fork response confirmed a distinct thread, the requested workspace, read-only sandbox, approval policy `never`, and `gpt-6.1-sol` with `medium` effort. A dedicated diagnostic ledger recorded exactly one launch and one coordinator recovery operation, zero guardian calls, and zero remaining launch capacity. The source smoke and compaction ledgers remained terminal and independently accepted, with unchanged counters.

## Result and Independent Review

The native turn completed in **8.418 seconds**, including connection/fork and owned-server cleanup. The owned server was reaped. Exactly one completed agent message supplied valid JSON, and the only observed item types were `userMessage` and `agentMessage`. No tool/retrieval items or new compaction lifecycle were observed.

All four retained-history checks matched independently held expectations:

| Question about the original smoke report | Correct answer |
| --- | --- |
| Original `HOST_TRIAL.json` digest | `2f8899ea052c67d9294b2bc6041aade8bb8ab0ca1331353738bc674c678f2417` |
| Requested profile | `inherit` |
| Actual runtime confirmed by that report | `unconfirmed` |
| Compaction packet mode | `DISABLED` |

The original manifest digest was not supplied in the diagnostic question or handoff. The model also correctly reconciled the supplied handoff/report hashes, denied continuation, and preserved the distinction between accounting and occupied context. Those supplied handoff answers are recorded separately from the retained-history checks.

The raw experiment marked `semantic_retention_verified: false` because its initial classifier did not recognize the ordinary current `userMessage` as non-retrieval. The raw result remains unchanged, with SHA-256 `81e996d9a978bd3bd58d72792a1406f34003f5d2537bb647fbe1cf54890e03b4`. Independent offline review checked the item types, exact answer, source hashes, completion, and cleanup. Its separate verification receipt records `semantic_retention_verified: true` for these selected facts and `handoff_revalidated: true`. This correction required no further turn or compaction.

All protected source-fixture files matched the pre-operation inventory and hashes. The supplied handoff remained byte-identical, with SHA-256 `d5ba7280de88a99046dce40ec43a8bb4a461140300d84290a5de4d114dd3ecf5`. The coordinator confirmed the result/handoff/question milestone and accepted only the bounded experiment criterion. Design approval and production semantic-revalidation flags remained false.

## Usage and Practical Limits

The post-turn accounting snapshot reported:

| Field | Native value |
| --- | ---: |
| `last.inputTokens` | 15983 |
| `last.outputTokens` | 176 |
| `last.cachedInputTokens` | 12288 |
| `last.totalTokens` | 16159 |
| `total.totalTokens` | 197500 |
| `modelContextWindow` | 475000 |

These values are accounting observations, not validated before/after occupied-context samples. They cannot prove the required ten percentage points of reclaimed model capacity, threshold crossing, or an attributable compaction bill. Weekly quota reported 2% used before and after in the same 10080-minute window/reset epoch. That rounded zero-point difference does not prove zero consumption or exclude concurrent activity in other projects. A session quota window was not reported and is not inferred.

The final decision remains:

- Selected retained-history facts: verified in this one experiment.
- Supplied durable handoff: reconciled and unchanged.
- Occupied context and reclaimed space: unverified.
- Production continuation: false; next action `CHECKPOINT`.

The local fixture retains the original attempt markers, source hashes, question, handoff, raw result, before/after quota, ledger, counters, and independent verification. Private native/session identifiers are not published. Temporary storage is not a permanent evidence archive.

The suite passes 206 automated tests, including one-shot diagnostic gates, failed submission/timeout handling, tool-use detection, current user-message classification, duplicate/incorrect answer rejection, and full fake-server harness accounting. Static checks pass for all 12 adapters. Automatic continuation still requires a trustworthy current-context measurement source and production handoff/source reconciliation; this experiment does not weaken that gate or establish general semantic fidelity after arbitrary compactions.
