<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Guardian Role and Runtime Planning

This increment adds [guardian instructions](../agents/guardian.md), optional provider wrappers, and a deterministic runtime planner on top of the [local controller](guardian-controller.md). It selects authorized profiles and persists requested settings without invoking a model or changing shared native configuration. Account verification, host telemetry and execution are implemented by the separate [preflight](codex-host-preflight.md), [host adapter](codex-host-adapter.md) and [launcher](guardian-launcher.md) integrations. Planning alone establishes none of those observations; automatic guardian reasoning remains future work.

## Project Authority

Keep the approved routing policy in the optional `guardian_routing` answer inside the authoritative `PROJECT_CONFIG.md` block. The initializer accepts and validates that object through `configure`; unrelated projects do not need to supply it. Existing `runtime_settings` remain the static per-role installation preferences. A routed per-task plan is a separate requested configuration and does not silently replace those installed settings.

After initializing the controller ledger with a project-approved resource policy:

```sh
python3 scripts/guardian.py --workspace /path/to/project configure-routing --from-project
```

The selected native tools must include every provider in the policy, including alternatives. If saved preferences change, planning, adapter rendering, and incident-packet generation refuse to use the old ledger policy until this command reconciles it. Previous plans stay immutable; an adapter for an obsolete plan cannot be rendered as current. `show-runtime` may still inspect its historical record.

The API is a trusted local coordinator interface. For standalone simulations, `configure-routing --input path/to/policy.json` accepts an explicitly supplied policy without reading project preferences. That mode is not proof of user authorization or account availability. The caller must supply an authorized policy; it is not an access-control boundary against a malicious local coordinator.

## Policy Fields

See the [illustrative policy](../examples/guardian/routing.json). Its model named `example-review-model` is a placeholder, not an available model or recommendation. Replace placeholders with confirmed provider-supported choices before a real launch.

- `v`: policy schema version 1.
- `profiles`: named provider, model, effort, declared level, and audit eligibility. Null model and effort inherit both host settings; explicit profiles supply both as nonempty strings.
- `routes`: default profile for each required specialist and the guardian; mutation-tester is an optional explicit route, with optional `routine` and `complex` task-class choices. Existing policies may omit mutation-tester; planning that role fails until its explicit route is configured. A route for `requirements-analyst` records its preferred settings for an interactive session; it does not make a non-interactive launch able to interview the user. The coordinator declares task class; the planner does not infer complexity from file length or repeated failures.
- `escalations`: explicitly authorized transitions to a higher declared profile level.
- `fallbacks`: explicitly authorized alternatives when a trusted host reports the selected profile unavailable.
- `max_escalations_per_work_item`: persisted work-lineage limit, counted across roles and attempts.

Declared level is a project-defined ordering, not a measured quality ranking, token budget, price, or equivalence between providers. Audit eligibility is an explicit policy requirement for auditors and review-category tasks; it does not prove review quality. A fallback cannot select an audit-ineligible profile for required review. Repeated failures are grounds for diagnosis, not automatic permission to escalate.

## Planning and Resource Reservations

```sh
python3 scripts/guardian.py --workspace /path/to/project plan-runtime --assignment /path/to/assignment.json --task-class default
python3 scripts/guardian.py --workspace /path/to/project show-runtime --run run-id
python3 scripts/guardian.py --workspace /path/to/project render-adapter --run run-id
```

Planning atomically selects a profile, registers the bounded assignment, consumes a launch reservation, and records an immutable plan. If registration or a policy check fails, both the plan and reservation roll back. A successful reservation remains consumed even if the external launcher later fails; version 1 does not refund or retry automatically. Do not call `register` separately for the same run before `plan-runtime`.

Each plan includes the policy fingerprint, task class, chosen profile, selection reason, fallback evidence, escalation source, and requested model/effort. Confirmed settings are null and execution is `NOT_RUN`. Nothing in this increment claims that a runtime used the requested model.

