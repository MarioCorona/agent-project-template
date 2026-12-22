<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Versioned Codex Native Context Reports

`launch --context-source codex-native` connects the installed Codex App Server's active-context report to the host adapter and optional automatic compaction cycle. It is opt-in and currently supports only inspected Codex CLI 0.179.0. The default `external` source keeps accounting separate from context and requires trusted host measurements.

## Meaning and Source Evidence

The versioned [TUI token model](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/token_usage.rs#L47) explicitly distinguishes the latest active-context size in `last.totalTokens` from cumulative session accounting in `total.totalTokens`. The [TUI context display](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/tui/src/chatwidget.rs#L1232) uses the last scope with `modelContextWindow`.

This establishes a native reporting contract, not an independently measured complete prompt. The [core context manager](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/core/src/context_manager/history.rs#L1321) can add retained reasoning and unreported history to its internal estimate; those components are not separately available in the stable App Server notification. The TUI also applies a baseline adjustment to its displayed remaining percentage. Guardian retains its own raw-capacity percentage policy and does not claim identical display percentages or exact tokenization.

The adapter labels each accepted sample `kind: native_reported_active_context`, `source: codex-0.179.0:last.totalTokens`, and `independently_verified: false`. Raw `host.usage.occupied_tokens` remains null. No cumulative total is reclassified as current context. Historical 0.163.0 observations retain their earlier unknown status.

## Enable

For reporting alone, add `--context-source codex-native` to a reserved Codex `launch --transport host` or `--transport app-server`. Compaction need not be configured. The launcher checks the executable version with a bounded `--version` query before claiming execution; other versions and other transports/providers reject the option.

For the existing automatic boundary cycle, add both options:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project launch \
  --transport app-server --run RESERVED_RUN_ID --task /path/to/task.txt \
  --evidence docs/report.md --context-window-tokens ACTUAL_CAPACITY \
  --compaction-handoff docs/handoff.json \
  --compaction-host --context-source codex-native
```

The trusted local host still owns safe-boundary assertions, durable handoff updates, unfinished-work status and semantic reconciliation. It no longer needs to obtain occupancy separately. Each [exchange request](codex-automatic-compaction.md) includes `measurement` with the native report. Copy its `used_tokens` into the response and retain the request's capacity. A response cannot replace the native numbers. After native compaction, a new sample must belong to that compaction turn; the old work-turn sample cannot confirm recovered space.

Only a completed owned turn with a matching thread/turn, known native capacity, a positive count within capacity, and a sample received in the last 120 seconds may drive a boundary decision. Native capacity must match the actual launch basis. Missing, stale or conflicting information requests checkpoint rather than falling back to a guessed count. Native reporting is not a continuous telemetry producer for the monitor's separate context hook, nor permission to attach to the current coordinating chat.

`show-execution` retains `host.context_reporting`: inspected CLI version and the latest sample, including native identities, monotonic sequence and receiver timestamp. Compaction observations retain the same explicit source/kind. A reporting failure prevents successful completion of an explicitly native-reporting run. Existing launch, attempt, deadline, evidence and acceptance rules remain in force.

## Bounded Native Validation

Prepare an isolated fixture without model calls:

```sh
python3 scripts/validate_codex_host.py --target /tmp/new-native-context-trial \
  --prepare --seconds 60 --context-source codex-native
```

The saved manifest binds the reporting mode and duration. The [existing live authorization rules](codex-host-preflight.md) apply: one attempt, no retry, quota before/after, no hard account-percentage cap. Once authorized:

```sh
python3 scripts/validate_codex_host.py --target /tmp/new-native-context-trial \
  --live --acknowledge-no-hard-quota-cap
```

The result distinguishes `native_context_reporting_verified` from `occupied_context_verified`. The former requires a completed inference path and an actual native context sample. The latter stays false because this trial has no independent full-context measurement. A short report-only trial does not deliberately fill context or establish native compaction, recovered space, semantic continuation or production thresholds.

The simulated suite exercises the complete native-source cycle across CLI/launcher/bridge/server/host process boundaries. It additionally checks unsupported versions, missing native samples, stale/foreign-turn samples, attempted host substitution, post-compaction freshness, durable evidence and unchanged execution budgets.

One [authenticated native-source trial](codex-native-context-live-validation.md) completed in 45.309 seconds and verified a real report of 25,271 active-context tokens with a native capacity of 475,000. Independent report verification accepted the synthetic handoff. This does not establish independent full-context measurement or real compaction/continuation, and its one-launch allowance is consumed.
