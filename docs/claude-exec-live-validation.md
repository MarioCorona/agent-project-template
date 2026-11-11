# Claude Code Exec Live Validation (Windows)

Date: 2026-11-11. Toolkit revision under test: `d9f03271c2f9efeef99120f0fa43dbd806cc7b8c`. Host: Windows 11, native CPython 3.13.7, Claude Code 2.1.322 (`claude.exe`), claude.ai login.

## Authorization and Scope

The user authorized one invocation through the [Claude exec trial harness](claude-exec-preflight.md) with the saved 60-second run/progress bound, no retry, and acknowledgment that Claude exposes no account quota API. This was the first live Claude Code launch attempted from this toolkit and the first live launch of any provider from Windows. Preflight recorded version and login state only; no identity fields were saved.

The fixture was a fresh initializer-generated project (32 files) with Claude-only adapters, an inherited profile, one guardian assignment, and a fixture-scoped `.claude/settings.json` allowing `Read`, `Glob`, `Grep`, and file writes under `docs/audits/`. The harness stripped ten `CLAUDE*` variables inherited from the parent Claude Code session so the child ran as a plain CLI.

## Observed Result: `INTERRUPTED` (`run_timeout`)

- The launcher stopped the child after 60.517 seconds (exit code 1 from `taskkill`). No `result` event arrived, so inference completion is **not** verified; usage and cost remain unknown.
- The ledger ended at `INTERRUPTED`, sequence 13: one start transition, eleven five-second runner pulses, one terminal transition. Acceptance is 0. Counters: one launch, one guardian call, one recovery reservation retained; no automatic retry.
- The child process tree was absent after cleanup (`child_process_alive: false`). All 32 generated files were byte-identical afterwards; no unexpected files appeared.
- No report was written: `docs/audits/EXEC-SMOKE.md` does not exist.

### Root cause

`stderr` recorded: *"Ignoring 5 permissions.allow entries from .claude/settings.json: this workspace has not been trusted."* Claude Code applies a project's `permissions.allow` only after the workspace trust dialog has been accepted (or `projects[<path>].hasTrustDialogAccepted` is set in `~/.claude.json`). The fixture was never opened interactively, so the scoped allow rules were discarded.

The agent read the six governing documents, `EXEC_TRIAL.json`, and the task, confirmed no prior report existed, composed a 162-word report, and called `Write`. With permission mode `manual` and `--permission-prompts none`, the CLI denied it (`permission_denied`, reason `asyncAgent: no approval surface in this session`). The model then continued thinking until the run deadline; the launcher's cancellation path, not a provider terminal event, ended the run.

### What this run did establish

- The Windows `compat` path works end to end with a real provider: `claude.exe` resolved from `PATH`, threaded pipe reading parsed 56 stream-json events, the `system/init` event confirmed model `claude-fable-5-1` (effort not reported), and `taskkill /T` removed the tree inside the launcher's bound.
- The launcher's `exec` argument array is accepted by Claude Code 2.1.322 (`--print`, `stream-json`, `--permission-mode manual`, `--permission-prompts none`, `--tools`, `--append-system-prompt`).
- Reading tools ran without prompts; the fixture's write boundary was enforced by the CLI exactly as the launcher intends when no rule authorizes a path.

### Additional observations

1. **User-level MCP servers were attached to the specialist.** The init event listed 71 tools: the five requested built-ins plus 66 `mcp__*` tools from the operator's user-scope and claude.ai connectors (a Jira server, Docs, Drive, Calendar, Gmail; several `connected`). `--tools` restricts only the built-in set. A supervised specialist should not inherit the operator's personal connectors; `--strict-mcp-config` would exclude them.
2. **Reported permission mode was `default`**, although `manual` was requested; the CLI help lists both as distinct choices. Treat the requested value as unconfirmed.
3. **Quota telemetry exists in the stream.** Two `rate_limit_event` entries reported a `seven_day` window at utilization 0.02 (same reset epoch, `status: allowed`, overage disabled). This is a candidate source for the monitor's `external` binding; it is not yet consumed.
4. **Agent self-report was inaccurate.** The drafted report claimed "Read, Glob, and Write functioned without a permission prompt" before the Write was denied. Process output and ledger state, not agent prose, remain the evidence.

## Evidence and Limits

Prompt, raw stdout/stderr, the launcher observation, preflight, and the SQLite ledger remain in the fixture's private `.agent-runtime/` directory and are not published. The fixture's one-attempt marker is consumed; the harness refuses a rerun of that fixture.

This record does not establish successful Claude Code inference, report quality, Linux live behavior, cancellation under provider load, or occupied-context metering. A future authorized attempt needs the write authorization to reach the CLI through a channel that does not depend on workspace trust (for example `--allowedTools` derived from the assignment, or an explicitly trusted fixture) and should isolate MCP configuration; see the [preflight guide](claude-exec-preflight.md#findings-from-the-first-live-attempt). No additional live launch is authorized by this record.
