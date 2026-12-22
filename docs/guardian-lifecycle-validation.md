<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Simulated Guardian Lifecycle Validation

The reproducible integration test exercises public CLI commands across separate processes, a fake model executable, and real temporary Git repositories. It connects the launcher, shared quota registry, compaction protocol, checkpoint writer, and continuation flow without model calls or network remotes.

## Reproduce

From the toolkit repository, with Python 3.11+ and Git, on Linux or Windows:

```sh
python3 -m unittest discover -s test -p test_guardian_lifecycle.py -v
```

The two scenarios create isolated consuming-project fixtures and bare local remotes under a temporary directory. Each fixture puts a fake `codex` first on its subprocess PATH, disables global/system Git configuration, disables Git hooks for the fixture, and permits only the Git file transport. The fake executable makes no provider request. The tests do not initialize or enable monitoring in this toolkit repository. Temporary state and remotes are removed after the run.

## Covered Flow

Both scenarios reserve a counted audit assignment with fixed target/dependency revisions, record an unresolved ledger finding and a durable handoff, and launch a fake writer. A synchronized marker confirms that the child has written partial work before the host injects pressure.

| Scenario | Pressure and recovery |
| --- | --- |
| Shared account quota | Inject 95% weekly usage while the child is active; require two healthy observations, hysteresis, explicit account reconciliation, and explicit project reconciliation before continuing. |
| Specialist context | Confirm one simulated useful compaction at 75% occupancy, then report 80% occupancy; require checkpoint, terminal original run, explicit retirement of its old context, and project reconciliation before continuing. |

The quota fixture shortens `resume_seconds` to one second so the test can use actual separated observations without a long wait. The shipped policy remains 30 seconds. Measurements, semantic revalidation, and verifier decisions are synthetic trusted-host inputs; the test does not establish native telemetry accuracy.

Assertions verify that:

- An active writer prevents premature checkpoint saving. Its owned process is stopped and reaped before the final checkpoint; the interrupted CLI returns its documented nonzero status.
- Checkpoint saving creates one preservation commit, pushes it to the local remote, and verifies the exact remote revision. Partial owned work is committed; unrelated user edits remain local, and ignored runtime state is excluded.
- `AGENTS.md` and `CLAUDE.md` retain existing instructions and matching managed summaries, including the same checkpoint ID, unresolved finding, incomplete validation, and concrete next action. The canonical recovery record identifies the interrupted run.
- A new controller process reads the same launch/review/recovery/guardian counters and unresolved findings. Blocked planning consumes no additional reservation. Pressure cannot be cleared by project reconciliation alone.
- A fresh fake agent reads the saved entry points, canonical recovery record, and unresolved finding before producing a new report. Its new launch increments the existing work item's counters; the interrupted run stays unaccepted.
- Completion alone leaves the finding unresolved and the report unaccepted. Only explicit independent progress verification, finding resolution, and criterion verification accept the new handoff; design approval remains false.
- The compaction attempt remains recorded through checkpoint and retirement. The native compaction setting remains unconfirmed, even though the synthetic host protocol confirms its own simulated event.
- Continuation creates no additional preservation commit.

## Remaining Validation

This is process and persistence integration coverage. It does not test real model reasoning, native compaction events, automatic context metering, authenticated account telemetry, remote-provider cancellation, native named-agent discovery, automatic guardian diagnosis, or crash/orphan adoption. It uses an already configured project fixture; bootstrap generation has separate tests. Real Codex/Claude host integration and a bounded live end-to-end trial remain separate work and require an explicit usage allowance.

Related guides: [launcher](guardian-launcher.md), [monitor and checkpoint recovery](guardian-monitor.md), [compaction](guardian-compaction.md), and the earlier [authenticated Codex smoke validation](guardian-live-validation.md).
