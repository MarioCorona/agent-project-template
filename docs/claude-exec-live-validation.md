# Claude Code Exec Live Validation (Windows)

Two separately authorized single-invocation attempts on 2026-11-11, both on Windows 11 with native CPython 3.13.7, Claude Code 2.1.322 (`claude.exe`), and claude.ai login. The [first](#attempt-1-interrupted) verified the Windows transport path and failed on workspace-trust permission gating; the [second](#attempt-2-completed-and-accepted), after the launcher change in `cf25aca`, completed and passed independent handoff verification.

## Attempt 2: Completed and Accepted

Toolkit revision under test: `cf25aca` (command-line `--allowedTools` write rules derived from declared evidence, plus `--strict-mcp-config`). Fresh fixture `claude-exec-trial-2`, same harness bounds: 60-second run/progress, one attempt, no retry.

### Observed execution

- One launch completed with exit code zero in 42.893 seconds including launcher overhead; the provider reported `duration_ms` 38626 and 11 turns.
- The `result` event was `success`, `is_error: false`, `permission_denials: []`. The ledger reached `COMPLETED`, sequence 10: one start transition, eight runner pulses, one artifact-bearing terminal handoff.
- The report `docs/audits/EXEC-SMOKE.md` was created: 169 words, SHA-256 `b75fab0698f0315a1b5155a33f5955987b921e80d93f08e6ff889844993afe8d`. It contains the three required statements, lists the tools it used (`Read`, `Glob`, `Write`), and reports its own verdict as `INCOMPLETE until independently verified`.
- Tool calls observed in the stream: eight `Read`, one `Glob`, one `Write`; no `Bash`. The init event listed exactly the five requested built-in tools and `mcp_servers: []`, confirming that `--strict-mcp-config` excluded the operator's user-level servers and connectors that attempt 1 had loaded.
- `stderr` still warned that the fixture's `.claude/settings.json` allow entries were ignored (untrusted workspace); the write succeeded because the command-line `Edit(...)`/`Write(...)` rules do not depend on trust.
- All 32 generated files were byte-identical afterwards; no unexpected files. The child process tree was absent after completion.
- Counters: one launch, one guardian call, one recovery reservation retained, one remaining launch; no retry.

### Usage

| Scope | Value |
| --- | ---: |
| Input tokens (uncached) | 98 |
| Cache read input tokens | 59,323 |
| Cache creation input tokens | 27,016 |
| Output tokens (incl. 372 thinking) | 2,330 |
| CLI-reported `total_cost_usd` | 0.67263075 |

These are CLI-reported counters for the final result event. The cost figure is the CLI's estimate and is not a verified billing total for a subscription account. One `rate_limit_event` reported the seven-day window at utilization 0.02 with `status: allowed`, identical to attempt 1; it does not establish attributable consumption.

### Independent handoff verification

Provider completion left acceptance `UNVERIFIED` with one unconfirmed final milestone. The coordinator inspected the report path, word count, required statements, hash, fixture integrity, process cleanup, MCP isolation, and counters, then recorded `confirm-progress` (sequence 10, verifier `coordinator`) and `accept-completion` naming the single acceptance criterion. Both returned `design_approved: false`. This accepts the transport smoke handoff only; it is not an audit `PASS` or design approval.

### What remains unverified

Reported permission mode was again `default` for a `manual` request. Explicit model/effort profiles, Linux live execution, cancellation under provider load, native compaction, occupied-context metering, and native named-subagent discovery were not exercised. The one-attempt allowance of fixture `claude-exec-trial-2` is consumed; no further live launch is authorized by this record.

## Attempt 1: Interrupted

Toolkit revision under test: `d9f03271c2f9efeef99120f0fa43dbd806cc7b8c`.

### Authorization and scope

The user authorized one invocation through the [Claude exec trial harness](claude-exec-preflight.md) with the saved 60-second run/progress bound, no retry, and acknowledgment that Claude exposes no account quota API. This was the first live Claude Code launch attempted from this toolkit and the first live launch of any provider from Windows. Preflight recorded version and login state only; no identity fields were saved.

The fixture was a fresh initializer-generated project (32 files) with Claude-only adapters, an inherited profile, one guardian assignment, and a fixture-scoped `.claude/settings.json` allowing `Read`, `Glob`, `Grep`, and file writes under `docs/audits/`. The harness stripped ten `CLAUDE*` variables inherited from the parent Claude Code session so the child ran as a plain CLI.

### Observed result: `INTERRUPTED` (`run_timeout`)

- The launcher stopped the child after 60.517 seconds (exit code 1 from `taskkill`). No `result` event arrived, so inference completion is **not** verified; usage and cost remain unknown.
- The ledger ended at `INTERRUPTED`, sequence 13: one start transition, eleven five-second runner pulses, one terminal transition. Acceptance is 0. Counters: one launch, one guardian call, one recovery reservation retained; no automatic retry.
- The child process tree was absent after cleanup (`child_process_alive: false`). All 32 generated files were byte-identical afterwards; no unexpected files appeared.
- No report was written: `docs/audits/EXEC-SMOKE.md` does not exist.

#### Root cause

`stderr` recorded: *"Ignoring 5 permissions.allow entries from .claude/settings.json: this workspace has not been trusted."* Claude Code applies a project's `permissions.allow` only after the workspace trust dialog has been accepted (or `projects[<path>].hasTrustDialogAccepted` is set in `~/.claude.json`). The fixture was never opened interactively, so the scoped allow rules were discarded.

The agent read the six governing documents, `EXEC_TRIAL.json`, and the task, confirmed no prior report existed, composed a 162-word report, and called `Write`. With permission mode `manual` and `--permission-prompts none`, the CLI denied it (`permission_denied`, reason `asyncAgent: no approval surface in this session`). The model then continued thinking until the run deadline; the launcher's cancellation path, not a provider terminal event, ended the run.

#### What this run did establish

- The Windows `compat` path works end to end with a real provider: `claude.exe` resolved from `PATH`, threaded pipe reading parsed 56 stream-json events, the `system/init` event confirmed model `claude-fable-5-1` (effort not reported), and `taskkill /T` removed the tree inside the launcher's bound.
- The launcher's `exec` argument array is accepted by Claude Code 2.1.322 (`--print`, `stream-json`, `--permission-mode manual`, `--permission-prompts none`, `--tools`, `--append-system-prompt`).
- Reading tools ran without prompts; the fixture's write boundary was enforced by the CLI exactly as the launcher intends when no rule authorizes a path.

#### Additional observations

1. **User-level MCP servers were attached to the specialist.** The init event listed 71 tools: the five requested built-ins plus 66 `mcp__*` tools from the operator's user-scope and claude.ai connectors (a Jira server, Docs, Drive, Calendar, Gmail; several `connected`). `--tools` restricts only the built-in set. A supervised specialist should not inherit the operator's personal connectors; `--strict-mcp-config` would exclude them.
2. **Reported permission mode was `default`**, although `manual` was requested; the CLI help lists both as distinct choices. Treat the requested value as unconfirmed.
3. **Quota telemetry exists in the stream.** Two `rate_limit_event` entries reported a `seven_day` window at utilization 0.02 (same reset epoch, `status: allowed`, overage disabled). This is a candidate source for the monitor's `external` binding; it is not yet consumed.
4. **Agent self-report was inaccurate.** The drafted report claimed "Read, Glob, and Write functioned without a permission prompt" before the Write was denied. Process output and ledger state, not agent prose, remain the evidence.

### Evidence and limits of attempt 1

Prompt, raw stdout/stderr, the launcher observation, preflight, and the SQLite ledger of both attempts remain in each fixture's private `.agent-runtime/` directory and are not published. Each fixture's one-attempt marker is consumed; the harness refuses reruns.

Attempt 1 alone did not establish successful Claude Code inference. Its findings drove the launcher change (`--allowedTools` from declared evidence, `--strict-mcp-config`) that attempt 2 then confirmed live; see the [preflight guide](claude-exec-preflight.md#findings-from-the-first-live-attempt).
