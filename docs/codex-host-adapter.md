<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Codex App Server Host Adapter

The optional App Server transport runs a counted Codex assignment through the existing guardian launcher. It records native thread/turn identity, resolved runtime settings, scoped token accounting, and observed compaction events. It preserves the launcher's execution claim, runtime/progress deadlines, heartbeats, final-evidence contract, and checkpoint integration. The default `exec` transport and Claude launcher are unchanged.

The original transport was implemented against the protocol schema generated locally by Codex CLI 0.163.0 and the [official App Server documentation](https://learn.chatgpt.com/docs/app-server). Automated tests use fake servers. An [authenticated smoke validation](codex-host-live-validation.md) verified one invocation and independently accepted report; a [live compaction diagnostic](codex-compaction-live-validation.md) verified a native item lifecycle on an isolated read-only fork. The later [0.179.0 native reporting validation](codex-native-context-live-validation.md) verified active-context reports. Independent full-context measurement, measured space recovery and production continuation remain unverified.

## Launch

Use an explicitly initialized consuming-project ledger, authorized runtime policy, reserved run, and project instructions as described in the [launcher guide](guardian-launcher.md). Then select the new transport explicitly:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project launch \
  --transport app-server \
  --run RESERVED_RUN_ID \
  --task /path/to/task.txt \
  --evidence docs/report.md
```

This command can invoke a paid model. Selecting the transport does not grant an additional launch, change the selected provider/model, or authorize delegation. `app-server` is Codex-only; the provider-neutral `--transport host` dispatches Codex plans to this same bridge and Claude plans to the [stream host adapter](claude-host-adapter.md). It does not attach to an existing chat, this coordinating conversation, or a shared daemon.

When `guardian_compaction` is enabled, also supply the actual host-confirmed capacity through `--context-window-tokens` and the saved workspace-relative JSON handoff through `--compaction-handoff`. See the [compaction guide](guardian-compaction.md). Unknown capacity is not invented; a later conflicting native capacity requests checkpoint.

The bridge runs `codex app-server --stdio` inside the launcher's owned process tree. Initialization starts no model turn. By default the client starts one fresh thread and one explicit model turn, supplies role instructions, requests workspace-write sandboxing and approval policy `never`, and checks the returned workspace, sandbox/approval policy, and explicit runtime choices before submitting work. Unsupported protocol requests, unexpected approval/tool/authentication requests, or runtime rerouting stop the operation rather than silently selecting a fallback.

The locally generated 0.163.0 schema distinguishes `sandbox: "workspace-write"` in the request from the returned sandbox policy's `type: "workspaceWrite"`. The adapter follows these version-specific wire values rather than assuming that request and response spellings match.

## Observations and Recovery

`show-execution --run RESERVED_RUN_ID` retains a bounded `host` summary with:

- The counted run ID, native thread ID, native turn ID, and terminal status.
- Native resolved model/effort values when returned. These establish thread configuration, not model entitlement or a benchmark of actual reasoning.
- Separate `last` and cumulative `total` accounting counters and nullable native model capacity.
- The number of distinct observed compaction item lifecycles and a separate semantic-revalidation flag.

The runtime metadata key `native_host:<run-id>` preserves the latest summary, including an interruption acknowledgment received during process cleanup. Runtime state remains private and excluded from checkpoint commits. Operational summaries are recorded rather than a complete native conversation transcript; declare final artifact paths for reviewable task output. Completion and token use do not confirm progress or accept the handoff automatically.

A native request acknowledgment does not establish completion. Interruption requires a terminal turn event. Native compaction requires its observed item start/completion lifecycle and a completed compaction turn. Duplicate terminal events cannot reopen a turn; events for other threads/turns are ignored. Native errors, malformed output, missing confirmations, disconnection, or capacity mismatch request a project checkpoint without automatic reconnect/retry.

The parent keeps its existing independent heartbeat and deadlines while native output is silent. Before final process-tree cleanup it writes a cooperative stop request (`interrupt.request`, passed to the bridge as `host_settings.stop_file`) inside the run's own execution directory and waits briefly; the bridge polls that file between native events and then requests `turn/interrupt` for its exact owned thread/turn. The file protocol is provider-neutral and works identically on POSIX and Windows; it replaced the earlier SIGUSR1 signal. Confirmation is retained when available; cleanup still stops the owned tree when confirmation is unavailable. This is not a guarantee of remote-provider cancellation or termination of unrelated/background processes outside that tree.

The client bounds each request, writes, JSON lines (64 KiB), total received output (4 MiB), and pending operational events (128). The parent retains its own output/runtime limits. A transport timeout or malformed stream never creates another execution claim or replenishes an allowance.

A checkpoint request closes project admission even without an account binding. Automatic recovery documents and authorized Git preservation still require the [monitor binding](guardian-monitor.md), `auto_checkpoint`, and a current `save-work` record. Saving waits for supervised writers to stop. Without that binding, the coordinator must explicitly preserve the checkpoint. After reconciliation, use the normal project/context/quota resume commands; old assignments remain consumed.

## Context Measurement and Compaction

The default transport keeps accounting counters and model capacity separate from context measurements: `host.usage.occupied_tokens` remains null and `occupancy_confirmed` remains false. Cumulative usage may exceed capacity. The opt-in [versioned native source](codex-native-context.md) uses the explicitly inspected 0.179.0 TUI contract for `last.totalTokens` and retains a separate, clearly labeled native active-context report. It is not an independent full-context measurement and does not feed or clear the monitor context gate. Required continuous context telemetry still needs a reliable consuming-host integration.

One [authenticated native reporting trial](codex-native-context-live-validation.md) confirmed this optional source through the counted launcher in 45.309 seconds. Its synthetic report was independently verified and accepted; no native compaction or production continuation was exercised.

The default CLI bridge observes provider automatic compaction requested by native settings and requests checkpoint rather than claiming safe continuation. The opt-in [`--compaction-host` exchange](codex-automatic-compaction.md) adds trusted measurements and semantic acknowledgment at completed work boundaries, supervised native compaction and one continuation per verified compaction. Unrequested native compaction during work still requests checkpoint. The top-level `compaction.confirmed` remains unknown; inspect `host.compaction_control` and the durable compaction session for supervised results. Native event confirmation and semantic revalidation are distinct facts.

For a cooperating in-process host, `CodexAppServer.compact(...)` provides an explicit operation integrated with `Compaction.request/confirm`. It requires an idle native turn, an asserted safe boundary, the matching run/workspace, a durable handoff, actual pre/post context measurements, and trusted semantic revalidation. The method invokes the native compaction operation only after the controller grants `COMPACT`. Native lifecycle confirmation alone cannot replace the supplied measurement and revalidation callbacks. Native failure or unavailable host callbacks latch checkpoint while preserving the consumed attempt. Quota gates, the two-request allowance, source hashes, and the 80%-occupied fallback continue to apply.

This library is a trusted host primitive; it does not reserve or claim a run itself. The public launcher bridge is the counted execution path. A custom host must integrate its own ownership/claim management before model operations and must not use a new client to bypass work budgets. The default CLI bridge starts no extra model turns to perform rereading or diagnosis. The optional host cycle permits only bounded continuation of the original assignment after verified compaction; the trusted host supplies revalidation first.

## Validation and Remaining Work

```sh
python3 -m unittest discover -s test -p test_guardian_codex_host.py -v
python3 -m unittest discover -s test -q
python3 scripts/validate_adapters.py
```

Fake-server coverage exercises initialization without turns, native IDs and settings, public CLI launch, final evidence, accounting/context separation, malformed and oversized messages, output limits, request deadlines, duplicate/foreign events, permission refusal, rerouting, confirmed interruption, native compaction plus host revalidation, callback failures, and checkpoint preservation after writers stop. The existing [simulated lifecycle](guardian-lifecycle-validation.md) separately covers verified Git push and continuation.

Independent full-context measurement, live validation of the CLI host exchange and continuation, validation beyond the single authenticated smoke invocation, existing-chat attachment, multi-host supervision, and crash/orphan adoption remain separate work. A live trial requires a separately authorized usage allowance; no automatic live probe is part of setup or the tests.

See the [read-only preflight and bounded trial guide](codex-host-preflight.md) for the authenticated account check, isolated fixture preparation, and explicit live opt-in. Account-read success does not establish model execution or occupied-context metering.

An [isolated native compaction diagnostic](codex-compaction-trial.md) can fork the completed smoke history and issue one bounded compaction request without another work turn. It cannot bypass production context/revalidation gates or authorize continuation.

A live post-compaction usage snapshot reported positive `last.totalTokens` with zero input/output counters and unchanged cumulative totals. The adapter preserves that shape without treating it as incremental billing or confirmed context occupancy.