Escalation requires a terminal previous run with the same work lineage and role, a concrete reason, and an allowed profile edge. Use `--escalate-from`, `--profile`, and `--reason`. The assignment should use a recovery category when the normal workflow is inhibited. Ending a local run record does not itself stop its external process; the coordinator must establish that the old execution actually ended before a real relaunch.

Renaming the task or changing its class to obtain a higher-level profile cannot bypass explicit escalation. Limits survive process restarts and policy reconfiguration. A new initial role may select its configured complex-task route directly; the coordinator remains responsible for honest classification.

`--unavailable` accepts a JSON object mapping unavailable profile names to actual observed failure descriptions. Only configured fallback edges are considered, cycles terminate, and unknown or empty failure claims fail validation. Host observations are supplied by the trusted caller, not independently verified by the planner. A fallback to a higher-level profile also consumes escalation allowance.

## Task-Specific Native Definitions

`render-adapter` returns JSON containing the native definition as a string. It writes no `.codex/` or `.claude/` project settings, does not register a native agent, and does not create a process. Explicit model and effort settings are rendered together; inherited profiles retain the template behavior.

The launcher must load the definition in a task-scoped context, enforce existing write ownership, verify governing design revisions, and inspect the actual resolved model and effort. Codex custom-agent settings can override spawn settings, so issuing a prose model request is insufficient. See the [official Codex subagent documentation](https://learn.chatgpt.com/docs/agent-configuration/subagents). Claude Code wrappers use native frontmatter; see [its official subagent documentation](https://code.claude.com/docs/en/sub-agents). Account access and supported settings still require checks in the target host.

The [foreground launcher](guardian-launcher.md) now consumes these plans through fresh CLI processes and task-scoped instruction arguments. It does not install named native agents. The coordinator must verify design revisions and write ownership before invoking it; observed runtime settings can remain unknown. Immutable plans and separate execution observations retain their distinct meanings.

Optional guardian wrapper templates live under `templates/guardian/`, separate from the default specialist adapters. The initializer copies the guardian Markdown instructions with the other shared role documents but does not install its optional native wrappers or copy the controller into the consuming project. The [shared toolkit installation](installation.md) exposes that engine through `agents-monitor guardian`; project supervision still requires explicit configuration. Render optional wrappers through an explicitly reserved guardian plan when integrating the host.

## Bounded Diagnosis

```sh
python3 scripts/guardian.py --workspace /path/to/project incident-packet --work work-item-id
```

The packet is bounded to 8 KiB, includes remaining allowance, active incident causes, open finding fingerprints, and recent run references, and marks truncated lists. It excludes full transcripts and fabricated metering. Generating a packet is a deterministic data operation with zero model calls and no guardian reservation. A subsequent guardian invocation must first reserve a `guardian` role/category assignment; the existing controller counts it against both guardian and recovery allowances.

The guardian reads actual governing clauses and evidence as needed, diagnoses one incident, and proposes one bounded recovery. Its output does not execute a repair, close a finding, cancel a run, or approve a design. The coordinator routes the proposal and the controller validates any requested runtime transition before launch.

## Synthetic Planning Example

Use a fresh test workspace and the same initialization command as the controller guide, then:

```sh
mkdir -p /tmp/guardian-routing-demo
python3 scripts/guardian.py --workspace /tmp/guardian-routing-demo init --policy examples/guardian/policy.json
python3 scripts/guardian.py --workspace /tmp/guardian-routing-demo configure-routing --input examples/guardian/routing.json
python3 scripts/guardian.py --workspace /tmp/guardian-routing-demo plan-runtime --assignment examples/guardian/assignment.json
python3 scripts/guardian.py --workspace /tmp/guardian-routing-demo render-adapter --run example-run-1
python3 scripts/guardian.py --workspace /tmp/guardian-routing-demo incident-packet --work example-cancellation
```

The default example inherits settings, reserves one review attempt, and exports an unexecuted Codex definition. No real account, paid model call, or audit is used. Tests also cover explicit and inherited profiles, fallback cycles, audit eligibility, policy drift, role/lineage changes, concurrent guardian reservations, and persistence across CLI processes.
