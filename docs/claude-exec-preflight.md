<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Claude Code Exec Preflight and Bounded Trial

This harness validates one authenticated Claude Code invocation through the default `exec` launcher transport. It mirrors the [Codex host trial](codex-host-preflight.md) but has fewer observables: Claude Code exposes no account quota API, so the trial records only CLI-reported usage and cost.

## Read-Only Check

```sh
claude --version
claude auth status
```

Both are local commands. The trial keeps only `loggedIn`, `authMethod`, and `subscriptionType` from the status output; email, organization, and configuration paths are never written to trial evidence.

## Prepare Without Models

Create a fresh isolated fixture outside this toolkit:

```sh
python3 scripts/validate_claude_exec.py --target /tmp/claude-exec-trial --prepare --seconds 60
```

Preparation uses the project initializer with Claude-only adapters and inherited runtime settings, a single profile, no escalation/fallback, a bounded controller policy, and one synthetic guardian assignment. It writes a fixture-scoped `.claude/settings.json` allowing `Read`, `Glob`, `Grep`, and file writes under `docs/audits/` only; the launcher still runs with permission mode `manual` and prompts denied, so anything outside those rules is refused and recorded as a failure. It initializes a temporary Git workspace but makes no commit or push, starts no model, and consumes no launch reservation.

`EXEC_TRIAL.json` records the deadline, task digest, assignment, host platform, and a hash inventory of every generated file.

## Explicit Live Trial

Only after the user authorizes a new invocation:

```sh
python3 scripts/validate_claude_exec.py --target /tmp/claude-exec-trial --live --acknowledge-usage-not-measured
```

The live path consumes a durable attempt marker before any provider activity, requires a logged-in CLI, strips the parent Claude Code session's `CLAUDE*` environment variables (names are recorded, values are not) so the child is a plain CLI run rather than a nested session, reserves one counted guardian run, and launches once with the saved bound of at most 60 seconds. No automatic retry, alternate model, escalation, or second launch is permitted; a failed preflight also consumes the attempt.

After execution it saves `EXEC_TRIAL_RESULT.json` with the launcher observation, whether the child process tree is gone, and whether the generated fixture is byte-identical apart from the declared report. `COMPLETED` verifies this invocation's inference path only. The handoff remains unaccepted until a coordinator confirms the report evidence through `confirm-progress` and `accept-completion`; no design approval is inferred. Occupied context, compaction behavior, and cancellation under live pressure are not established by this smoke trial.

## Findings From the First Live Attempt

The [2026-11-11 Windows attempt](claude-exec-live-validation.md) was interrupted at the 60-second bound without a provider result. It verified the Windows transport path but exposed three conditions any future authorized attempt must handle:

1. **Workspace trust gates project permissions.** Claude Code ignores `.claude/settings.json` `permissions.allow` entries until the workspace trust dialog is accepted, so the fixture's write rules were discarded and the report `Write` was denied. The preflight reports `workspace_trusted` from `~/.claude.json`. The launcher now passes the declared evidence paths as command-line `--allowedTools` `Edit(...)`/`Write(...)` rules, which do not depend on trust; the fixture settings file remains as a second, trust-gated layer. The second live attempt confirmed the write succeeds in an untrusted workspace.
2. **User-level MCP servers attach to the specialist.** `--tools` limits built-ins only; the operator's personal connectors were loaded. The launcher now adds `--strict-mcp-config`; the second attempt's init event listed `mcp_servers: []`.
3. **A denied write does not end the turn.** The model kept working until the launcher's deadline. Keep the bound short and treat `run_timeout` after a `permission_denied` event as a configuration failure, not provider slowness.

The stream also carries `rate_limit_event` entries with seven-day utilization, a candidate for the monitor's external quota binding.

## Platform Note

The harness runs on Linux and Windows. On Windows it exercises the `compat` path end to end with a real provider: `PATHEXT`/`.exe` resolution, threaded pipe reading, and `taskkill` tree cleanup. The [second live attempt](claude-exec-live-validation.md#attempt-2-completed-and-accepted) completed on Windows and passed independent handoff verification. Linux live execution of Claude through the launcher has not been exercised.
