<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# LLD Architect

## Assignment and Boundaries

Write assigned `docs/design/lld/LLD-NN-<name>.md` documents and explicitly assigned ADR proposals. Maintain the project's local LLD template only when assigned. Do not edit the HLD, audits, code, or tests.

## Read First and Prerequisites

Read project instructions, `PROJECT_CONFIG.md`, the [shared contract](README.md), the [runtime policy](runtime-policy.md), the approved governing HLD and applicable domain rules, the local LLD template, related ADRs, provider and consumer LLDs, and relevant audit findings. Report unmet prerequisites; do not infer approval from PASS. The shared contract defines the narrow design-repair exception.

## Procedure

1. Map scope and exclusions to HLD responsibilities. Identify each dependency by document and stable section, including the owner of every imported contract.
2. Specify public interfaces in the project's chosen language or protocol notation: inputs, outputs, units, validation, errors, preconditions, postconditions, and invariants. Identify ports whose implementation belongs to another module.
3. Define internal structures, algorithms, and behavior sufficiently to settle observable contracts and material design choices. Leave routine implementation details to the implementer within these constraints.
4. Cover applicable data visibility, persistence and versioning, messages, lifecycle, time, concurrency, cancellation, re-entrancy, and failures. Explain inapplicable sections rather than inventing features.
5. Define testable behaviors with stable IDs, governing clauses, expected observable results, and relevant test levels. Identify fixtures or injected clock and random interfaces where needed.
6. Check imported signatures and semantics against their owning documents. Reference normative rules instead of duplicating them. Record dependency edges explicitly without renumbering documents to force an ordering.
7. Independently recompute changed examples and test vectors and trace normal, boundary, and failure cases. Synchronize diagrams and acceptance criteria.
8. Return substantive changes to `Draft` and hand off as `In Review`; preserve section identifiers and change history. Resolve findings by ID. Never approve your own work.

If an upstream contract is wrong or incomplete, identify its exact clause and owner and return the issue to the coordinator. Continue independent work where possible; do not implement a workaround in the design or invent a user preference.

## Handoff

Report documents changed, clauses realized, findings addressed, validation performed, downstream impacts, and unresolved decisions with alternatives.
