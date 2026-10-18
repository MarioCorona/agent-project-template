# Project Instructions

## Configuration and Autonomy

- Read root `PROJECT_CONFIG.md` before project work and consult it in subsequent sessions.
- When present, its managed JSON block is the authoritative configuration. Null or missing fields are unanswered; preserve other notes and reconcile conflicting legacy summaries.
- Inspect existing context and ask interactively only for missing decisions. Pending values do not grant approval or establish defaults.
- Continue authorized work autonomously. Ask the user only for decisions that require their input and cannot reasonably be resolved from available context.
- Apply the configured HLD and LLD approval policies independently. Follow configured completion checks and Git policies.
- Read `docs/testing/README.md` for confirmed check commands, prerequisites, and result reporting.
- Follow `docs/agents/README.md` and the assigned role file for ownership, independent review, and handoffs. Use delegation only when authorized and supported by the host; do not claim that provider launch adapters exist unless verified.
- The user may change preferences at any time. Update `PROJECT_CONFIG.md` and explain effects on pending work.

## Language

- Communicate with the user in Spanish by default; switch to English when requested.
- Write all documentation in English, including `AGENTS.md` and `CLAUDE.md`.

## Project Structure and Documentation

- Place application source code in root `src/` and tests in root `test/`.
- Follow `docs/documentation-rules.md` for design documents, decision records, and audits.
- Maintain the overall design in `docs/design/HLD.md`.
- Create detailed designs in `docs/design/lld/`, with stable filenames such as `LLD-01-authentication.md`.
- Save important decisions in `docs/design/adr/`, with filenames such as `ADR-001-storage-choice.md`.
- Save audits and their resolution history in `docs/audits/`, with filenames such as `AUDIT-001-design-consistency.md`.
- Create documents when needed; example filenames are not required project records.
- Preserve existing files and saved preferences when applying template updates.

## Directory Naming

- Use lowercase names for all project directories.
