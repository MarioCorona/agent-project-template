<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Codex Host Preflight and Bounded Trial

## Read-Only Check

From the toolkit repository, run:

```sh
python3 scripts/guardian.py probe-codex-host --timeout 20
```

This command needs no guardian ledger, installs no watcher, and creates no consuming-project configuration. It starts an owned stdio App Server, initializes the connection, reads `account/read` with `refreshToken: false`, reads `account/rateLimits/read`, and stops its owned process group. The protocol deadline is shared across the reads; bounded process cleanup is additional. Unsupported requests, missing authentication, or service failures do not trigger login, credential changes, quota resets, credit purchases, or inference retries.

The report omits account email, account IDs, credentials, credit details, and raw provider error payloads. It exposes authentication kind/presence, normalized quota-window durations, reset times, and percentages. `OBSERVED` means the requested reads succeeded; it is not permission to spend quota, an entitlement check for a model, or a context measurement. A logged-out account remains explicitly absent. Failed quota reads retain unknown values rather than inventing capacity.

The [official App Server reference](https://learn.chatgpt.com/docs/app-server) documents the account methods. This account-only probe cannot obtain a thread context sample. The default adapter preserves unknown occupancy; the optional [native reporting source](codex-native-context.md) now uses inspected 0.179.0 source semantics for a separate active-context report during owned turns. Neither cumulative accounting nor compact-hook lifecycle events establish an independent full-context measurement.

## Prepare Without Models

Create a fresh isolated fixture outside this toolkit:

```sh
python3 scripts/validate_codex_host.py --target /tmp/codex-host-trial --prepare --seconds 60
```

Preparation uses the project initializer, Codex-only inherited settings, a single profile, no escalation/fallback, a bounded controller policy, and one synthetic guardian assignment. It initializes a temporary Git workspace but makes no commit or push. It starts no model and consumes no launch reservation. Existing nonempty fixtures are preserved, never overwritten.

`HOST_TRIAL.json` records the prepared run/progress deadline, task digest, and assignment. Preparation grants no live authorization. The diagnostic task permits one English report of at most 180 words and prohibits application/design changes, recursive delegation, other model calls, commits, and pushes.

## Explicit Live Trial

Only after the user authorizes a new invocation and accepts the accounting limitation:

```sh
python3 scripts/validate_codex_host.py --target /tmp/codex-host-trial --live --acknowledge-no-hard-quota-cap
```

The fixture's saved bound is at most 60 seconds, excluding bounded shutdown overhead. The live path consumes a durable attempt marker before native activity, requires ChatGPT account observations, unexpired quota windows with more than 30% remaining, and no reported exhaustion. It reserves one counted guardian run and invokes the new App Server transport once. No automatic retry, alternate model, compaction stress test, escalation, or second launch is permitted. Even a failed preflight consumes this fixture's explicit attempt; investigate its state instead of deleting the marker to retry.

The trial measures quota before and after, saves `HOST_TRIAL_RESULT.json`, and retains private runtime evidence locally. A missing post-observation remains an error/unknown; do not infer zero consumption. Account-wide observations include other projects/devices and are not an exact per-task percentage cap. The quota is not reserved exclusively during the turn. Host sandbox permissions remain separate from the user's usage allowance.

Successful provider completion and a captured final report verify this invocation's inference path. The handoff remains unaccepted until independently verified, and no design approval is inferred. Occupied-context metering, actual compact/revalidation behavior, and cancellation under live pressure are not established by this short smoke trial. Native authentication and account queries alone do not establish any of them.

## Observed Read-Only Validation

On 2026-10-21, local Codex CLI 0.163.0 completed initialization and both account reads. The sanitized report identified ChatGPT authentication, a non-exhausted weekly window (10080 minutes), and 1% used at observation time. No thread or model turn was created. This is a dated account snapshot, not a current allowance guarantee.

The server disconnected in the restricted filesystem environment. The same read-only command succeeded after host execution permission was granted outside that sandbox. This verifies the account/transport preflight only; model inference remains a separate test requiring its own usage authorization. No raw credentials or account identity were saved in this document.

A separately authorized [live App Server smoke trial](codex-host-live-validation.md) subsequently completed in 48.769 seconds and passed independent report verification. Its one-invocation allowance is consumed. The account-only result above remains a distinct historical observation.
