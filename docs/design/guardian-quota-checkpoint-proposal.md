<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Shared Quota Monitoring and Resumable Checkpoints

- Status: Accepted implementation baseline; monitoring remains opt-in per project.
- Date: 2026-10-19.
- Acceptance: User authorized implementation of quota and context controls with deterministic checkpoint preservation on 2026-10-19.
- Implementation: Shared quota registry, foreground Codex quota reader, project admission gates, context hooks, recovery writers, and authorized Git preservation. See the [operating guide](../guardian-monitor.md). Verified with simulated providers, fake model processes, and temporary Git remotes; no new live model test is claimed.
- Related design: [Guardian v1](guardian-proposal.md).
- Scope: Detect account-wide quota pressure and preserve resumable project work before model access is exhausted.
- User requirement: Monitor the current usage window and weekly allowance, account for concurrent projects, save current work and next actions, commit and push when authorized, and leave current state in both `AGENTS.md` and `CLAUDE.md`.

## Meaning of a Limit

Percentages in this proposal mean **remaining allowance**, not consumed allowance or a percentage of the project's own token count. Ten percent remaining means approximately 90 percent consumed in the relevant provider window.

A short provider quota window, a weekly provider quota window, a project-specific spending allowance, and a conversation's context window are separate signals. The user authorized the recommended separate protection for provider quota and conversation context. Never substitute aggregate token counts for a quota percentage or a context-capacity measurement.

