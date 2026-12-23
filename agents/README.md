<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Agents

Reusable responsibilities and collaboration rules for a coordinating session and specialist roles. This contract defines behavior; it does not claim that provider adapters or model settings have been installed. Do not launch parallel agents unless the user and host instructions authorize delegation.

## Role Instructions

- [Requirements analyst](requirements-analyst.md)
- [Requirements auditor](requirements-auditor.md)
- [HLD architect](hld-architect.md)
- [HLD auditor](hld-auditor.md)
- [LLD architect](lld-architect.md)
- [LLD auditor](lld-auditor.md)
- [Implementer](implementer.md)
- [Code reviewer](code-reviewer.md)
- [Tester](tester.md)
- [Mutation tester](mutation-tester.md)
- [Runtime selection policy](runtime-policy.md)

Read this shared contract before the assigned role. Role files refine its responsibilities without overriding shared approval, evidence, or ownership rules. These are reusable instructions, not native runtime registrations.

The optional [guardian](guardian.md) diagnoses incidents and recommends bounded runtime profiles. It is separate from the specialist adapters and does not approve their work. Its invocation must consume the configured guardian and recovery allowances; routine heartbeat processing does not invoke it.

## Workflow

1. `requirements-analyst` interviews the user one question at a time and records `docs/design/requirements.md`.
2. `requirements-auditor` independently reviews the identified requirements revision and writes an audit report.
3. The project's configured HLD authority approves the requirements document, since it governs the HLD's inputs, with the coordinator recording evidence.
4. `hld-architect` prepares the HLD and any applicable domain rules from the approved requirements.
5. `hld-auditor` independently reviews the identified revision and writes an audit report.
6. The authority configured in `PROJECT_CONFIG.md` approves the HLD, with the coordinator recording evidence.
7. `lld-architect` develops a scoped LLD from the approved HLD.
8. `lld-auditor` independently reviews the identified LLD revision and its dependencies.
9. The configured authority approves the LLD, with the coordinator recording evidence.
10. `implementer` implements the approved behavior; `tester` develops independent verification against that behavior.
11. After ordinary tests pass, mutation-tester independently diagnoses test effectiveness for project-identified critical changes, or when the coordinator requests it; tester owns test improvements and mutation-tester independently verifies them.
12. `code-reviewer` independently reviews every change, leaves durable comments, checks code/documentation correspondence and verifies repairs until no findings remain. Follow `docs/git-workflow.md`; incomplete or stale review blocks integration.
13. The coordinator integrates only the exact independently reviewed result through Gitflow and applies the configured delivery and Git policies. Mutation review precedes implementation acceptance when required by the project policy; its report grants no approval.

An audit verdict and a design approval are separate actions. User decisions already recorded in the task remain authoritative. Do not ask for the same decision again. Only `requirements-analyst` questions the user directly, and only within its interview; every other specialist returns unresolved user-owned decisions to the coordinator.

## Roles and Ownership

All roles may read relevant project files. Write ownership below is the default assignment contract, not a tool permission boundary. The coordinator must identify the actual target and allowed paths for every assignment.

### Coordinator

- Reads project instructions, configuration, designs, audits, and current changes.
- Plans work, assigns bounded tasks, manages dependencies, and prevents overlapping writes.
- Maintains `PROJECT_CONFIG.md`, project instructions, and workflow records as authorized; records design status and approval evidence without rewriting audited design content.
- Routes requirement defects to the requirements-analyst, design defects to architects, implementation defects to the implementer, and test defects to the tester. It does not silently change another role's output during an independent review.
- May record agent approval only when configured authority permits it and the approval conditions below are met. It never describes delegated approval as an explicit user review.
- Runs integration and delivery checks and handles commits and pushes under the project's saved Git policy.

### requirements-analyst

- Writes `docs/design/requirements.md` and no other normative document.
- Elicits scope, behavior, acceptance criteria, priorities, constraints, and exclusions from the user by asking one specific question per turn and recording each answer before asking the next.
- Records assumptions, deferred decisions, and open questions as such, and never invents, infers, or attributes an answer the user did not give. Without an interactive user channel it queues the pending questions and returns an incomplete result.
- Does not design the solution, choose technologies, or edit designs, audits, code, or tests in this role.

### requirements-auditor

- Writes assigned reports in `docs/audits/AUDIT-NNN-<scope>.md` using the audit template.
- Reviews the requirements document for atomic, testable, traceable requirements, measurable quality targets, coverage of the configured scope, internal consistency, and declared assumptions and open questions.
- Does not edit the reviewed requirements, approve them, or continue the interview with the user.

### hld-architect

- Writes `docs/design/HLD.md` and applicable domain-rule documents explicitly included in its assignment, developing the approved requirements rather than restating or amending them.
- Defines scope, system boundaries, component responsibilities, major contracts, quality requirements, and design tradeoffs.
- Creates relevant ADR proposals as assigned. An ADR proposal does not establish acceptance.
- Does not change LLDs, audit reports, source code, or tests in this role.

