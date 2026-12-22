<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Claude Code Host Bridge Proposal

- Status: Accepted design baseline
- Design version: 1
- Date: 2026-11-11
- Acceptance: the user resolved the open decisions on 2026-11-11 by selecting the recommended option for each (section 7) and authorized implementation in the planned increments. Acceptance does not authorize live model invocations; each live validation needs its own explicit authorization. No independent audit is claimed.
- Implementation: increments 1 and 2 of section 8 are implemented (`src/guardian/claude_host.py`, `scripts/claude_host.py`, launcher `--transport host`; see the [adapter guide](../claude-host-adapter.md)) with fake-server coverage on Windows and Linux. Increment 3 has [Linux interruption evidence](../claude-host-live-validation.md) both during API retries and productive model/tool work (V2); successful host completion (V1) remains pending. Increments 4 to 6 (quota binding, cooperating-host compaction, Windows interruption experiment) remain pending.
- Related designs: [Guardian v1](guardian-proposal.md) (section 2, "integrate host observation and cancellation separately for each supported runtime"), [quota/context checkpoints](guardian-quota-checkpoint-proposal.md), the implemented [Codex App Server adapter](../codex-host-adapter.md), and the [Claude exec live validation](../claude-exec-live-validation.md).
- Scope: a counted, opt-in host transport for Claude Code specialists that gives the guardian the same observation, interruption, compaction, and quota signals it already has for Codex, within the documented Claude Code stream protocol.
- Non-goals: nested delegation, answering permission prompts on the model's behalf, resuming prior conversations, replacing the default `exec` transport, or any dependency on undocumented wire formats.

## 1. Problem

