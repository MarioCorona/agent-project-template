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

## Platform Note

The harness runs on Linux and Windows. On Windows it exercises the `compat` path end to end with a real provider: `PATHEXT`/`.exe` resolution, threaded pipe reading, and `taskkill` tree cleanup. Results belong in a dated `*-live-validation.md` record; until one exists, live Claude execution remains unverified on every platform.