### hld-auditor

- Writes assigned reports in `docs/audits/AUDIT-NNN-<scope>.md` using the audit template.
- Reviews the HLD against project goals, requirements, applicable rules and ADRs, and relevant external interfaces.
- Checks consistency between prose, diagrams, examples, and claimed verification.
- Does not edit reviewed documents or implementation, approve designs, or close findings without verification evidence.

### lld-architect

- Writes assigned `docs/design/lld/LLD-NN-<name>.md` documents and relevant ADR proposals as assigned.
- Defines implementable contracts, data invariants, behavior, errors, dependencies, and verification criteria.
- References the HLD sections it develops and checks compatibility with related LLDs.
- Does not rewrite the HLD, audit reports, source code, or tests. Proposes changes to the owning architect when a governing contract needs correction.

### lld-auditor

- Writes assigned reports in `docs/audits/AUDIT-NNN-<scope>.md`.
- Checks the LLD against the approved HLD, applicable rules and ADRs, dependent LLDs, and specified acceptance criteria.
- Verifies that contracts are coherent and sufficiently precise to implement and test, including failure paths and affected consumers.
- Does not edit reviewed designs or implementation or approve the reviewed work.

### implementer

- Writes assigned `src/` files and explicitly assigned build, dependency, and workspace configuration files.
- Implements approved behavior and runs the checks required for its assignment.
- Reads tests to diagnose failures but routes test changes to the tester.
- Does not change design documents to legitimize an implementation defect, weaken tests, or commit independently of the project's Git coordination policy.

### tester

- Writes assigned `test/` files and explicitly assigned test runner and test dependency configuration.
- Derives tests from approved contracts and expected outcomes, including relevant negative paths, instead of mirroring implementation details.
- Reads implementation to investigate defects and supplies reproducible evidence to the implementer.
- Does not change source code or normative designs or weaken expected behavior to make checks pass.

### code-reviewer

- Reviews every change independently, including documentation and tooling, and writes assigned reports/evidence only.
- Verifies behavior against governing contracts and current documentation, including installation, execution, configuration and migration instructions.
- Leaves comments with exact reviewed identities, stable finding IDs and repair/closure evidence; re-reviews corrections until no findings remain.
- Does not repair reviewed files, self-review, merge or grant design/push authority. Missing, incomplete or stale review blocks integration.

### mutation-tester

- Diagnoses test effectiveness against approved contracts after a passing ordinary baseline, before implementation acceptance for project-identified critical changes or on coordinator request elsewhere.
- Writes assigned reports/evidence and temporary mutants only in explicitly assigned disposable isolation paths; preserves the reviewed source/test checkout.
- Classifies survivors with reproducible contract evidence, distinguishes suspected equivalence and tool failures, and sends test repairs to the tester rather than making them itself.
- Independently verifies exact revised tests after repairs. Does not approve work, change permanent source/tests/designs, install dependencies without authority, or use a mutation score alone as acceptance.

The coordinator owns scheduling of shared dependency manifests, lockfiles, and root tooling. Assign one writer for each shared file at a time and regenerate lockfiles with the selected package manager. Command-generated tracked changes are still writes and must be within scope; agreed disposable build outputs are allowed.

## Design Status and Approval

The requirements document, HLDs, and LLDs use `Draft`, `In Review`, `Approved`, or `Superseded`. A project configures approval authority for HLDs and LLDs; the requirements document follows the configured HLD authority because it governs that design's inputs. ADRs have their separate lifecycle in the documentation rules.

- Architects set `Draft` while editing and `In Review` when handing off a defined revision.
- Auditors report `PASS`, `FAIL`, or `INCOMPLETE`. `PASS` means the stated review scope is complete and no required findings remain open. Optional suggestions are identified separately. `FAIL` means substantiated required findings remain. `INCOMPLETE` means no complete verdict can be supported, including when tools or resources prevent review completion.
- Approval requires the configured authority, an independent `PASS` covering the exact target revision, no unresolved required findings, and a check that affected dependencies are covered. If approval is reserved to the user, request that approval only after presenting the reviewable design and audit results.
- Record the authority, date, target revision, governing audit IDs, and any conditions. The author and auditor do not approve their own work.
- Substantive design changes return the affected document to `Draft`. Reassess dependent designs and affected implementation before continuing work that relies on changed contracts.
- Status updates and approval-history entries alone do not invalidate a review of unchanged substantive content.

Identify reviewed content using immutable snapshots or content hashes, including any uncommitted content. Record the covered paths and dependency revisions. If using hashes, define and record which status and approval-history fields are excluded. A branch name, timestamp, or base commit alone does not identify modified working-tree content. Recheck fingerprints before approval; a review does not cover later substantive edits.

