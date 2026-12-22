<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Codex App Server Live Smoke Validation

Date: 2026-10-21. Toolkit revision under test: `6260bd0f709f46d1e54f262fa5c06845c2231889`.

## Authorization and Scope

The user authorized one new invocation lasting at most 60 seconds, with no retry and account quota measured before and after. The user accepted that concurrent account usage prevents an exact percentage cap. The earlier foreground-CLI smoke allowance was already consumed; this trial used a separate explicit authorization. Both allowances are now consumed and authorize no further model invocation.

The [bounded trial harness](codex-host-preflight.md) used a fresh isolated consuming-project fixture, initialized with Codex-only adapters and inherited runtime settings. It reserved one guardian/recovery assignment, selected the opt-in App Server transport, and supplied a synthetic report-only task. There was no application implementation, escalation, fallback, recursive delegation, commit, or push in the fixture.

The saved run/progress limit was 60 seconds; liveness was 15 seconds, with five-second runner pulses. The harness used ChatGPT authentication, checked a quota reserve before launching, and retained a durable one-attempt marker. No native compaction policy or forced compaction was enabled. The fixture manifest's `model_calls_authorized: false` records preparation without live permission; the later user approval, explicit live command, and attempt marker establish this trial's authorization. It does not grant standing project permission.

## Observed Execution

- One launch invocation completed successfully in 48.769 seconds, including launcher/bridge shutdown overhead, with exit code zero.
- The native thread resolved `gpt-6.1-sol` with effort `medium`; a native turn-completion event and final report established successful inference for this invocation. This does not establish access for other profiles or accounts.
- The ledger reached `COMPLETED`, sequence 11: one start transition, nine runner pulses, and one artifact-bearing terminal handoff. Pulses created no extra model turns or verified-progress entries.
- One 149-word English diagnostic report was produced at `docs/audits/HOST-SMOKE.md`. Its SHA-256 was `af5ce5e8c5cf870bdb8a22e1900512fd0f73e12ed47b8edce2d59775d1a5adb5`.
- All 26 generated project files matched independently regenerated content. No unexpected files appeared outside the generated fixture, known harness files, report, Git metadata, and private runtime evidence.
- The bridge process and its owned process group were absent after completion. This is not a live cancellation-pressure test or a guarantee about unrelated processes.
- The ledger retained one launch, one guardian call, and one recovery reservation. No automatic retry or additional launch occurred.

The guardian's own report left actual runtime settings unconfirmed because it did not receive the host's later observation. The host independently retained native resolved settings and terminal status. These are separate evidence sources, not a reason to fabricate agent self-knowledge.

## Usage and Context

| Native accounting scope | Input tokens | Cached input tokens (included in input) | Output tokens |
| --- | ---: | ---: | ---: |
| Last reported request | 25,687 | 25,216 | 64 |
| Cumulative native thread accounting | 179,786 | 160,000 | 1,555 |

These are provider-reported counters with different scopes, not a verified billing total. Monetary cost was unavailable. A single agent turn can make multiple model requests while using tools; one authorized launch does not mean one underlying inference request.

The native event reported a model context capacity of 475000 tokens for this thread. It did not establish occupied context: the adapter retained `occupied_tokens: null` and `occupancy_confirmed: false`. No compaction item was observed, and semantic compaction revalidation remained false. Neither accounting row was divided by capacity to invent a measurement.

The account's weekly window (10080 minutes) reported 2% used immediately before and after, with the same reset epoch and no exhaustion flag. The observed change was zero percentage points; this does not establish zero consumption, immediate accounting, exact resolution, task attribution, or enforcement of a spending cap. Other projects/devices may consume the account concurrently. The earlier read-only preflight's 1% observation is a different snapshot and is not a baseline for attributing this trial's usage.

## Independent Handoff Verification

Provider completion initially left acceptance `UNVERIFIED`, with one unconfirmed final milestone. The coordinator then inspected report contents, its word limit and hash, generated-file equality, output scope, process-group termination, and persistent counters. A distinct verifier confirmed final evidence at sequence 11 and explicitly verified the assignment's single completion criterion.

The controller returned `progress_confirmed: true` and `handoff_accepted: true`, while `design_approved` remained false. The accepted handoff is the synthetic transport report, not an application audit or an architecture decision. Counters remained unchanged. The remaining numerical launch capacity is not permission for another trial.

The raw harness result preserves the original pre-verification observation. A separate private verification receipt records subsequent acceptance; historical execution output was not rewritten to claim earlier approval.

## Evidence and Remaining Limits

The temporary fixture retains its manifest/task, account observations, execution output, native host summaries, final report, runtime plan, SQLite ledger, attempt marker, and independent verification receipt. Raw local evidence and account/session identifiers are excluded from this repository. Temporary storage is not a permanent evidence archive.

This validates one authenticated App Server execution through the counted launcher, real native event handling, report capture, and explicit independent handoff acceptance. It does not validate automatic occupied-context measurement, live compaction/revalidation, quota-pressure interruption, alternate profiles/providers, native named-agent discovery, crash/orphan adoption, or multi-host supervision. Those require separate work; any additional model execution needs a new usage authorization.
