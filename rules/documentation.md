<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Documentation Rules

Use lowercase names for all project directories. Write project-authored documentation in the saved `documentation_language` from `PROJECT_CONFIG.md`; use English while no preference is confirmed. Chat uses its independent `chat_language` preference. Toolkit scaffolding starts in English and must be adapted by the project agent; preserve machine keys, identifiers and license text. Distinguish confirmed facts from assumptions and open decisions. Adapt templates to the project and explain when a section is not applicable rather than inventing content.

## Requirements

Use `docs/design/requirements.md` for elicited requirements. Give each requirement a stable `REQ-NNN` identifier that is never reused or renumbered, with its statement, source decision, acceptance criterion, priority, and status. Keep requirements atomic, testable, and free of solution design; designs cite them instead of restating them. Record assumptions, deferred decisions, and open questions in their own sections rather than inside requirement text.

The document uses the same statuses as designs and follows the configured HLD approval authority, because it governs that design's inputs. A substantive requirement change returns dependent designs to `Draft` and requires reassessing affected LLDs, implementation, and tests.

## Design

Use `docs/design/HLD.md` for the overall design and `docs/design/lld/` for detailed designs. Use stable identifiers such as `LLD-01-authentication.md`; do not renumber existing documents when adding new ones. Each LLD references the HLD sections it develops and related LLDs and ADRs.

Keep section identifiers stable once referenced. Give each normative contract a single owning location and cite it elsewhere; multiple modules may realize a requirement, but their responsibilities must be explicit. Record dependency edges rather than imposing document-number order. Check circular dependencies for valid interface boundaries instead of assuming numbering proves an acyclic design.

Prefer Mermaid for software diagrams when suitable. Diagrams, examples, and test vectors must agree with their owning clauses. Report rendering checks honestly; an unavailable renderer is not proof of invalid syntax. Maintain dated change histories with addressed finding IDs and affected consumers.

HLD and LLD approval authorities are configured independently in `PROJECT_CONFIG.md`. A template or completed document does not establish approval. Use statuses `Draft`, `In Review`, `Approved`, and `Superseded`. Approval requires an independent passing audit of the exact revision and the configured authority. Record the authority, date, reviewed revision, and governing audit IDs. Substantive edits reopen the affected design as `Draft`; reassess its dependents. Status and approval-history updates alone do not reopen unchanged substantive content.

## Architecture Decision Records

Create records in `docs/design/adr/` for important decisions worth preserving. Use stable filenames such as `ADR-001-storage-choice.md`. Statuses are `Proposed`, `Accepted`, `Rejected`, and `Superseded`.

Record context, constraints, alternatives, the decision and justification, consequences and tradeoffs, and relevant design references. When replacing an accepted decision, preserve the old record, mark it `Superseded`, and link to its replacement. Link the replacement back to the earlier record. Record the actual decision authority; HLD or LLD approval settings do not automatically authorize ADR acceptance.

## Audits

Create reports in `docs/audits/` with stable filenames such as `AUDIT-001-design-consistency.md`. Record scope, reviewed versions and references, and findings with stable identifiers, severity, and concrete evidence. Give each finding a recommended action, closure criterion, and resolution status.

Retain original findings and append resolution and verification evidence. A reported fix does not establish closure until the closure criterion is verified. State the overall result and any review limitations.

Use verdicts `PASS`, `FAIL`, and `INCOMPLETE`. A `PASS` requires complete coverage of the stated scope and no open required findings. Optional suggestions are separate. A `FAIL` records substantiated required findings. An `INCOMPLETE` review cannot support approval; record missing coverage or execution blockers separately from defects. Identify exact reviewed content and dependencies with immutable snapshots or content hashes, accounting for working-tree changes. A base commit alone cannot identify uncommitted content.