The default `exec` transport runs `claude -p` as a fresh process and reads its `stream-json` output. It is enough to complete a bounded assignment, as the [second live attempt](../claude-exec-live-validation.md#attempt-2-completed-and-accepted) showed, but the guardian is blind and mute while the process runs:

- Interruption is process-tree termination only. The first live attempt lost 60 seconds after a denied write because nothing could end the turn earlier, and no `result` event survived cleanup.
- Native compaction, context occupancy, and session identity are not observed, so the [compaction policy](../guardian-compaction.md) cannot be confirmed for Claude and the bounded [fresh-context recovery](../guardian-context-recovery.md) is Codex-only.
- Quota telemetry present in the stream (`rate_limit_event`) is discarded, while the monitor's Claude binding can only accept samples supplied by hand.
- Observed facts about the run (model, tools, MCP servers, permission mode, denials, per-model usage) are parsed ad hoc in the launcher instead of being retained as a host summary like `native_host:<run-id>` for Codex.

Guardian v1 section 2 requires that in-flight enforcement be labeled unavailable when the host cannot observe or cancel active runs. Today that label applies to every Claude run.

## 2. What the Protocol Actually Offers

The design below uses only mechanisms with the status "Documented" or "Observed" in this table. Items marked "Undocumented" are excluded on purpose; see section 9.

| Capability | Mechanism | Status | Source |
| --- | --- | --- | --- |
| Session identity, model, tools, MCP servers, permission mode, feature capabilities | `system/init` message (`session_id`, `model`, `tools`, `mcp_servers`, `permissionMode`, `effort`, `capabilities`) | Documented; observed 2026-11-11 (`permissionMode` reported `default` for a `manual` request) | Agent SDK TypeScript reference; live records |
| Streaming input (multi-turn stdin) | `--input-format stream-json`, user messages `{"type":"user","message":{"role":"user","content":...}}`; `--replay-user-messages` echoes them for acknowledgment | Documented | streaming-vs-single-mode, CLI reference |
| End the current turn | SIGINT to the CLI process ("send SIGINT, or call the Agent SDK's `interrupt()`, before you stop the process"); SIGTERM exits 143 with no result | Documented for POSIX signals; Windows delivery unverified | headless guide |
| Interrupt over stdio (`control_request` subtype `interrupt`) | SDK-internal envelope | Undocumented | not found in official docs |
| Native compaction event | `system/compact_boundary` with `compact_metadata.trigger` (`manual`/`auto`) and `pre_tokens`; `system/status` with `status: "compacting"` while it runs | Documented | TypeScript reference, skills guide |
| Host-requested compaction | `/compact` sent as a prompt (emits `compact_boundary`, or ends `success` with "Not enough messages to compact") | Documented | skills guide |
| Compaction window | `--autocompact <auto|tokens>` (100k-1M), `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` | Documented (already used by `Compaction.native_plan`) | CLI reference, env-vars |
| Summary steering and post-compaction notice | `PreCompact` hook (stdout becomes summary instructions; can block) and `PostCompact` hook (`compact_summary`) | Documented; inline delivery through `--settings <json>` is documented for settings keys, hook-array merge semantics are not | hooks reference, CLI reference |
| Occupied context | `contextWindow` in `result.modelUsage` is capacity, not occupancy. Occupancy routes: SDK `get_context_usage()` (no wire shape), or `/context` as a prompt adding `context_usage` to an assistant message (fields unverified) | No documented stream field for occupancy | TypeScript/Python references |
| Quota | `rate_limit_event` with `status` (`allowed`/`allowed_warning`/`rejected`), `rate_limit_type` (`five_hour`, `seven_day`, ...), `utilization` 0..1, `resets_at`; emitted on status changes | Documented at SDK level; observed wire shape `rate_limit_info.unifiedWindows.<type>.{utilization,resetsAt,status}` | Python reference; live records |
| Permission denials | `system/permission_denied` (`tool_name`, `tool_use_id`, `decision_reason`) and `result.permission_denials` | Documented; observed | TypeScript reference; live records |
| Answering permission prompts from the host | `--permission-prompts host` with `can_use_tool` control requests | Response semantics documented at SDK level; wire shape undocumented | user-input guide |
| Terminal accounting | `result` with `subtype` (`success`, `error_max_turns`, `error_during_execution`, `error_max_budget_usd`, ...), `usage`, `modelUsage` per model, `num_turns`, `duration_ms`, `total_cost_usd` (client-side estimate) | Documented; observed | agent-loop reference; live records |
| Bounds | `--max-turns`, `--max-budget-usd` (estimate; the turn reaching the cap completes) | Documented | CLI reference, headless guide |
| MCP isolation | `--strict-mcp-config` excludes project, user, plugin, and claude.ai servers | Documented; observed (`mcp_servers: []`) | CLI reference; live record |
| Hook/MCP-free execution | `--bare` skips hooks and MCP but never reads OAuth credentials | Documented; unusable for subscription login | headless guide |

Version gates satisfied by CLI 2.1.322: `--permission-prompts` (2.1.259), interrupt receipt capability (2.1.205), `--autocompact` (2.1.221).

## 3. Design

### 3.1 Components

```mermaid
flowchart LR
    L[Launcher<br/>transport=host] -- prompt.json on stdin<br/>stop file --> B[scripts/claude_host.py<br/>bridge process]
    B -- argv flags, user turns --> C[claude -p<br/>--input-format stream-json]
    C -- stream-json events --> B
    B -- guardian.host / guardian.checkpoint<br/>JSON lines --> L
    B -- native_host:&lt;run&gt; summary --> DB[(controller ledger)]
    L -- pulses, deadlines, terminal state --> DB
```

- `src/guardian/claude_host.py`, class `ClaudeStreamHost`: owns one `claude` child, parses the stream, keeps a bounded summary, performs the interruption and optional compaction operations. Trusted host primitive like `CodexAppServer`; it does not reserve or claim runs.
- `scripts/claude_host.py`: the counted bridge the launcher starts. Mirrors `scripts/codex_host.py`: validates the consumed claim and plan fingerprint, admits against the monitor, starts exactly one session and one work turn, publishes summaries, polls the stop file, and exits non-zero on any protocol failure.
- Launcher: a provider-neutral transport name `host` that dispatches to the Codex or Claude bridge by the plan's provider. `app-server` remains as an alias for Codex. `exec` is unchanged and stays the default.
- Shared with Codex: `compat` process primitives, the stop-file protocol, `guardian.host`/`guardian.checkpoint` event types, the `native_host:<run-id>` metadata key, and `ContextRecovery.validate_plan` extended to accept the Claude host.

### 3.2 Command line

The bridge builds on the validated `exec` arguments and adds streaming input and explicit bounds:

```
claude --print --verbose --output-format stream-json --input-format stream-json --replay-user-messages
       --permission-mode manual --permission-prompts none --strict-mcp-config
       --tools <adapter list> --allowedTools Edit(<evidence>) Write(<evidence>)
       --append-system-prompt <adapter instructions + preservation>
       [--model M --effort E] [--autocompact <threshold>] --max-turns <n>
```

- `--max-turns` is derived from policy (proposed: `max_turns` in the routing profile, default 64) so a looping specialist ends with `error_max_turns` instead of running to the wall-clock deadline.
- `--max-budget-usd` is offered as an optional profile field. It is a client-side estimate that can overshoot by one response and counts subagent spend; it is not a quota guarantee and is recorded as such.
- No `--resume`, `--continue`, `--bare`, `bypassPermissions`, `--mcp-config`, or `--permission-prompt-tool`.

### 3.3 Lifecycle and event mapping

```mermaid
sequenceDiagram
    participant L as Launcher
    participant B as Bridge
    participant C as claude -p
    L->>B: prompt.json (assignment, task, host_settings)
    B->>C: spawn with argv above
    C-->>B: system/init (session_id, model, tools, mcp_servers, capabilities)
    B-->>L: guardian.host {confirmed, session_id}
    B->>C: user turn = encoded assignment payload
    loop until result
        C-->>B: assistant / user(tool_result) / system/* / rate_limit_event
        B-->>L: guardian.host on change
        L->>B: interrupt.request (deadline, pressure, checkpoint)
        B->>C: SIGINT (POSIX) — end the turn
    end
    C-->>B: result {subtype, usage, modelUsage, permission_denials}
    B-->>L: turn.completed-equivalent terminal line
    B->>C: close stdin, stop tree
```

| Stream event | Host summary field | Guardian effect |
| --- | --- | --- |
| `system/init` | `session_id`, `confirmed.model`, `confirmed.effort` (from `effort` when present), `tools`, `mcp_servers` count, `permission_mode_reported`, `capabilities` | Mismatch between requested and reported model, non-empty `mcp_servers`, or a tool list beyond the adapter's stops the bridge before the work turn (`guardian.checkpoint`, reason `host_configuration_mismatch`). A reported permission mode other than `manual` is recorded, not fatal, until the CLI's naming is confirmed. |
| `assistant` / `user` | `turns_observed`, last tool names (bounded ring of 16) | Liveness evidence for the launcher's progress clock; never a verified milestone. |
| `system/permission_denied` | `denials` (bounded) | Recorded. The run still ends by provider result; `permission_denials` in `result` already marks it failed. |
| `system/status` `compacting` | `compaction_in_progress` | Interruption requests wait for the boundary or the deadline, whichever first. |
| `system/compact_boundary` | `native_compactions += 1`, `last_compaction {trigger, pre_tokens}` | Same rule as Codex: automatic compaction without host semantic revalidation requests `CHECKPOINT` (`guardian.checkpoint`, reason `native_compaction_unrevalidated`). |
| `rate_limit_event` | `rate_limits[type] = {utilization, resets_at, status}` | Optional normalized sample to the monitor (section 3.6). `rejected` requests checkpoint immediately. |
| `system/api_retry` | `api_retries` | Recorded; repeated retries extend nothing. |
| `result` | `terminal {subtype, is_error, num_turns, duration_ms, stop_reason}`, `usage`, `model_usage` per model (`contextWindow` kept as capacity only), `cost_usd_estimate` | `success` without `is_error` and without denials is the only completion; every other subtype is a provider failure. The launcher's declared-evidence contract applies unchanged. |

The summary is bounded (16 KiB serialized) and never contains message text, tool inputs, or file contents; declared evidence files carry the task output.

### 3.4 Interruption

The launcher keeps its existing behavior: write `interrupt.request`, wait a bounded time, then stop the process tree. The bridge adds the cooperative step that `exec` lacks:

1. On stop request, if a turn is in progress, send SIGINT to the `claude` child (documented turn-ending signal) and keep reading until a `result` arrives or a short deadline (proposed 5 s, configurable) expires.
2. Record `interruption {requested_at, signal_sent, result_received, terminal_reason}` in the summary and publish it before exiting non-zero.
3. Close stdin, then let the normal `compat.stop_tree` run.

On Windows there is no documented equivalent of SIGINT delivery to a child created in its own process group. The implementation plan includes one bounded experiment with `CTRL_BREAK_EVENT`; until it is verified, the bridge records `signal_sent: false` and the launcher's existing tree stop applies, exactly as today. The guardian must keep labeling Windows in-flight cancellation as process termination, not turn interruption, in line with Guardian v1 section 2.

### 3.5 Compaction

Two modes, both reusing the existing [compaction policy](../guardian-compaction.md) without new authority:

- Native requested (`--autocompact` from `Compaction.native_plan`, already implemented for `exec`): the bridge now observes the `compact_boundary` and applies the Codex rule, checkpoint rather than claimed continuation, because the CLI bridge has no semantic revalidation channel.
- Cooperating host (in-process library use only): `ClaudeStreamHost.compact(...)` sends `/compact` as a user turn after `Compaction.request` returns `COMPACT`, waits for `status: compacting` to clear and the `compact_boundary`, then calls `Compaction.confirm` with the host-supplied `measure_after` and `revalidate` callbacks. A `PreCompact` hook passed inline through `--settings` can inject the preserved handoff path and the "re-read governing sources" instruction into the summary; because inline hook merging is not documented, this is optional and must be verified against the installed CLI before use.

Occupancy stays unmeasured by default. The proposal records three candidate sources and adopts none until one is validated end to end: the SDK's `get_context_usage()` (requires the SDK dependency), `/context` as a prompt (wire fields unverified, costs a turn), or an estimate from the last request's `input + cache_read + cache_creation` tokens (an inference about the prompt size, not a measurement; it would be stored as `occupancy_estimate` with `occupancy_confirmed: false`). The [fresh-context recovery](../guardian-context-recovery.md) path, which needs no occupancy, is extended to Claude by starting a new `claude -p` process; that is the recommended fallback for projects that allow optional telemetry.

### 3.6 Quota

`rate_limit_event` is the first Claude account signal available without an API. Proposed handling:

- The bridge normalizes each event into the monitor's sample shape: one window per `rate_limit_type` with `duration_minutes` 300 for `five_hour`, 10080 for `seven_day*`, `used_percent = utilization × 100`, `resets_at`, and `exhausted = (status == "rejected")`. Unknown types are kept as windows with their raw name.
- Feeding the monitor is opt-in per project (`monitor_binding.provider = "claude-stream"`). Samples are event-driven, not polled, so the registry must treat the latest sample as current only within the configured poll interval and otherwise mark it stale rather than fabricating freshness.
- A `rejected` status or `allowed_warning` crossing the configured weekly threshold triggers the existing drain and checkpoint sequence; the bridge requests interruption through the same stop path.

## 4. Authority and Safety Boundaries

- The bridge never answers permission prompts. `--permission-prompts none` and `--allowedTools` limited to declared evidence remain the only write authorization; `can_use_tool` is out of scope while its wire shape is undocumented.
- No bypass modes, no `--resume`, no nested agents, no `--mcp-config`. `--strict-mcp-config` is mandatory for the host transport.
- The bridge does not use `control_request`/`control_response` or any other envelope absent from official documentation. If a future CLI documents them, that becomes a separate increment.
- One session, one work turn. Compaction turns (`/compact`) are the only additional turns and are counted by the compaction policy, not as launches.
- Host summaries are observations. They never confirm progress, resolve findings, approve designs, or accept handoffs; the coordinator's `confirm-progress`/`accept-completion` path is unchanged.
- Bounded everything: 1 MiB per stream line and 64 MiB total output (Claude lines carry whole tool results; the first live host attempt tripped a 64 KiB bound on a `Read` result), 128 pending events, 16 KiB summary, per-request deadlines, and the launcher's run/progress clocks.

## 5. Configuration and Schema Changes

| Item | Change | Compatibility |
| --- | --- | --- |
| Launcher `--transport` | add `host` (provider-dispatched); keep `app-server` as Codex alias | existing CLI calls unchanged |
| Routing profile | optional `max_turns` (default 64) and `max_budget_usd` (default none) | absent fields keep today's behavior |
| `host_settings` in `prompt.json` | add `provider`, `max_turns`, `max_budget_usd`, optional `autocompact_tokens`, `cost_estimate_only: true` | Codex bridge ignores new keys |
| Host summary v1 | Claude variant with `session_id`, `capabilities`, `rate_limits`, `interruption`, `model_usage`; `thread_id`/`turn_id` remain `null` | consumers already tolerate nulls |
| `ContextRecovery.validate_plan` | accept `(provider=claude, transport=host)` | Codex path unchanged |
| Monitor binding | optional provider `claude-stream` for event-driven samples | existing `codex` and `external` bindings unchanged |

## 6. Verification Plan

Fake-server coverage, no model calls:

1. A fake `claude` stream server with modes for success, `error_max_turns`, `error_during_execution`, permission denial, `compact_boundary` after `status: compacting`, `rate_limit_event` sequences (`allowed` → `allowed_warning` → `rejected`), oversized lines, malformed JSON, disconnect, and a SIGINT handler that emits `result` with an interrupted terminal state.
2. Launcher tests proving `host` dispatches by provider, `app-server` still works, configuration mismatch at `init` stops before the work turn, automatic compaction latches checkpoint, `rejected` quota drains, and interruption publishes `interruption` with the received result.
3. Monitor tests for event-driven sample freshness and the `claude-stream` binding.
4. Platform runs on Windows and WSL as in the current suite.

Live validation, each a separately authorized single invocation recorded like the existing `*-live-validation.md` documents:

- V1: host transport completion on Windows with independent handoff verification (parallels the accepted `exec` run).
- V2: deadline interruption on POSIX (WSL or Linux): confirm SIGINT yields a `result` and the ledger records `INTERRUPTED` with the provider's terminal reason.
- V3: the Windows `CTRL_BREAK_EVENT` experiment; a negative result is recorded as such and leaves the tree-stop fallback.
- V4: one `/compact` observation on a diagnostic session to confirm `compact_boundary` and `status` shapes before the cooperating-host compaction is enabled anywhere.

Acceptance of the design requires the fake coverage and V1; V2 to V4 gate the corresponding features individually.

## 7. Decisions

Resolved on 2026-11-11; the user selected the recommended option in each case.

| # | Question | Decision | Rationale |
| --- | --- | --- | --- |
| 1 | Dependency policy | Stdlib-only stdio host. An optional `claude-agent-sdk` adapter remains a possible later increment with the same contracts. | No new dependency, mirrors the Codex adapter, every mechanism used is documented. |
| 2 | Quota ingestion | Only through an explicit `claude-stream` monitor binding. | Consistent with the opt-in monitor; the host transport alone must not change account gating. |
| 3 | Turn and cost bounds | `max_turns` defaults to 64; `max_budget_usd` is unset unless a profile sets it. | A turn cap stops loops without inventing a cost model; the USD cap is an estimate and stays explicit. |
| 4 | Occupancy estimate | Omitted. The host records capacity (`contextWindow`) and leaves occupancy null until a validated source exists. | Avoids any reading of a prompt-size inference as a measurement. |
| 5 | Transport naming | `host`, dispatched by provider; `app-server` kept as the Codex alias. | One operator-facing name; existing commands keep working. |

## 8. Implementation Plan

1. `ClaudeStreamHost` library with the fake server and unit coverage; no launcher change yet.
2. Launcher `host` transport, bridge script, `host_settings` extension, recovery validation, docs (`docs/claude-host-adapter.md`), and the Windows/WSL suite.
3. Live V1 and V2; update the launcher guide's platform notes with the outcome.
4. Quota ingestion (`claude-stream` binding) and the `rate_limit_event` normalizer, behind the explicit binding.
5. Compaction observation (always on for the host transport) and the opt-in cooperating-host `/compact` operation after V4.
6. Windows interruption experiment (V3) and, depending on decision 1, the optional SDK adapter.

Each step is a separate conventional commit with doc updates, following the repository's existing increment pattern.

## 9. Alternatives Considered

- **Reverse-engineer the SDK's stdio control protocol.** It would provide cross-platform `interrupt` and `set_permission_mode` today, but it is explicitly undocumented and already changed between CLI versions (`interrupt_receipt_v1` gating). Rejected; the design feature-detects `capabilities` and waits for documentation.
- **Agent SDK as the only host.** Documented `interrupt()`, `get_context_usage()`, hooks, and `can_use_tool` callbacks. Costs a pinned third-party dependency in a stdlib toolkit, hides the transport, and does not remove the CLI subprocess. Kept as optional decision 1.
- **Hooks-only supervision** (`Stop`, `PreToolUse`, `PreCompact` through `--settings`). Useful for steering summaries, but hooks run inside the watched process and cannot interrupt it from outside or observe its death; Guardian v1 rules them out as a watchdog.
- **Keep `exec` and improve the task text.** Cheapest, and it already works for short reports, but it cannot end a turn, observe compaction, or read quota, which is the gap this proposal exists to close.

## Version History

| Version | Date | Decision | Scope |
| --- | --- | --- | --- |
| 1 | 2026-11-11 | Draft submitted for user review | Claude Code host transport over documented stream-json mechanisms; interruption, compaction observation, quota ingestion, bounds, and verification plan |
| 1 | 2026-11-11 | User resolved the five open decisions with the recommended options and accepted the baseline | Section 7 recorded; implementation proceeds by the section 8 increments |
