<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Guardian Controller: Local Checkpoint Implementation

This is the first deterministic implementation of the [accepted guardian v1 design](design/guardian-proposal.md). It registers work and runs, receives compact events, checks liveness and progress separately, protects launch allowances, and persists state in SQLite. It uses only Python 3.11+ standard-library modules. No model, provider API, network service, subprocess, or external cancellation is used by the controller.

## Scope and Trust

The controller is a trusted local runner/coordinator API, not an authenticated telemetry server. Source labels, observer sessions, scope keys, verifier identities, and semantic verification are supplied by that caller. A different verifier string does not prove independent review. File hashing establishes artifact identity; the coordinator must assess whether the evidence proves an actual outcome. [Runtime planning](guardian-routing.md) selects authorized requested profiles. The separate [foreground launcher](guardian-launcher.md) adds child-process observation, pulses, reported provider usage, and cancellation. Provider account/native observations are integrated through the [monitor](guardian-monitor.md) and [host adapters](codex-host-adapter.md), rather than the deterministic controller core. Automatic milestone production/coalescing, automatic guardian invocation, complete metering, and crash reconciliation remain future work.

The controller-only commands are checkpoint-based. Nothing runs between those calls. Time alerts evaluated on `inspect` and before launch registration do not kill processes or provide a hard in-flight cost limit. Registration does not launch a specialist; the separate explicit `launch` command supervises its child while it remains active.

## Storage and Policy

The CLI stores `.agent-runtime/guardian/state.sqlite` under the selected workspace. Exclude that directory from version control in any consuming project before use. SQLite transactions serialize mutations, with a ten-second lock timeout; a failed mutation rolls back. Routine pulses replace latest observation fields rather than appending an event history. Keep the SQLite file and its WAL together while a process is active; deleting runtime storage loses the ledger and its counters.

A new ledger requires an explicit complete policy. [The example policy](../examples/guardian/policy.json) is illustrative and grants no project authority. Its fields bound total launches, reserved review/recovery slots, guardian calls, non-progress handoffs, repeated findings, liveness/progress/run/wait windows, milestone rate, and milestone history. Existing ledger policy cannot be silently replaced. Version 1 has no policy-migration command; preserve the ledger and implement a reviewed migration before changing persisted allowances.

All launches, including repairs, reviews, and guardian runs, consume the same logical work-item total. Ordinary work cannot consume unused review or recovery reservations. Review launches preserve recovery capacity, and recovery/guardian launches preserve review capacity. Guardian calls also have their own ceiling. A reservation is capacity for an attempt, not a guarantee that it will pass.

`scope_key` binds a logical correction lineage to a stable work-item ID. Reusing that scope with a renamed work ID is rejected. New task names and run IDs retain the original counters. The trusted coordinator must not invent new scope keys to bypass a limit; automatic semantic equivalence between arbitrarily renamed scopes is not implemented.

## Events and Progress

Registration records role, launch category, target/dependency revisions, acceptance criteria, and identity. Input references are supplied fingerprints; registration does not independently inspect or approve the governing design.

Events use schema `v: 1`, a registered `run_id`, a positive monotonic `sequence`, `event_type`, and `state`. Sequence allocation belongs to the runner; redelivery keeps the original number. Event types are `pulse`, `milestone`, and `state`. Operational states follow the accepted design. The compact [pulse example](../examples/guardian/pulse.json) is bounded to 512 UTF-8 bytes; other events are bounded to 2 KiB. Malformed, unknown-run, duplicate, or out-of-order events never renew progress. A pulse cannot change state or append history.

Only a runner event explicitly marked `--fresh` establishes host-observed liveness. This asserts a current observation; never apply it to a replayed or backlogged event. An agent event establishes reported activity only. Neither establishes progress. `inspect` identifies unknown observation, stale telemetry, stalled progress, absolute run allowance, dependency waits, missing dependency owners, and wait cycles as diagnostic signals, not proofs of infinite loops.

