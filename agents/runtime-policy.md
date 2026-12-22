<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Runtime Selection Policy

Role instructions are provider-neutral Markdown. They do not install native agents, assign tool permissions, or select a runtime model by themselves.

## Selection

Use the consuming project's confirmed runtime preferences and available host capabilities. Do not copy source-project model identifiers, provider aliases, reasoning levels, or account assumptions as universal defaults.

When runtime choices matter and are not established, the coordinator records the available host, supported settings, selected per-role settings, and applicable cost constraints in `PROJECT_CONFIG.md`. Resolve routine choices within delegated authority and ask only for user-owned preferences or commitments. Runtime preferences are optional for a project using manual role handoffs; their absence must not block unrelated design work.

Keep shared role bodies separate from provider-specific launch adapters. Before adding adapters, verify their configuration format, discovery behavior, supported settings, and account availability in the actual host. YAML or TOML syntax alone does not prove discovery or a successful launch.

The reusable repository supplies Codex and Claude Code adapter templates that inherit host settings until a project chooses explicit settings. Follow the runtime setup guide copied to `docs/runtime-adapters.md` when installing native definitions. Changing model preferences in Markdown alone does not reconfigure an installed adapter or a running session; reconcile the native configuration and verify the next launch.

Optional guardian routing selects configured profiles by role and task class. Save its approved catalog and transitions in `PROJECT_CONFIG.md` as `guardian_routing`, synchronize the controller explicitly, and reserve each planned run against the logical work item's allowances. Plans record requested settings; only the launcher can confirm execution settings. The guardian proposes transitions within this policy and cannot invent a provider, change model pins underneath another run, or reset counters.

## Launch and Escalation

Supply the assigned target, write paths, accepted decisions, governing revisions, completion criteria, and handoff requirements. Launch only when delegation is authorized. Preserve separate author and auditor contexts.

Select runtime settings before launch. A prose request does not change a running model. If settings are unavailable, report the requested settings and observed failure; do not silently substitute an audit runtime or claim unconfirmed settings.

Escalate for a concrete unresolved reasoning problem within the project's authority and budget. Return the problem and completed work for a properly configured launch rather than starting a nested CLI merely to switch settings. Keep requested and confirmed runtime facts distinct.

## Calibration

When available, record settings, elapsed time, usage, actionable findings, repair cycles, and later regressions. Compare representative tasks before claiming one configuration is more effective. Do not reduce review coverage to meet a usage target or call unmeasured assignments benchmark-proven.

When a project enables shared quota/context monitoring, the coordinator keeps a durable recovery record at meaningful boundaries and honors admission gates before new model launches. Account-wide quota includes other projects; conversation context is a separate host signal. Unknown telemetry never establishes available allowance. On a checkpoint request, preserve unfinished work and the next action; the deterministic runner writes the managed entry-point summaries and performs only explicitly authorized Git preservation. Specialists retain their existing prohibition on commits, pushes, recursive delegation, and self-approval.

## Context Preservation

When the project enables `guardian_compaction`, request compaction at 70% occupied context for the coordinator and 75% for specialists; use a fresh bounded guardian context per incident. Preserve a durable handoff at safe boundaries containing decisions, exact governing revisions, unresolved findings, evidence references, and the next action. After compaction, reread governing sources and reconcile findings before continuing. Never treat a summary as approval or reset work counters. The cooperating host must confirm actual compaction and recovered capacity; requested native settings are not confirmation. The initial host allowance is two requests per context, with at least ten percentage points reclaimed each time. At 80% occupied context, ineffective recovery, or exhausted allowance, checkpoint instead of repeating compaction. Account quota gates take priority.

If a project explicitly enables bounded fresh-context recovery and its monitor allows optional context telemetry, the coordinator may reserve one replacement Codex specialist run through the recovery planner. Stop and reconcile writers first; preserve the checkpoint, original handoff, role, scope, target/dependency revisions, criteria, and finding IDs. Consume existing launch/recovery allowances and retain the same profile. Use one fresh native conversation and one bounded work turn, with no host retry or manual compaction. Unknown occupied context remains unknown; strict measurement preferences and shared quota gates cannot be bypassed. A fresh context does not establish acceptance or approval. The planner does not replace the coordinator or change the guardian incident contract.
