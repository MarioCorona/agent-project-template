<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Offer Supervision After Session Initialization

This guide is copied into consuming projects. It applies to the coordinator after reading instructions, saved configuration, current work and any recovery checkpoint. It does not initialize this toolkit repository as a consuming project.

Before the next project task, consult `answers.supervision_startup` in the managed `PROJECT_CONFIG.md` block. If absent, null or `later`, ask once in the saved chat language:

> Would you like to start the monitor and guardian workflow?
>
> 1. Yes — enable for this project.
> 2. No — keep disabled for this project.
> 3. Later — ask at the next session.

Explain briefly: the monitor observes configured quota/context signals and gates work; the guardian controller and launcher enforce registered assignments and preserve recovery state. They require an explicit execution policy and provider/account binding. They do not automatically supervise the already open interactive client. This is one choice, not permission to invent settings or start another model.

Wait for an explicit answer. Save `enabled`, `disabled` or `later` in `answers.supervision_startup`; preserve other answers, languages, permissions, configuration notes and managed-block boundaries. Remove this key from `deferred_decisions` if present when a non-null answer is recorded. The installed `agents-monitor init --answers <choice-file> --non-interactive` accepts a patch such as `{"supervision_startup":"enabled"}`; place temporary choice files under the ignored `.agent-runtime/` directory. Existing custom files remain subject to normal reconciliation.

If the user explicitly chooses `ask`, retain that preference and offer once per new session; a session's yes/no answer does not implicitly replace `ask` with persistent consent. `disabled` suppresses the offer and launch until changed. `enabled` reuses the recorded project consent without asking the same question again. `later` prompts again next session, not repeatedly during the current one. A no/later response allows the next otherwise authorized project task to continue.

For `ask`, label the options Yes (this session), No (this session), and Later rather than using the persistent-project labels above. A persistent change always requires an explicit user choice.

## After Consent

1. Inspect existing settings and actual processes; do not initialize a second ledger, reset counters or launch duplicate watchers. A preference, SQLite file or configured binding does not prove that a watcher is running. Report only observed state.
2. Confirm missing execution-policy limits, provider/account scope, absolute shared-registry path, quota/context observation source, monitor thresholds and checkpoint behavior. Preserve existing valid choices. Ask for missing decisions one at a time. Example policies are schemas, not authorization. Do not read raw credentials or infer an account binding from another project.
3. Keep Git commit/push authority, delegation, runtime escalation and paid guardian model allowances separate. Enabling supervision does not grant any of them. Missing authority stays pending.
4. Use the installed guardian CLI with confirmed local files. Commands below show the sequence, not ready-to-run defaults; replace private paths with the explicitly confirmed files. Skip configuration commands already satisfied by the existing ledger.

```sh
agents-monitor guardian --workspace /path/to/project init --policy /private/path/execution-policy.json
agents-monitor guardian --workspace /path/to/project configure-monitor --input /private/path/monitor-binding.json
agents-monitor guardian --workspace /path/to/project save-work --input /private/path/resume-record.json
agents-monitor guardian --workspace /path/to/project refresh-quota
agents-monitor guardian --workspace /path/to/project inspect-monitor
agents-monitor doctor /path/to/project
agents-monitor supervision start --target /path/to/project
agents-monitor supervision status --target /path/to/project
```

The installed snapshot contains the full reference guides and policy examples under `docs/` and `examples/guardian/`. Use `agents-monitor guardian --help` to inspect supported commands. On Windows, use the installed `%LOCALAPPDATA%\agents-monitor\bin\agents-monitor.cmd` path if the command is not on PATH. Private bindings and runtime state belong outside tracked project documents.

The installed `supervision start/status/stop` commands own a persistent monitor with a kernel lock, process token, heartbeat and log. Saved `enabled` consent permits startup; an explicitly accepted session offer uses `--session-consent` without saving permanent consent. Stop a session-consented watcher when that session ends. Report a running watcher only after a fresh observed heartbeat. Inspect missing prerequisites and stale/failed state with `doctor` and `status`. See the `docs/project-operations.md` operations guide in the installed toolkit documentation for process lifecycle and recovery.

The legacy `guardian watch-monitor` command remains foreground-only. Reconcile independently launched watchers before starting a managed owner; the managed commands do not adopt them. Neither management method supervises an ordinary interactive client automatically.

The guardian is a controller/launcher workflow, not an independently running model daemon. Configure authorized routing and register/reserve assignments before using `guardian launch`; diagnosis and recovery model work require their existing bounded allowances. The watcher only observes and gates through the documented integrations. An external quota source must supply real fresh observations; a missing feed is not available quota. Only launches owned by the guardian receive its execution enforcement; opening an ordinary Claude/Codex session does not adopt it.

Report the saved preference, confirmed configuration, missing prerequisites, and separately the observed watcher/process state and registered execution coverage. If blocked, say setup is pending and continue only work permitted by the actual project policies. Never report that both components are active merely because the user answered Yes.