Milestones reference up to eight workspace artifacts with SHA-256 digests. Confirmation reads at most 2 MiB per artifact, rejects traversal, hidden paths, symlinks, missing files, and changed content. Artifacts must remain stable until confirmation. Repeating an outcome key or the same content under a renamed file does not establish progress. New file bytes alone do not establish semantic progress: `confirm-progress` is an explicit coordinator assertion after examining the outcome.

Routine milestones arriving too quickly return `rate_limited`, retain the prior accepted sequence, and must be retained/coalesced by the future producer or attached to the next handoff. The CLI does not sleep, retry, or discard the sender's evidence. Normal milestone history is bounded by policy. One additional final evidence slot is reserved so a terminal handoff can retain its report even when routine history is full. Blocking and terminal transitions are not rate-limited.

The [foreground launcher](guardian-launcher.md#final-evidence-and-completion-acceptance) can collect explicitly declared final output files and attach their hashes to the terminal state event. This creates an unconfirmed final milestone before the run becomes terminal, allowing later `confirm-progress` and `accept-completion` without reopening the run. Hash collection does not perform either verification step. Evidence declarations and outputs must satisfy the launcher's additional freshness and payload checks.

Finding fingerprints represent stable governing-clause/contradiction identities supplied by the reviewer or coordinator. A repeated finding is counted once per run, across distinct review attempts. The controller does not infer semantic equivalence from prose or close valid findings. Only an explicit verified progress confirmation can record specified finding resolutions.

Two or more evidence-free handoffs, as configured, inhibit another ordinary launch. Verified progress is recorded separately and may arrive after the handoff. A bounded recovery or guardian registration can proceed only within reserved allowances. One active incident per work item and cause aggregates affected runs; repeated inspections do not create additional guardian calls.

## Completion and Restart

When later counted work has independently verified the outstanding criteria of a
historical unaccepted completion, the trusted coordinator can record that successor
without accepting or rewriting the historical claim:

```sh
python3 scripts/guardian.py --workspace /path/to/project reconcile-completion --decision /path/to/project/docs/completion-decision.json
```

The workspace-local JSON decision contains exactly `run_id`,
`replacement_run_id`, `verifier`, `reason` and `verified_criteria`. The coordinator
must inspect the later evidence and explicitly verify every original criterion;
hashes and an accepted successor alone do not prove semantic coverage. The original
must be completed and unaccepted. Its successor must be a distinct, later,
completed and already accepted run in the same work item. Its latest confirmed
evidence is rehashed before recording the decision. Both agent identities are
excluded as verifiers. Unaccepted or changed successors are rejected.

An additive append-only journal retains the decision path/hash, original milestone
evidence, successor evidence, verifier, reason and criteria. Inspection exposes
that journal. Only this original claim's `unverified_completion` alert is retired;
other incidents, quotas, reservations and launch counts remain governing. Original
state, acceptance flag, milestones, findings and counters are unchanged. The old
claim remains unavailable as an accepted dependency, and no audit PASS or design
approval is invented. Appended historical resolutions need not match an original
milestone again: its captured evidence is retained while the accepted successor's
current evidence is verified. Reconciliation is not a way to approve incomplete
work without a genuinely accepted, evidence-supported successor. A duplicate
decision is rejected rather than overwriting the journal. No model call occurs.

`COMPLETED` is an unverified claim. The coordinator must confirm the latest milestone's evidence and explicitly name every registered acceptance criterion before `accept-completion` accepts the handoff. Acceptance rechecks the artifact hashes; an earlier verified interim milestone cannot substitute for an unverified final report, and changed artifacts invalidate the recorded verification. Terminal evidence is not rewritten: reconcile the captured artifact revision or register a new counted assignment for revised work. This is never a design approval or audit PASS. A terminal run cannot resume; further execution needs a new counted registration. A required dependency is available only after its own completion handoff is accepted.

Monotonic time is associated with the host boot identifier on Linux (`boot_id`) and Windows (prefetcher `BootId` with the machine GUID), or an instance-specific fallback elsewhere, where ledger times cannot be compared across processes. Counts and evidence survive reopening. A new observer session starts with unknown liveness until fresh evidence arrives. An incompatible clock scope produces `clock_unknown` instead of fabricated elapsed time; interrupt the prior assignment through a recorded terminal event and diagnose before registering further work. An explicit shared `--session` identifies one live observer epoch across CLI checkpoints; choose a new value after a real supervisor restart. Do not reuse it to imply fresh observations.

Absolute run time does not reset with pulses, milestones, renamed attempts, or estimated completion times. The current policy supplies uniform run/progress/wait windows for a ledger; task-specific long-tool exemptions are deferred. Select suitable windows before starting a workload. Token and monetary usage are reported as unknown, not estimated as measured consumption.

## Synthetic Replay

From this repository, choose a fresh existing test workspace. These example records are synthetic and do not certify cancellation behavior or independent review in a real project.

```sh
mkdir -p /tmp/guardian-demo
cp examples/guardian/evidence.txt /tmp/guardian-demo/evidence.txt
python3 scripts/guardian.py --workspace /tmp/guardian-demo --session demo init --policy examples/guardian/policy.json
python3 scripts/guardian.py --workspace /tmp/guardian-demo --session demo register --assignment examples/guardian/assignment.json
python3 scripts/guardian.py --workspace /tmp/guardian-demo --session demo event --input examples/guardian/pulse.json --source runner --fresh
python3 scripts/guardian.py --workspace /tmp/guardian-demo --session demo event --input examples/guardian/milestone.json --source agent
python3 scripts/guardian.py --workspace /tmp/guardian-demo --session demo confirm-progress --run example-run-1 --sequence 2 --outcome synthetic-check-1 --verifier coordinator
python3 scripts/guardian.py --workspace /tmp/guardian-demo --session demo event --input examples/guardian/completed.json --source agent
python3 scripts/guardian.py --workspace /tmp/guardian-demo --session demo accept-completion --run example-run-1 --verifier coordinator --criterion 'synthetic cancellation check recorded'
python3 scripts/guardian.py --workspace /tmp/guardian-demo --session demo inspect
```

The final result reports an accepted handoff, one consumed launch, no automatic design approval, zero controller model calls, and unknown token/cost metering. Inspection returns alerts as data; an alert does not cause a nonzero command exit. Invalid input, unsupported policy mutation, exhausted launch capacity, or a failed evidence check returns exit code 1. No command retries automatically.

## Verification

Run `python3 -m unittest discover -s test -v`. Controller simulations cover continuing pulses without progress, delayed/replayed events, unavailable telemetry, verified versus claimed evidence, unchanged and renamed artifacts, payload and history bounds, terminal evidence, restart and clock changes, dependency cycles, repeated findings, completion checks, launch reservations, and CLI persistence. Controller tests use controlled clocks without real sleeps or model calls. Launcher tests separately supervise short-lived fake processes with real timers and no model calls.

The module and CLI are maintained in this template repository. They are not automatically installed or enabled by the project initializer in this first increment. A consuming-project integration must select its policy, retain shared role boundaries, and verify its actual host before enabling live supervision.

## Explicit per-work launch-budget extensions

The base ledger policy remains immutable. When the consuming project's authorized coordinator has a new explicit budget decision, reconcile and end active runs for that work item first, then use:

```sh
python3 scripts/guardian.py --workspace /path/to/project extend-work-budget --decision /path/to/project/docs/agents/tasks/budget-decision.json
```

The decision is a workspace-local JSON file with exactly `work_item_id`, `scope_key`, `previous_limit`, `new_limit`, `authority` and `reason`. Limits are integers and the new limit must strictly exceed the current effective limit. The controller checks existing work/scope identity, stale decisions and inactive execution boundaries. It atomically appends the old/new limits, authority, reason and file path/content digest to the journal. Inspection exposes this history and the effective maximum. Admission retains all reserved capacity, incidents and other gates; extending a limit neither accepts old claims nor approves work. Counts, run IDs, evidence and the immutable base policy are preserved; other work items are unaffected. Replaying a stale decision fails rather than adding capacity twice.

This is a trusted-runner operation, not authentication of user consent: the caller remains responsible for verifying the consuming project's saved authorization. No model call or automatic extension occurs. Do not replace a ledger, rename a work item or edit SQLite directly to reclaim attempts.
