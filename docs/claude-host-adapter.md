<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Claude Code Stream Host Adapter

The optional `host` transport runs a counted Claude Code assignment through the existing guardian launcher with a bridge that observes the documented `stream-json` protocol and can end a turn cooperatively. It implements the accepted [host bridge design](design/claude-host-bridge-proposal.md) and parallels the [Codex App Server adapter](codex-host-adapter.md). It preserves the launcher's execution claim, runtime/progress deadlines, heartbeats, final-evidence contract, and checkpoint integration. The default `exec` transport is unchanged.

Automated tests use a fake `claude` stream server on Windows and Linux. One [live attempt](claude-exec-live-validation.md#attempt-3-host-transport-interrupted) of this transport ran on Windows: it verified the streaming handshake, configuration checks, and rate-limit parsing, and was stopped by a 64 KiB line bound that has since been widened. Two [Linux live attempts](claude-host-live-validation.md) reached their 60-second deadlines: one during sandbox-blocked API retries, one after model/tool activity and report creation outside the sandbox. Both confirmed cooperative SIGINT interruption with a native error result, including productive-work interruption evidence (V2). Successful host completion (V1) remains unverified; any further live attempt needs separate authorization.

## Launch

Use an initialized consuming-project ledger, authorized runtime policy, reserved run, and project instructions as described in the [launcher guide](guardian-launcher.md). Then select the transport explicitly:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project launch \
  --transport host \
  --run RESERVED_RUN_ID \
  --task /path/to/task.txt \
  --evidence docs/report.md
```

`--transport host` dispatches by the plan's provider: Claude runs `scripts/claude_host.py`, Codex runs the existing App Server bridge (`app-server` remains its alias). The command can invoke a paid model; selecting the transport grants no extra launch, changes no provider or model, and authorizes no delegation.

The bridge starts one `claude -p` child with the `exec` argument array plus `--input-format stream-json --replay-user-messages --max-turns 64`, sends the assignment payload as the single user turn, and never resumes, forks, or starts a second turn. Permission mode stays `manual` with prompts denied; writes are limited to the declared `--evidence` paths and `--write-scope` patterns through `--allowedTools`; `--strict-mcp-config` excludes every MCP server not passed explicitly (none are). The bridge never sends or answers the SDK's undocumented stdio control messages.

## Observations

`show-execution --run RESERVED_RUN_ID` retains a bounded `host` summary (`provider: claude`) with:

- `session_id`, reported `confirmed.model`/`confirmed.effort`, the built-in `tools` list, `mcp_servers` (must be empty), `permission_mode_reported`, and `capabilities` from `system/init`.
- Liveness evidence: `turns_observed`, the last 16 tool names, `turn_acknowledged` (the replayed user turn).
- `denials` from `system/permission_denied`, `api_retries`, `compaction_in_progress`, `native_compactions`, and `last_compaction {trigger, pre_tokens}` from `system/status` and `system/compact_boundary`.
- `rate_limits` per documented window (`five_hour`, `seven_day*`) with `used_percent`, `resets_at`, `duration_minutes`; `rate_limit_status`; `quota_rejected`.
- `terminal {subtype, is_error, num_turns, duration_ms, stop_reason}`, `usage`, per-model `model_usage` (its `contextWindow` is capacity), `cost_usd_estimate` with `cost_basis: cli_estimate`, and `interruption` when the launcher requested a stop.
- `context.occupied_tokens` is always `null` with `occupancy_confirmed: false`: the stream exposes no occupancy measurement, and the design omits estimates.

The runtime metadata key `native_host:<run-id>` preserves the latest summary. Summaries never contain message text, tool inputs, or file contents. The bridge does retain the raw provider stream as `host-stream.jsonl` in the run's private execution directory (bounded to 1 MiB per line and 64 MiB in total; a longer line is truncated in the trace and fails the run) so live validations and failures can be diagnosed without re-running a model.

## Fail-Closed Rules

- A configuration mismatch at `init` (attached MCP servers, tools beyond the adapter, a reported model or effort that differs from an explicit request) stops the bridge before any further work; the launcher records `INTERRUPTED` with reason `host_checkpoint` and closes project admission.
- A `rejected` rate-limit window interrupts the turn and requests checkpoint.
- Automatic native compaction observed through `compact_boundary` requests checkpoint after the turn, because the CLI bridge has no semantic revalidation channel; the handoff is not attached.
- Any provider `result` other than `success` without `is_error` and without permission denials is a failure; the launcher's declared-evidence contract applies unchanged.

## Interruption

On a launcher deadline, pressure signal, or checkpoint request, the launcher writes the stop file; the bridge first waits for any in-progress compaction boundary, then sends SIGINT to the `claude` child, the documented way to end a turn, and waits up to 3 seconds for the provider's `result`. The `interruption` record states whether the signal was sent and whether a result arrived. On Windows no documented SIGINT delivery exists for this child, so the record shows `signal_sent: false` and the launcher's process-tree stop remains the actual bound, as with the `exec` transport. The launcher waits four seconds for the bridge before tree cleanup.

## Limits

No occupied-context metering, no cooperating-host `/compact` operation yet (design increment 5), no profile-level `max_turns`/`max_budget_usd` overrides yet (the default turn cap is 64), and no automatic feeding of `rate_limit_event` samples into the monitor (increment 4; the summary already carries normalized windows). Live attempts on Windows and Linux were interrupted; successful host completion remains unverified.

## Observation Ordering

Rate-limit samples receive a wall-clock-seeded sequence that strictly increases within the owned stream. Equal or backwards clock readings cannot produce duplicate or decreasing sample identifiers. This does not alter provider reset timestamps, infer available quota, or establish ordering across separate hosts. The regression uses repeated and decreasing clock readings with a simulated stream.
