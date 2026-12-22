<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Automatic Codex Compaction at Work Boundaries

The opt-in App Server bridge closes the supervised cycle: obtain actual occupied-context measurements from a trusted host, validate a durable handoff, request native compaction, obtain post-compaction measurement and semantic revalidation, and continue the original assignment in the same thread. End-to-end tests use separate simulated App Server and context-host processes. The optional native reporting source has a separate [live validation](codex-native-context-live-validation.md); independent full-context measurement and real production continuation are not established by the simulated cycle.

## Enable

Configure the existing compaction policy and reserve a Codex assignment as described in the [host adapter guide](codex-host-adapter.md). Persist its valid handoff before launch. Add the explicit option:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project launch \
  --transport app-server --run RESERVED_RUN_ID --task /path/to/task.txt \
  --evidence docs/report.md --context-window-tokens ACTUAL_CAPACITY \
  --compaction-handoff docs/handoff.json --compaction-host
```

`--transport host` also supports this option for Codex. Other providers, `exec`, disabled compaction, and fresh-context recovery reject it before consuming an execution claim. The default bridge retains its single-work-turn behavior.

The consuming host must implement the exchange below. With the optional [versioned native source](codex-native-context.md), native active-context reports supply occupancy, while the host still supplies safe boundaries, durable state and semantic reconciliation. Enabling `--compaction-host` alone supplies neither telemetry nor a host service; selecting `--context-source codex-native` additionally enables the inspected native report source. This cannot attach to an existing chat or measure the coordinating conversation. Native accounting retains unknown occupancy. Measurements occur only at settled work boundaries; an independent integration remains necessary for continuous telemetry or a monitor policy requiring fresh context observations during work.

## Trusted Host Exchange

The bridge creates a private `compaction-host/` directory under this run's `.agent-runtime/guardian/executions/<run-hash>/` directory. The host watches its atomically replaced `request.json`. Never reuse the directory or share it across runs. This is a trusted local integration with workspace access, not an authenticated remote client or an untrusted model-output parser.

Each request contains:

| Field | Meaning |
| --- | --- |
| `v` | Integer `1` |
| `request_id` | Fresh random nonce |
| `run_id`, `thread_id`, `turn_id` | Exact owned assignment and current native turn |
| `phase` | `boundary` or `revalidate` |
| `sequence` | Strictly increasing exchange sequence |
| `capacity` | Actual host-confirmed capacity supplied at launch |
| `handoff` | Workspace-relative durable handoff path |
| `pending` | Null at a boundary; controller request ID and evidence hashes during revalidation |

At `boundary`, the work turn has completed. Settle external writes/tools, refresh and save the handoff with the task, decisions, governing revisions, unresolved findings, evidence, and next action, and obtain a genuine current occupied-context measurement. `work_remaining` reports whether this assignment still has unfinished work. For the default external source, do not derive occupancy from unverified `last` or cumulative usage accounting. The explicitly inspected native source uses its separate versioned contract and includes a `measurement` object in requests; host responses must match its count exactly.

At `revalidate`, the native compaction lifecycle and terminal turn have been observed. Re-read the saved handoff, governing instructions and sources, decisions, and unresolved findings; reconcile their meaning and obtain a new genuine measurement. `revalidated: true` is the trusted host's explicit semantic assertion; hashes alone cannot establish it. Preserve the handoff and evidence unchanged until confirmation. The bridge additionally verifies their hashes. The unfinished task must remain unfinished through this phase; continuation performs its next action.

For each request, atomically write `<request_id>.json` in the same directory. Copy exactly these identity fields: `v`, `request_id`, `run_id`, `thread_id`, `turn_id`, `phase`, `sequence`, and `capacity`. Add exactly four fields:

```json
{
  "used_tokens": 100000,
  "safe_point": true,
  "work_remaining": true,
  "revalidated": true
}
```

This fragment describes the additional fields, not a complete response. `used_tokens` must be an integer from zero to capacity; the remaining values must be booleans. Set `revalidated` false at the initial boundary. Responses are limited to 16 KiB, reject duplicate keys and symlinks, and must arrive within 20 seconds. The nonce, matching identities, exact capacity/sequence, and receiver-side monotonic deadline prevent an earlier response from being accepted as fresh. Existing parent deadlines and cooperative stop requests remain active while waiting. No extra model turn or heartbeat is needed for this exchange.

## Decisions and Continuation

With work remaining, the existing policy determines whether to compact. Only `CONTINUE` after successful native compaction, sufficient measured recovery and semantic revalidation grants one continuation turn. Its permit is consumed before submission and cannot be reused. The same thread, run, target/dependencies, execution claim, launch counter, deadlines, review budgets and final-evidence contract remain in force. No retry, reconnect, reservation, progress credit or automatic acceptance is introduced. Usage reporting retains the existing last-terminal-event scope, not a billing total across turns.

Completed work finishes without another model operation. Unfinished work below threshold requests checkpoint instead of inventing an extra work turn. Completed work at a compaction threshold needs no compaction, but the checkpoint threshold still takes priority. At the attempt limit, no third compaction or continuation is issued under the example policy.

Missing/invalid observations, unsafe boundaries, changed capacity/evidence, ineffective compaction, native rejection, missing semantic acknowledgment, unrequested native compaction, and exhausted allowance stop continuation and request checkpoint. Native automatic compaction during an active work turn still requires checkpoint: this exchange does not retroactively authorize it. Automatic file/Git preservation follows the existing [monitor binding and writer-safe saving rules](guardian-monitor.md).

`show-execution` retains `host.compaction_control`: enabled state, action, last trusted measurement with receiver timestamp/sequence/phase, attempt and continuation counts, and a bounded failure reason. A missing measurement stays null. These observations neither renew a separate monitor context hook nor establish verified progress.

## Validation

```sh
python3 -m unittest discover -s test -p test_guardian_codex_host.py -v
python3 -m unittest discover -s test -v
python3 scripts/validate_adapters.py
```

The simulated lifecycle crosses the public CLI, launcher, bridge, App Server protocol and separate trusted-host process. It checks same-thread continuation, durable findings, handoff/evidence hashes, final artifacts, unchanged launch/acceptance counters, exhaustion, host response bounds and identity/replay checks, semantic failure, native rejection, parent cancellation, and checkpoint fallback. No live model calls occur. A separate [authenticated trial](codex-native-context-live-validation.md) verified receiving the versioned native active-context report. Independent full-context metering, continuous monitor-hook integration and a bounded authenticated compaction/continuation trial remain separate validation work.

## Windows Publication Contention

Owned protocol files tolerate transient Windows sharing violations with retries bounded to at most 0.5 seconds and the exchange timeout. Cancellation is checked between attempts. Expired contention and permanent errors still preserve a checkpoint. Windows readers can restrict rename through their sharing flags; see [Microsoft CreateFile sharing modes](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew). User-file updates retain their separate no-clobber recovery protocol. Simulated hosts acknowledge readiness before the test client starts, and tests inject transient and persistent contention.
