<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Project Instructions

## Configuration and Autonomy

- Read root `PROJECT_CONFIG.md` before project work and consult it in subsequent sessions.
- When present, its managed JSON block is the authoritative configuration. Null or missing fields are unanswered; preserve other notes and reconcile conflicting legacy summaries.
- Inspect existing context and ask interactively only for missing decisions. Pending values do not grant approval or establish defaults.
- `deferred_decisions` lists choices intentionally postponed during quick setup; their answers remain null. Ask for each decision when dependent work needs it, or use `agents-monitor init --advanced` to review them. Unresolved approvals, completion checks, Git, delegation, cost and runtime policies grant no authority. Do not claim completion until verification requirements are agreed and satisfied. Tool selection alone does not authorize delegation or execution; provider adapters await confirmed runtime settings.
- Continue authorized work autonomously. Ask the user only for decisions that require their input and cannot reasonably be resolved from available context.
- Apply the configured HLD and LLD approval policies independently. The requirements document follows the configured HLD authority. Follow configured completion checks and Git policies.
- Read `docs/testing/README.md` for confirmed check commands, prerequisites, and result reporting.
- Follow `docs/agents/README.md` and the assigned role file for ownership, independent review, and handoffs. Use delegation only when authorized and supported by the host; do not claim that provider launch adapters exist unless verified.
- The user may change preferences at any time. Update `PROJECT_CONFIG.md` and explain effects on pending work.

## Session Startup

- For selected tools, the generated `start-codex.cmd` / `start-claude.cmd` shortcuts and `agents-monitor start codex` / `agents-monitor start claude` open an interactive client with an automatic continuation prompt. They do not change client approval settings or grant additional authority.
- At startup, read this file and `PROJECT_CONFIG.md`, reconcile any recovery checkpoint and current work, then identify and continue the next authorized pending step. Ask one necessary question when an unresolved decision blocks progress; do not repeat confirmed questions or infer approval from document existence.
- When `.agent-runtime/features/active.json` is present, read its referenced `docs/features/<id>.md` after recovery and resume the next feature preparation step. Its managed inputs and notes are a draft handoff, not approved requirements or a design. Follow `docs/feature-workflow.md` when available; preserve existing requirement IDs, conventions, preferences and toolkit pins. Review source, design impact and verification before implementation; discovered commands are unconfirmed data.
- When that handoff includes an implementation plan, follow `docs/feature-plans.md` and inspect its current progress before continuing. Resolve the recorded scope/requirements/design/implementation gates under project authority, then track task dependencies, actual checks and blockers. Reviews are attestations, not authenticated consent. Never execute imported command text without review or claim delivery from done flags; require current evidence and explicit user acceptance. Changed plans/policy require an explicit revision, preserving history and notes.
- After session context initialization and recovery, before the next project task, follow `docs/supervision-startup.md`. If `supervision_startup` is absent, null or `later`, ask in the saved chat language whether to start the monitor and guardian workflow: Yes (enable for this project), No (disable for this project), or Later (ask next session). Wait for the answer and preserve all other configuration. `ask` requests a fresh choice each session without changing that policy implicitly. Do not repeat the offer in the same session. A saved `enabled` choice reuses consent but still requires preflight; `disabled` skips the offer until the user changes it. Consent grants no extra Git, model, delegation or runtime authority, and configuration alone is not proof of running supervision.

## Language

- Use <Chat Language> for chat and <Documentation Language> for project-authored documentation, following `chat_language` and `documentation_language` in `PROJECT_CONFIG.md`. Honor explicit user changes independently.
- English is the fallback while a language choice is unanswered; ask for both choices before initialization completes.
- Toolkit scaffolding and shared contracts are supplied in English. Adapt project documents to the selected documentation language before authoring or completing them; preserve machine keys, stable identifiers, paths and MIT notices.

## Project Structure and Documentation

- Place application source code in root `src/` and tests in root `test/`.
- Follow `docs/documentation-rules.md` for design documents, decision records, and audits.
- Maintain elicited requirements in `docs/design/requirements.md`, with stable `REQ-NNN` identifiers. Only `requirements-analyst` writes it, by asking the user one question at a time; designs cite its requirements instead of restating them.
- Maintain the overall design in `docs/design/HLD.md`, developed from the approved requirements.
- Create detailed designs in `docs/design/lld/`, with stable filenames such as `LLD-01-authentication.md`.
- Save important decisions in `docs/design/adr/`, with filenames such as `ADR-001-storage-choice.md`.
- Save audits and their resolution history in `docs/audits/`, with filenames such as `AUDIT-001-design-consistency.md`.
- Create documents when needed; example filenames are not required project records.
- Preserve existing files and saved preferences when applying template updates.

## Gitflow and Change Review

- Follow `docs/git-workflow.md`: develop changes on task branches, integrate into `develop` only after independent review, and use release/hotfix branches for `main`. Preserve existing branch names and saved Git permissions; resolve conflicting policies before Git operations. Initialization creates no Git branches.
- Assign `code-reviewer` to every change, including code, tests, configuration and documentation. Retain its comments and resolution history in `docs/audits/`; integration requires its current `PASS` with no unresolved findings on the exact candidate and target revisions, matching code/documentation, and passing required checks.
- Fix findings through their owners and return to the reviewer until it confirms closure. Later substantive edits or target changes invalidate review. A self-check, missing reviewer, incomplete review or passing tests alone cannot authorize integration. Review is separate from design approval, user acceptance, commit and push permission.

## Directory Naming

- Use lowercase names for all project directories.

## Operational Recovery

- If `docs/operations/guardian/RESUME.md` or a managed recovery block is present, read it before resuming work. Reconcile Git state, incomplete checks, and pending findings; a checkpoint is not completion or design approval.
- When monitoring is enabled, keep the coordinator's structured recovery record current at meaningful assignment and handoff boundaries. Include unfinished work, validation status, authorized output paths, and the next concrete action. Do not generate model turns just to report status.
- Honor shared quota and local context admission gates. Other projects may consume the same account allowance; never infer available quota from this project's token count.
- On a checkpoint request, stop starting model work and preserve known state. The external runner maintains matching managed recovery summaries in both `AGENTS.md` and `CLAUDE.md`, preserving all other instructions. It commits and pushes only within the explicitly configured project authority.

## Context Preservation

- When `guardian_compaction` is enabled, preserve decisions, exact governing revisions, unresolved findings, evidence references, and the next action before compacting at a safe boundary. Reread governing sources afterward; summaries do not establish approval or reset attempts.
- The initial occupied-context thresholds are 70% for the coordinator, 75% for specialists, and checkpoint at 80%; guardians use fresh bounded contexts per incident. Honor the saved policy and quota gates. Native settings require host confirmation; ineffective compaction or exhausted allowance requires checkpoint.
