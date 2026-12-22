<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Guardian Workflow Proposal

- Status: Accepted design baseline
- Design version: 1
- Acceptance: User accepted the initial version on 2026-10-18.
- Implementation status (updated 2026-12-22): Local deterministic control, runtime planning, foreground CLI/host transports, declared final evidence, quota/checkpoint preservation, bounded recovery and opt-in Codex boundary compaction are implemented. Live records verify Codex and Claude exec reports, Codex native context reporting and Claude host interruption; full real compaction/continuation, successful Claude host completion, automatic diagnosis and crash recovery remain pending. See the [launcher validation summary](../guardian-launcher.md#validation) for scoped evidence. This status update does not change the accepted version 1 design baseline.

The subsequent [quota/context checkpoint extension](guardian-quota-checkpoint-proposal.md) adds explicitly configured shared account observations, separate context hooks, admission gates, and durable authorized Git preservation. Its mechanical recovery behavior is tested with simulated providers and temporary Git remotes; it does not install a background service automatically.
- Scope: Proposed orchestration and resource supervision for agent tasks.

This document records the accepted version 1 design baseline. Acceptance preserves the design for subsequent implementation; it does not certify an independent audit, register a guardian agent, change the six specialist roles, grant delegation, or modify project configuration. The current [shared agent contract](../../agents/README.md) and [runtime policy](../../agents/runtime-policy.md) remain the governing instructions until the integration is implemented and verified.

The first controller increment and its deliberate integration limits are documented in the [local controller guide](../guardian-controller.md). It can replay supervision checkpoints without invoking any model; it is not a running external watchdog.

The subsequent [runtime planning increment](../guardian-routing.md) adds authorized profile selection, bounded escalation, and task-specific native definition rendering. Planning alone never confirms execution. Subsequent counted launcher validations are summarized in the [launcher guide](../guardian-launcher.md#validation); their scope does not establish native named-role discovery or general model entitlement.

The [foreground launcher increment](../guardian-launcher.md) executes explicitly reserved plans, emits process liveness observations, and enforces run/progress deadlines against its own child process group. It preserves unknown settings and unverified completion. Fake-process integration tests do not establish authenticated provider operation or native named-agent discovery.

## 1. Goals

Prevent repeated work without evidence of progress, bound recovery costs, and select task-appropriate model settings within the project's delegated authority. Preserve independent audit coverage and existing design approval requirements.

A successful intervention changes the conditions that caused the loop. Obtaining a PASS, exhausting a quota, or changing the reviewer alone is not proof of progress.

Specialists publish structured status events so supervision can track active work, dependencies, and progress between final handoffs. Heartbeats establish reported liveness; evidence establishes progress. Neither a heartbeat nor missing telemetry proves that a run is correct, stalled, or infinitely looping.

## 2. Components and Authority

### Coordinator

Owns the task plan, assignment paths, dependency ordering, integration, and user communication. Supplies accepted requirements and applicable approval policy. Applies the guardian's permitted execution decisions and routes corrections to their owners.

### Execution Controller

A deterministic runner records launches, revisions, handoffs, findings, results, and available usage signals. It checks counters, elapsed-time limits, duplicate inputs, and resource reservations without making a model call for every event. It rejects launches beyond configured limits.

When the host supports event streams and cancellation, the controller observes active runs and can interrupt a run that reaches a configured limit. This requires a supervisor that can operate independently of the model call being watched. A script executed by the watched agent at handoff time is not a continuous watchdog.

When the host cannot observe or cancel active runs, enforce limits between launches and label in-flight enforcement unavailable. Do not promise a hard token or elapsed-time bound for an uncancellable running request.

Maintain an active-work registry from specialist events and runner observations. Record the reporting source and distinguish agent-reported state, host-observed activity, and controller-derived suspicion. Evaluate events without invoking the guardian model on every heartbeat.

### Guardian

An on-demand specialist selects a permitted runtime profile for difficult assignments and diagnoses stalled execution. Routine tasks use a cached policy decision when their role, risk, scope, and allowed profiles match; they do not need a new guardian call.

The guardian may read task evidence and write its supervision record. It may select models, reasoning levels, and recovery actions only within configured authority. It does not edit normative designs, production code, tests, or audit findings; does not approve designs; and does not communicate directly with the user when delegated.

The guardian does not launch nested agents. It returns a bounded plan to the coordinator and controller. Its own calls, context, and recovery attempts count against the same work-item limits.

## 3. Normal Flow

```mermaid
flowchart TD
    A[Coordinator defines bounded task]
    B[Controller checks policy and remaining allowance]
    C[Select permitted runtime profile]
    D[Launch assigned specialist]
    E[Collect evidence and handoff]
    F{Required work completed?}
    G[Continue audit or approval workflow]
    H{Progress and allowance remain?}
    I[Assign bounded repair]
    J[Guardian diagnoses incident]
    A --> B --> C --> D --> E --> F
    F -->|Yes| G
    F -->|No| H
    H -->|Yes| I --> B
    H -->|No| J
```

1. The coordinator defines a logical work-item ID, target revision, allowed paths, acceptance criteria, required independent review, and dependencies.
2. The controller checks project policy and reserves sufficient allowance for review and integration instead of allowing all resources to be spent on repeated authoring.
3. Policy selects an inherited or explicit profile. Invoke the guardian only for a materially new or difficult assignment or a detected incident.
4. The runner applies model and effort settings before launch and records requested versus confirmed settings. If a configured profile is unavailable, use only a previously authorized fallback or report that condition.
5. The specialist works within its assignment and publishes status and evidence-bearing progress events. Collect runner observations and a final or interrupted handoff. The controller maintains the active-work registry throughout execution.
6. The controller compares results with prior evidence. Successful work proceeds to its existing review or approval gate; incomplete work with genuine progress may receive a bounded continuation.

Model selection does not replace HLD or LLD approval. A PASS must cover the exact substantive revision and relevant dependencies.

## 4. Runtime Selection

Project configuration maps named profiles to provider-supported models and efforts. No universal model identifiers or cross-provider effort equivalences are assumed.

| Task characteristics | Selection approach |
| --- | --- |
| Bounded inventory, formatting, or reference checks | Deterministic tools first; a permitted economical profile when reasoning is needed |
| Implementation from precise approved contracts | Standard implementation profile |
| Independent testing or design review | Profile sufficient for the required scope, edge cases, and dependency reasoning |
| Ambiguous contracts, concurrency, security boundaries, or interacting failures | A permitted stronger profile with a bounded assignment |
| Repeated failure without new evidence | Diagnose inputs, ownership, environment, and review scope before selecting a stronger model |

Reasoning effort is a provider-specific setting, not a guaranteed cost ceiling. A larger model is not an automatic response to every retry. Request a newly configured run when a model change is needed; prose cannot switch a running agent. Respect native adapter precedence and avoid changing shared adapter files underneath concurrent assignments.

## 5. Detecting Stalls

The controller records a compact progress signature: work-item ID, target and dependency fingerprints, governing clauses, stable finding IDs, evidence references, and verification results.

Signals include:

- The same finding returns without new evidence or a meaningful change addressing its closure criterion.
- The author repeats a rejected correction or the reviewer repeats a claim already answered by an inspected governing clause.
- A reviewer audits an older revision or a changed dependency is missing from the review inputs.
- Only wording, finding labels, or claimed completion changes while the underlying contradiction remains.
- An active run exceeds its configured time or usage allowance when observation is supported.
- Calls repeatedly end without a usable artifact, tested hypothesis, or actionable diagnosis.
- Heartbeats continue but the same evidence-free activity or plan is repeatedly reported beyond the configured progress window.
- Several agents wait on one another without an active owner capable of releasing the dependency.

Repeated text is an alert, not an automatic judgment that an auditor is wrong. Semantic equivalence may require guardian inspection. New finding IDs, a renamed task, or a replacement reviewer do not reset the logical work-item budget.

Progress means verified advancement toward the same acceptance criteria: a substantiated finding resolved, a previously unknown dependency identified and routed, a hypothesis eliminated by evidence, or required coverage completed. New findings can be genuine progress; endless defect discovery still needs a bounded plan for systematic correction.

### 5.1. Specialist Watchdog Protocol

Every specialist reports on assignment acceptance, meaningful work milestones, activity changes, dependency waits, blockers, and completion or interruption. During a long activity, report at the configured heartbeat interval when the host can emit events without another model invocation. The agent may invoke a lightweight status hook at safe checkpoints; do not manufacture extra model turns solely to produce a heartbeat.

Assignment registration supplies identity, scope, and input fingerprints once. Subsequent events reference that registration and transmit only relevant changed fields. The table describes the logical registry, not mandatory repetition in every pulse:

| Field | Meaning |
| --- | --- |
| `work_item_id`, `task_id`, `run_id`, `agent_id`, `role` | Logical work, bounded assignment, launch, and reporting identity |
| `sequence`, `emitted_at`, `received_at` | Per-run ordering and emission/receipt times; the receiver supplies receipt time |
| `event_type`, `state` | Event category and current operational state |
| `target_revision`, `dependency_revisions` | Exact substantive inputs; incomplete or unknown fingerprints are explicit |
| `activity`, `next_step` | Current bounded action and intended next action |
| `evidence_refs`, `finding_ids` | Artifacts, check results, and findings supporting claimed progress |
| `waiting_on`, `blocker` | Dependency owners or external conditions preventing progress |
| `usage`, `source` | Available metering and whether the report is agent-reported or host-observed |

The runner supplies launch identity and allocates monotonic per-run event sequence numbers so agents cannot reset counters by choosing a new work-item ID. Redelivery retains the same event number. Use the host's authenticated tool or process association when available; a claimed `agent_id` in JSON alone is not verified identity. Persist accepted sequence positions and reject or flag duplicate, out-of-order, or unknown-run events without counting them as progress or fresh liveness. Use receiver monotonic elapsed time for local timeout evaluation rather than relying on potentially skewed agent clocks. After supervisor restart, restore the ledger and establish fresh liveness observations; do not infer continuous monotonic time across machines or process restarts.

Proposed states are `STARTING`, `WORKING`, `WAITING_FOR_DEPENDENCY`, `BLOCKED`, `COMPLETED`, `INTERRUPTED`, and `FAILED`. An agent's `COMPLETED` event is a claim to validate against the assignment criteria, not an audit PASS or design approval. Report progress as concrete milestones; percentage complete is optional and never a decision gate by itself.

An illustrative event would say that an LLD auditor is checking a particular provider signature, reference its input fingerprint and relevant clause, identify the next contract to inspect, and attach evidence only when that inspection produces an actual result. Full transcripts, source dumps, and provider credentials do not belong in heartbeat payloads.

### 5.2. Two Watchdogs

The liveness watchdog asks whether the run remains observable. The progress watchdog asks whether the same work item advances toward its acceptance criteria. They use separate configurable windows.

| Observation | Controller response |
| --- | --- |
| Recent heartbeat and new supported milestone | Continue and update progress evidence |
| Recent heartbeat but repeated claims without new evidence | Flag suspected stagnation; invoke bounded diagnosis when its threshold is reached |
| Missing agent heartbeat while the runner observes a long tool operation | Record the active tool and its own allowance; do not infer an infinite reasoning loop |
| No agent or host observation beyond the liveness window | Mark telemetry stale, inspect runner state, and interrupt only when supported and authorized |
| Explicit dependency wait with a known active owner | Track the dependency; do not spend authoring retries while waiting |
| Circular dependency waits or no owner for a required prerequisite | Route a scheduling or contract diagnosis to the coordinator and guardian |

Temporary silence, repeated text, and waiting are suspicion signals, not proofs of an infinite loop. Diagnosis inspects governing clauses, inputs, execution state, and evidence before classifying the cause. Check for repeated tool failures and transport outages as well as reasoning loops.

Self-reports are best-effort while an agent is reasoning or blocked in a tool call. A specialist cannot reliably act as its own independent timer during such a call. The runner/controller must provide external observation for timely detection of silence or in-flight resource exhaustion. If unavailable, report that supervision is checkpoint-based rather than continuous.

### 5.3. Efficient Heartbeat Contract

Separate a cheap host pulse from an agent's evidence-bearing milestone. Both update the registry, but they have different meanings and costs.

| Message | Producer and trigger | Decision value |
| --- | --- | --- |
| Registration | Runner, once per launch | Establish assignment, identity, input references, and allowances |
| Pulse | Runner timer, only while it can observe the execution | Report current host-observed activity without invoking a model |
| Milestone | Specialist at a meaningful checkpoint, preferably attached to an existing tool result or handoff | Supply a bounded claim and evidence for progress verification |
| State transition | Specialist or runner when a wait, blocker, completion, failure, or interruption occurs | Update scheduling immediately and preserve the terminal result |

A pulse may be as small as:

```json
{"v":1,"run_id":"run-17","sequence":42,"event_type":"pulse","state":"WORKING"}
```

Transport association identifies the producer; the receiver adds receipt time. The registry already holds task, role, runtime settings, and fingerprints. The pulse carries no prose, transcript, generated summary, token estimate, or recalculated file hash. It is not a request for the agent to respond. A runner pulse proves only what the runner observes, such as process presence or an active tool operation, not active reasoning or task advancement.

A milestone adds an activity identifier, evidence references, and a next action when useful. References point to artifacts or results already produced by the task. Validate those references at checkpoints; defer semantic diagnosis to the guardian when an actual incident warrants it. Do not reread or hash the full repository for each status message. Prefer stable activity IDs and evidence fingerprints over string similarity alone when detecting repetition.

Proposed starting settings for project confirmation:

| Setting | Proposed starting value | Qualification |
| --- | --- | --- |
| Host pulse interval | 30 seconds | Only when an external runner can observe and emit without model calls |
| Stale-liveness threshold | 90 seconds | Mark stale and inspect the runner; silence alone does not authorize cancellation |
| Routine agent milestone emission | At existing useful checkpoints, at most once per 60 seconds | Coalesce intermediate reports; this is a rate limit, not a demand for one model response each minute |
| Wait, blocker, and terminal transitions | Immediate when observed | Deduplicate identical repeated transitions; never require repeated prose explanations |
| Progress diagnostic threshold | Two consecutive evidence-free handoffs, or the assignment's progress window | Ten minutes is an illustrative window for short tasks; long tasks require a suitable declared window |
| Payload limit | 512 bytes per pulse; 2 KiB per milestone | Store large evidence separately and send references; compact or reject oversized telemetry |
| Repeated incident notifications | One open incident per work item and cause | Update that incident with new evidence instead of launching another guardian each tick |

All values are configurable version 1 starting settings, not active global defaults. A legitimate milestone may contain many completed checks; preserve their result references while coalescing status notifications. Intermediate pulse loss is tolerable. Completion and interruption results must be retained through a bounded local handoff or event record even if transport fails.

Heartbeat arrival updates only the appropriate observation clock. It never resets a progress clock, retry counter, guardian-call allowance, or absolute run budget. An unverified new milestone claim also does not reset the verified-progress clock. Set the assignment's progress window and any expected long tool allowance before starting; agents cannot extend them indefinitely by reporting new expected completion times. Dependency waits use their dependency's supervision and a separate wait limit instead of spending repair retries.

When telemetry fails, preserve the newest pulse rather than queueing every missed tick. Use at most one immediate transport retry before marking supervision degraded and relying on bounded background recovery or the next checkpoint. Retain terminal results locally for later reconciliation. Telemetry failure is not a reason to restart otherwise productive work or enter a reporting-retry loop. Absolute execution limits still apply when enforceable.

Delayed, replayed, or backlogged pulses do not establish that a run is alive now. Use a fresh runner observation when available; if freshness cannot be established, label current liveness unknown. A full queue discards or coalesces redundant pulses before evidence-bearing milestones and terminal records. Bound both the queue and retained evidence according to project policy.

The guardian consumes compact incident packets only when triggered; it does not receive the heartbeat stream as repeated conversation messages. Normal telemetry produces no user-facing chat notifications. Notify the coordinator on a meaningful incident, recovery, or terminal outcome, and notify the user only for material status changes or a decision requiring their authority.

## 6. Intervention Flow

1. Inhibit another unchanged retry. Preserve the latest artifacts, usage evidence, open findings, and exact revisions. Cancel an active run only when supported and authorized.
2. Give the guardian a compact incident packet. It reads the implicated source clauses and changed contracts as needed instead of receiving every transcript by default.
3. Classify the cause: incomplete repair, stale review input, contradictory contracts, disputed interpretation, inadequate assignment or runtime, or environment failure.
4. Return one bounded recovery plan with owner, evidence to inspect, expected outcome, permitted runtime profile, allowance, and a stopping condition.
5. The coordinator executes that plan. Examples include correcting the owning contract, repairing affected consumers together, refreshing a review snapshot, running a focused reproduction, or obtaining one independent second opinion.
6. The controller checks the outcome and remaining allowance. Resume normal work only when the cause has been addressed or the recovery establishes a specific justified next step.

If a required finding remains valid, it remains open. Reviewer disagreement is resolved against governing requirements and reproducible evidence, not by majority vote or repeated reviewer substitution. Corrections still require the appropriate independent review.

## 7. Boundaries and Exhausted Allowance

Project policy defines limits per logical work item, including all authors, reviewers, guardian interventions, continuations, and replacements. Configure token or monetary limits only when reliable metering is available; otherwise use explicit launch and time limits and label cost estimates as estimates.

Reserve allowance for diagnosis and final independent review before starting repair cycles. Reservations prevent new launches; they do not create a hard billing cap on a request the host cannot limit or cancel.

If no authorized recovery remains, preserve an unresolved handoff, inhibit further retries for that work item, and continue unrelated authorized work. Do not report completion, downgrade an audit, or abandon other work merely because one item is stalled. Resume the item when there is a concrete new condition: a repaired prerequisite, new evidence, an available tool, or changed authorized limits. Merely starting a new session does not reset the counters.

Consult the user only for a genuinely reserved decision: conflicting product requirements, a material scope choice, or an additional resource commitment beyond existing authority. Present the concrete alternatives and their effects. A routine technical disagreement is for the coordinator and guardian to resolve within their existing authority.

## 8. Proposed Configuration

These settings will be collected or confirmed per project when the guardian is implemented. They are not active global defaults.

- Guardian enabled, delegated authority, and allowed providers and profiles.
- Mapping from profile names to supported models and efforts.
- Maximum launches, non-progress cycles, guardian calls, and runtime escalations per logical work item.
- Per-run elapsed-time limits and supported interruption behavior.
- Heartbeat cadence, separate liveness and progress windows, milestone rate limits, payload and queue limits, and tolerances for observed long tool operations.
- Required status fields, available host observation sources, and authorized telemetry transport.
- Optional metered token or monetary allowance and the source of those measurements.
- Reserved recovery and independent-review allowance.
- Permitted fallbacks and the conditions requiring user input.
- Persistence location and retention policy for supervision evidence.

An illustrative policy could trigger diagnosis after two non-progress repair rounds and permit one bounded recovery before another planning decision. Exact limits require project configuration and must account for enough independent-review capacity; the example does not authorize spending or establish a universal limit.

## 9. Persistence and Example

A proposed durable supervision ledger under `docs/operations/guardian/` records work-item lineage, attempt counters, reviewed fingerprints, finding outcomes, runtime selections, measured usage or explicit unknowns, interventions, and next conditions. Keep the current heartbeat registry and bounded transient queue in host-managed runtime storage or a generated directory such as `.agent-runtime/guardian/`, excluded from version control if introduced. Do not rewrite tracked Markdown or commit every pulse. Checkpoint only state needed for restart and retain evidence-bearing milestones and intervention records according to policy. Telemetry overhead counts against the work-item allowance. Provider credentials and full conversation dumps are not part of the ledger. These directories are proposed and are not added to generated projects by this document.

Example: an LLD audit repeatedly reports an undefined cancellation outcome.

1. The author changes the cancellation paragraph, but the related state transition still contradicts it.
2. A second review reports the same contract defect. The controller triggers diagnosis under the illustrative policy.
3. The guardian inspects the exact clause, transition, and closure criterion. It identifies an incomplete cross-section repair rather than a need to buy more reasoning by default.
4. The coordinator assigns the architect one repair covering the owning contract and transition, then schedules independent review of affected behavior.
5. Verified closure resumes the configured approval workflow. A remaining valid contradiction stays open and consumes only the remaining authorized recovery allowance.

If the guardian instead finds that the auditor used an old snapshot, refresh inputs and perform the affected review. If user requirements themselves conflict, present the conflicting requirements and a concrete product choice to the user.

## 10. Implementation and Acceptance Plan

1. Define the versioned event protocol, active-work registry, ledger, and deterministic liveness/progress watchdogs; replay synthetic event histories before introducing a guardian model call.
2. Add bounded guardian instructions and task-specific runtime selection without changing design approval authority.
3. Integrate host observation and cancellation separately for each supported runtime; report unsupported capabilities honestly.
4. Pilot repeated-finding, stale-snapshot, genuine-new-finding, environment-failure, and unavailable-model cases.

Acceptance checks must demonstrate that unchanged retries are stopped, valid findings remain open, author and auditor contexts remain independent, counters survive restarts and renamed attempts, guardian overhead is bounded, unavailable telemetry is not fabricated, and an uncancellable host is never described as enforcing a hard in-flight limit. Exercise duplicate and delayed events, continuing heartbeats without progress, observed long tools without agent heartbeats, telemetry outages, dependency waits and cycles, and recovery after supervisor restart. A completed-state report without required evidence must not release the next approval gate. Verify that routine pulses cause zero model calls, unchanged pulses cannot renew progress or resource allowances, milestones are coalesced without losing required evidence, oversized payloads and full queues are bounded, telemetry recovery cannot loop, and transient pulses do not churn tracked documentation.

## Version History

| Version | Date | Decision | Scope |
| --- | --- | --- | --- |
| 1 | 2026-10-18 | User accepted the initial version | Coordinator/controller/guardian separation, bounded recovery, runtime selection policy, and efficient heartbeat contract |

Specific model mappings, project budgets, and runtime integrations remain project configuration or implementation decisions. No independent audit or live watchdog execution is claimed by this acceptance record.