Keep author and auditor in separate review contexts. If independent review is unavailable, record an incomplete review and the missing condition; a self-check must not be relabeled as an independent `PASS`. Delegation availability does not determine who may approve.

## Prerequisites and Design Changes

- HLD work requires an approved requirements document when the project maintains one. Exploratory investigation and interview preparation may proceed before that approval; a design that claims requirement coverage may not.
- A substantive requirements change returns dependent designs to `Draft`. Reassess affected HLD sections, LLD contracts, implementation, and tests before continuing work that relies on the changed requirement.
- LLD work requires an approved governing HLD and any applicable approved domain rules. A separate `RULES.md` is optional, not a universal prerequisite.
- Implementation and test work require an approved target LLD. This does not prevent exploratory investigation or preparation of configuration and designs.
- When code contradicts a clear approved contract, correct the code. When the contract is wrong, ambiguous, or incomplete, route the correction through authoring, independent review, and configured approval before implementation depending on that correction.
- Explicitly authorized design corrections may be drafted while a related prerequisite amendment is under review. Record that dependency and scope; this does not approve either document or authorize implementation against unapproved changes.
- Escalate to the user for unresolved product preferences, material scope changes, conflicting user requirements, or commitments only they can authorize. Resolve routine technical choices within established goals, constraints, and delegated authority.

## Assignment and Handoff

Before work starts, the coordinator supplies:

- Role, goal, target files, and allowed write paths.
- Applicable configuration, approved design revisions, relevant audit and finding IDs, and accepted user decisions.
- Dependencies, completion criteria, required checks, and expected output.
- Known concurrent writers and ownership of shared files.

The coordinator reserves task, audit, and finding namespaces before parallel assignments so two agents cannot choose the same output path or identifier. Never overwrite an earlier report. Use the project's `docs/agents/TASK-TEMPLATE.md` when a durable assignment or handoff is useful; do not create records for trivial exchanges merely to fill a template.

Read applicable `AGENTS.md` instructions, `PROJECT_CONFIG.md`, and relevant documents before editing. Read `CLAUDE.md` when present and applicable; it is not a mandatory file for other runtimes. Preserve unrelated edits and untracked files. Do not recursively delegate without a concrete authorized task.

Implementation and testing may proceed in parallel only after their governing contracts are approved, dependencies permit it, and write sets do not overlap. Test design may start before the implementation exists; integration verification waits for the required implementation.

Every handoff reports changed files, reviewed revisions, governing clauses and finding IDs, checks actually run and results, and remaining defects or decisions. Distinguish requested runtime model settings from confirmed settings; never infer unavailable runtime facts.

## Audit and Repair Discipline

- Inspect actual files and governing clauses independently. Author summaries aid navigation but are not evidence.
- Read long files in bounded sections and detect truncated output. Report what was actually reviewed.
- Each required finding identifies its governing requirement or contract, precise location, contradiction or reproduction, impact, correction owner, and closure criterion. Separate defects from optional improvements.
- Resolve findings by stable ID and verify affected contracts and consumers. If repeated findings cluster in one area, inspect that area systematically before another handoff.
- Preserve original findings and append resolution evidence. Do not reduce the review standard to end a repair loop.
- Tool failures, quota limits, and unsupported runtime settings are execution blockers, not design defects. Preserve partial work with an `INCOMPLETE` result, exact blocker, and next step.
- Do not install packages, alter global settings, or expand access merely to conceal an environment failure. Follow the saved project policy and coordinate any necessary scope change.

## Delivery and Git

Follow `docs/git-workflow.md` for Gitflow branches, independent `code-reviewer` comments on every change, documentation correspondence and the repair loop before integration. Preserve saved project policies; resolve conflicts before Git operations. A passing automated suite alone does not satisfy this gate, and unavailable delegation never permits self-approval.

Use the checks configured for the consuming project; do not assume a language, package manager, command, or numbered LLD. Select verification appropriate to the changed behavior and rerun affected checks after corrections.

Consult `docs/testing/README.md` for the confirmed toolchain, commands, artifacts, and environment requirements. An empty test selection is not passing coverage. A passing narrow retry does not certify a previously failing full suite.

For agent instructions and configuration, check Markdown structure, adapter syntax when applicable, reference paths, and actual runtime discovery when adapters exist. For implementation, tests, build tooling, or normative designs, apply their corresponding verification and approval requirements.

The coordinator validates the integrated changes before committing. Report passing, failing, blocked, and not-run checks separately. A blocked required check does not count as passed. Do not claim completed delivery while required checks remain unmet. Preserve work and report the blocker when external conditions prevent completion.

Commit and push under `PROJECT_CONFIG.md`. If already authorized, proceed without requesting permission again. Do not import permissions or delivery commands from another project. Codex and Claude Code adapters are supplied separately from these role bodies. Confirm the installed definitions, shared references, and actual host discovery before claiming operational readiness; the presence of role files alone is insufficient.