Codex exposes account quota snapshots and update notifications through `account/rateLimits/read` and `account/rateLimits/updated`. A snapshot can contain multiple metered buckets and windows with `usedPercent`, `windowDurationMins`, and `resetsAt`. These fields describe observed provider windows, not an exclusive allowance reserved for this repository. See the [official app-server reference](https://learn.chatgpt.com/docs/app-server).

Do not assume `primary` means session quota or `secondary` means weekly quota. Identify returned windows by their actual duration and reset epoch. Account/provider configuration must identify relevant buckets; an unknown model-to-bucket mapping is not permission to ignore a potentially constraining bucket. A null window is unavailable or not applicable, never an invented 100 percent remaining. Current [official pricing documentation](https://learn.chatgpt.com/docs/pricing) states that Pro has no five-hour limit at present; observe actual account capabilities rather than hard-coding this plan behavior. The prior live smoke test exposed a weekly window only.

## Proposed Starting Thresholds

All values below are configurable, provisional floors rather than measured universal defaults. The most urgent applicable window governs admission and shutdown behavior; a healthy short window cannot override an exhausted weekly window.

| Stage | Short quota window remaining, when available | Weekly quota remaining | Action |
| --- | --- | --- | --- |
| Prepare | 30% | 25% | Refresh the resumable state and avoid starting long or highly parallel assignments. |
| Checkpoint and drain | 20% | 15% | Close admission to new model work, persist recovery state first, and drain only a bounded safe unit of existing work. |
| Emergency preservation | 10% | 10% | Do not spend another model turn completing implementation or explaining status. Persist known state and stop owned model execution; finish deterministic local Git preservation when possible. |

Compared with waiting for 10 percent in both windows, these floors leave more room for account-wide bursts, delayed accounting, and multiple projects reaching their closing phase together. The weekly floor is deliberately above the user's initial 10 percent suggestion for normal shutdown. The user's 10 percent suggestion becomes an emergency fallback if the monitor first sees the account after a sudden jump; it is not a target operating level. Exact differences between short and weekly floors must be calibrated from actual closure duration and observed consumption rather than treated as provider-derived constants.

Protect short and weekly windows independently. Treat provider-reported exhaustion as immediately critical. A monitor that observes remaining allowance jump directly below a later threshold skips intermediate stages. No stage requires a guardian model call.

## Dynamic Reserve for Concurrent Work

A fixed percentage cannot guarantee enough time if other projects or devices consume the same account. For each applicable window, raise the checkpoint threshold using a conservative account-wide consumption-rate estimate:

```text
checkpoint_remaining = max(
    configured_checkpoint_floor,
    account_rate_points_per_minute * (
        checkpoint_duration_minutes + observation_and_coordination_delay_minutes
    ) + measurement_margin_points + in_flight_burst_margin_points
)
```

Use percentage points per minute within one stable bucket/window/reset epoch. Do not subtract different windows, count a reset as negative consumption, or convert missing data into a zero rate. Initially use configured conservative margins; adopt a high observed rate or another explicitly defined conservative estimate only after enough fresh samples. Sparse or rounded snapshots do not establish a statistical p95. Mark predictions as estimates, including their sample count and age.

An illustrative initial checkpoint-duration allowance is two minutes, subject to local measurement. For an observed global rate of four percentage points per minute, a two-minute closure, a half-minute observation delay, and five additional margin points, the estimated requirement is 15 percentage points. At eight points per minute, it rises to 25. Short-window or weekly floors can raise it further. These examples describe quota drain, not a promise that implementation can finish within two minutes.

If the required reserve already exceeds available allowance, checkpoint immediately. If it reaches or exceeds the entire window, inhibit model launches and report that this workload cannot currently be admitted safely. Never resume automatically just because a different project finished: refresh provider observations and re-evaluate all windows.

An account coordinator should aggregate participating projects' pending closure work and in-flight requests so they do not all assume ownership of the same final reserve. Serialization can prevent a simultaneous wave of model-assisted handoffs on one host. Such reservations are cooperative local admission controls, not provider-enforced quota allocations. Unmanaged processes and other machines still consume the shared allowance and cannot be cancelled through an unrelated project's authority.

## Observation and Shared Coordination

Prefer one host-level quota observer per provider account and metered bucket, with update notifications plus bounded polling, instead of one model call or one duplicate account reader per project heartbeat. Use opaque account scope identifiers; never put credentials or account identifiers in tracked project documents.

Proposed polling starts at 60 seconds normally, 30 seconds in preparation, and 15 seconds while draining. Check freshness before admitting a new model invocation. Provider update notifications can trigger evaluation earlier. One notification changes deterministic policy state; it does not launch a guardian or ask every agent to restate progress. Runtime pulses retain their existing independent purpose.

A shared per-user runtime registry publishes fresh observations, account admission state, participating project leases, and checkpoint requests. Its actual storage path and access policy must be selected during implementation; writing outside the current workspace still requires host permission. Registry writes and reservations need locking or transactions, leases, bounded history, and crash recovery. A broker failure must not open admission by default. Multi-host coordination would require an explicitly configured shared service; a local registry alone cannot provide it.

After two missed expected observation intervals, mark quota unknown/stale and inhibit new model launches. Use one bounded refresh attempt per polling interval, not an authentication or network retry loop. Preserve active work through existing execution limits and initiate checkpointing if a fresh observation cannot be established within the configured grace period. A proposed starting grace is 60 seconds. Do not fabricate remaining quota, stop unrelated external processes, or mark a model task defective because account telemetry failed.

Latch checkpointing for a window epoch. Reopening admission requires fresh observations with at least five percentage points of hysteresis above the effective checkpoint threshold, two stable observations at least 30 seconds apart, reconciled project state, and the configured resume policy. A provider reset must be confirmed through a fresh snapshot. It does not erase work-item launch limits, findings, or incomplete acceptance criteria.

## Checkpoint and Drain Sequence

1. **Persist first.** Record checkpoint identity, trigger, observed quota, active assignments, last known progress, repository revision, and immediate next action before attempting additional implementation. Keep a rolling structured record at assignment and meaningful handoff boundaries so emergency saving can run without another model turn.
2. **Close admission.** Prevent new authoring, audit, repair, escalation, and guardian model launches for participating projects in the constrained account scope. Signal existing owned runs. Persist the account gate separately from each run's existing operational state.
3. **Drain conservatively.** Complete an existing small implementation unit only when it is already authorized, its remaining work is bounded, it fits within the closure allowance and estimated reserve, and the latest global observation still permits it. Do not start a new feature, broad refactor, repair cycle, or full audit to make a checkpoint look complete. Emergency mode skips further model-assisted implementation.
4. **Save the handoff.** Preserve current changes, reports, unresolved findings, exact requirements and design revisions, checks run and not run, blockers, ownership, and the next executable action. Label unfinished implementation and unverified evidence honestly. Active interrupted model runs retain their counters and report the quota trigger; do not mislabel them as completed or accepted.
5. **Commit preserved work.** Follow the project's existing authorization and branch rules. When authorized, use a clearly identified checkpoint/WIP commit for unfinished work and stage only the assigned project changes. Never fabricate passing checks, silently discard changes, or turn a preservation commit into a release approval. If the consuming project's saved policy forbids such commits, retain the local checkpoint and record that limitation for later resolution.
6. **Push and verify.** Push the checkpoint through the configured remote/branch policy, then verify the remote revision. Retain the local commit if push fails, record the actual error and retry instruction, and stop after a bounded attempt. Never force-push, bypass a policy, or enter a push retry loop as a quota workaround.
7. **Suspend model work.** Keep the durable next action available. Resume after quota recovery and project reconciliation according to configured authority. Starting a new chat does not reset limits or establish that unfinished work is accepted.

Saving files, writing structured state, Git operations, and many local checks do not require model inference. The external runner should perform the mechanical preservation steps using already-known metadata even if model access is exhausted. Model-generated semantic summaries must be captured earlier; no monitor can recover decisions that were never persisted. Git/network or host failures remain possible, so this is a recoverable preservation workflow, not a guarantee that every push will succeed before exhaustion.

## Resume Documents

Use `docs/operations/guardian/RESUME.md` as the canonical human-readable recovery record, backed by the existing runtime ledger for machine state. Keep its prose and root-file summaries in the consuming project's selected documentation language, with English as the fallback. This language preference does not change machine keys or recovery invariants.

Both `AGENTS.md` and `CLAUDE.md` must contain a compact, explicitly delimited operational checkpoint block with the same checkpoint ID, written without replacing user instructions or saved preferences. Each block includes actual current task and phase, unfinished work or blockers, last validation status, the immediate next action, the base Git revision, and a reference to the canonical record. A link alone does not meet the user's requirement to leave current state in both entry points.

Where `CLAUDE.md` does not exist, create only a thin bridge plus this operational block when checkpoint integration has been enabled. Generated-template language that currently prohibits duplicated project snapshots must be revised narrowly to permit these managed recovery summaries; other normative state remains in its owning design or configuration. Preserve the repository's established filename casing: `AGENTS.md` and `CLAUDE.md`.

The canonical record includes:

- Checkpoint ID and timestamp, trigger and scope, observation source/freshness, actual available quota windows and reset times.
- Current goal, assignments, owners, design/requirement revisions, active/completed/interrupted work, unresolved findings, and last confirmed outcomes.
- Modified paths, evidence references, current branch, base commit, required validation results, and explicit not-run checks.
- The next concrete command or action, expected result, stop conditions, and any genuinely user-owned pending decision.
- Recovery instructions for an interrupted checkpoint or failed push.

Three tracked files cannot be updated as one filesystem transaction, and Git plus a remote cannot participate in one atomic transaction. Use atomic replacement per file, matching checkpoint IDs, and a durable phase journal to detect and reconcile interrupted writes. A partial update must not be presented as a completed checkpoint.

The checkpoint commit cannot embed its own final Git hash without changing that hash. Store a checkpoint ID and base revision in tracked state; record the resulting commit hash and verified push receipt in the runtime journal, and resolve the commit from the checkpoint ID during recovery. Do not create an endless amend/push cycle to update the commit's own receipt. Remote confirmation is an observed Git result, not a prewritten success claim.

## Conversation Context Is a Separate Guard

If "current session" means context capacity, monitor it separately from account quota and only when the host supplies a usable current-context measurement or explicit compaction signal. Cumulative session token totals are not current occupied context after compaction. Proposed initial behavior is to refresh recovery state at 30 percent context remaining and complete a checkpoint/handoff by 20 percent; 10 percent is an emergency fallback. Missing context telemetry remains unknown and does not imply an account usage limit.

Routine durable handoffs protect against compaction even without an exact context meter. Context exhaustion does not imply weekly quota exhaustion, and a fresh conversation must read the saved checkpoint before starting further work. Account-wide consumption from other projects affects quota; it does not directly consume this conversation's context window.

## Implementation Boundaries and Verification

The implementation supplies a shared local observation registry, an explicitly configured foreground account reader, admission and interruption gates, a host-fed context signal, managed recovery writers, and bounded authorized Git preservation. It does not silently install a daemon, enable monitoring in this template repository, infer this chat's context capacity, or provide a native Claude quota reader. The earlier single live smoke authorization does not authorize new model invocations for this feature. Read the operating guide for implemented behavior and limits, including explicit account-policy reconciliation, zero default drain time, and one automatic checkpoint attempt per incident.

Implement in increments: provider-neutral observation schema and deterministic policy evaluation; shared host admission and runtime integration; durable checkpoint/document writers; bounded Git preservation; consuming-project configuration and template reconciliation. Keep provider-specific quota readers separate from role instructions. A Claude adapter must declare its actual observation capabilities rather than inventing a session or weekly percentage.

Use simulated provider observations and temporary Git remotes to test independent windows, missing windows, externally consumed quota, abrupt jumps, high global burn, delayed/duplicate/out-of-order observations, resets, changing window identities, stale telemetry, multiple competing projects, simultaneous shutdown requests, active-process interruption, incomplete code, failed checks, root-file block preservation, partial writes, failed commits and pushes, restart reconciliation, and idempotent resume. Mechanical shutdown must produce no model calls, preserve actual counters and valid findings, and never claim an unverified push or accepted implementation.
