<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Guardian Codex Live Smoke Validation

Date: 2026-10-18. Toolkit revision under test: `0f102a7d417cb63abfadef4a11305d79305c6d57`.

## Authorization and Setup

The user selected ChatGPT authentication and a budget of 5% of the subscription allowance. After being informed that the launcher cannot enforce an exact percentage cap, the user authorized one invocation lasting at most 60 seconds, measured before and after, with no automatic retry. This authorization applies to this smoke test only; it does not establish consuming-project defaults or authorize additional model sessions.

The CLI reported ChatGPT authentication. A read-only `account/rateLimits/read` query supplied a weekly account quota baseline. No API key billing, credit purchase, quota reset, or account modification was requested. The [official app-server reference](https://learn.chatgpt.com/docs/app-server) documents quota snapshots; these are observations, not per-request spending reservations.

A fresh temporary Git workspace was generated with the project initializer, Codex-only native templates, inherited runtime settings, a single permitted profile, no escalation or fallback, and an explicitly authorized guardian assignment. The controller reserved one guardian/recovery attempt. Both run and progress windows were 60 seconds; the liveness window was 15 seconds, producing a five-second pulse interval. No application implementation or design approval was involved.

## Observed Result

- One launcher invocation completed with exit code zero in 17.104 seconds, including launcher overhead.
- The provider emitted a successful terminal event. The ledger ended at `COMPLETED`, sequence 5, with acceptance still unverified.
- The sequence reflects the start transition, three runner pulse updates, and the terminal transition. Pulses caused no extra model invocation and created no milestone or verified-progress entry.
- The guardian produced a 163-word English report for synthetic incident `SMOKE-001`. It distinguished reported liveness from verified progress, referenced the shared role contract, recommended coordinator evidence verification, reported unknown model/effort, and stopped without a recovery launch.
- All 27 generated project files matched independently regenerated content. No unexpected files appeared outside the known fixture, report, Git metadata, and runtime output.
- The ledger recorded one launch and one guardian call. No retry, escalation, audit acceptance, or design approval occurred.

The last provider terminal event reported 80,454 input tokens, including 63,360 cached input tokens, and 566 output tokens. This is reported CLI usage with the launcher's existing scope; it is not a verified billing total. Monetary cost was unavailable. The inherited model and effort were not authoritatively reported by the execution stream and remain unknown.

The weekly quota snapshot reported 25% used both immediately before and after execution, for an observed change of zero percentage points in the same reset window. This does not establish zero consumption, exact attribution, an exact measurement resolution, immediate accounting, or enforcement of the requested 5% ceiling. The snapshot is account-wide and may include concurrent activity. The accepted operational bound was one invocation with the existing 60-second process limit.

## Evidence and Limits

The temporary test retained the report, raw provider output, task and assignment fixtures, immutable runtime plan, quota snapshots, execution observation, and SQLite ledger locally. They are excluded from this repository to avoid publishing local execution context. The report's SHA-256 was `ce9fa135bca96a93a2c7b4e46bc75eb671914ba818f384839c3fa85d2c1f4a02`. Temporary evidence is not a permanent archive.

This validates one authenticated Codex foreground execution using the role instruction body. It does not validate native named-subagent discovery, Claude Code authentication or execution, alternate model profiles, live timeout cancellation, automatic guardian recovery, or durable crash supervision. Timeout and process-group termination remain covered by fake-process tests.

The guardian report was examined by the coordinating agent. It was not submitted through `accept-completion`: the launcher does not yet collect a final artifact-bearing milestone, and this run had no pre-terminal milestone to confirm. The controller cannot append a milestone after a terminal transition. Connecting final report evidence to the completion verification procedure is a remaining integration task; a successful process must not be presented as an accepted workflow handoff.

Subsequent implementation added [declared final evidence collection](guardian-launcher.md#final-evidence-and-completion-acceptance), with fake-process coverage through explicit controller acceptance. The limitation above describes the tested revision and this historical run; it has not been retroactively reopened or accepted. The later integration has not used another live model session.

No additional live launch is authorized by this record. Repeat validation only within the current project's explicit resource authority.
