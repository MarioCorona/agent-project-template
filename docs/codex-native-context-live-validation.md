<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Codex Native Context Reporting Live Validation

Date: 2026-12-21. Toolkit revision: `a673b5891ebf90c97bd81aff34a0592450c716a9`. Local Codex CLI: 0.179.0.

## Authorization and Bounds

The user explicitly accepted one real Codex launch lasting at most 60 seconds, without retry, with account quota observed before and after, and without an exact account-percentage spending cap. The [prepared native-source fixture](codex-native-context.md) used `context_source: codex-native`, inherited runtime settings, a single synthetic guardian assignment, and the existing durable one-attempt marker. No compaction policy, artificial context filling, profile fallback, recursive delegation or additional work turn was enabled.

The fixture manifest retains `model_calls_authorized: false` from preparation. The subsequent user acceptance, live command and consumed attempt marker establish this operation's authority. This allowance is now consumed and grants no further native/model operation. The separate reference fixture used for verification was prepared without any native or model call.

## Observed Result

The counted App Server launch completed in **45.309 seconds**, including launcher/bridge cleanup, within its saved 60-second runtime/progress bound. The native thread reported `gpt-6.1-sol` with reasoning effort `medium`, a completed work turn and the declared final artifact. This validates the observed invocation, not access to other models or profiles.

The terminal native context sample contained:

| Field | Observed value |
| --- | --- |
| Source | `codex-0.179.0:last.totalTokens` |
| Kind | `native_reported_active_context` |
| Active context reported | 25,271 tokens |
| Native capacity | 475,000 tokens |
| Receiver observation sequence | 6 |
| Independently verified | `false` |

The sample matched the exact owned terminal thread/turn and native `last.totalTokens`/`modelContextWindow` fields. The harness retained `native_context_reporting_verified: true`, while `occupied_context_verified` remained false. Raw accounting kept `occupied_tokens: null`; cumulative accounting was not substituted for current context. The [versioned source contract and precision limits](codex-native-context.md) apply: this is a native report, not an independent full-context measurement or a reproduction of the TUI's baseline-adjusted percentage.

No native compaction item was observed. This short trial validates receiving and retaining the real source, not the 70%/75%/80% thresholds, recovered-space calculations, semantic compaction reconciliation or production continuation. The complete automatic cycle remains covered by simulated end-to-end tests.

## Independent Handoff Verification

The coordinator inspected the 152-word English diagnostic report at `docs/audits/HOST-SMOKE.md`, its declared scope and task digest, and its SHA-256:

```text
4095253e7b22a8d34fac267f11330a1d1759c51bf470c1aebada1df9a391d659
```

All 38 prepared fixture files matched an independently regenerated reference byte for byte. The only additional non-runtime files were the declared diagnostic report and harness result. The fixture had no commits, and the owned launcher process and its process group were absent after completion. The guardian's report correctly left actual runtime/context values unconfirmed from its own perspective; the host supplied the separate native evidence after the agent's report.

The coordinator then explicitly confirmed the artifact-bearing terminal milestone and accepted the assignment's report-verification criterion. Acceptance returned `handoff_accepted: true` and `design_approved: false`. The persistent counters were unchanged by verification: one launch, one guardian call and one recovery reservation. No new work turn or model call was needed for verification.

## Quota and Retained Evidence

The account-wide weekly window (10,080 minutes) reported 9% used immediately before and after, with the same reset epoch and no exhaustion. The observed difference was zero percentage points; it does not establish zero consumption, exact attribution, immediate reporting or enforcement of a hard cap. Other sessions/devices may consume the same account concurrently. Monetary cost was not available.

The isolated fixture retains its prepared manifest/task, consumed attempt marker, preflight observations, native host summary, execution output, terminal report/result, ledger and independent verification receipt. The raw harness result preserves its original unverified execution observation; acceptance is a separate receipt. Native identifiers and private runtime evidence remain outside this repository. Temporary storage is not a permanent evidence archive.

The implementation's automated validation passed 294 repository tests and all 18 adapters; the final focused App Server run passed 78 tests. This live record adds one bounded authenticated native-reporting observation. Independent full-context metering and real compaction/continuation validation remain separate work.
