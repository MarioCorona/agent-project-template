<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# LLD-<Number>: <Name>

- Status: Draft
- HLD references: <Sections and assigned responsibilities>
- Related ADRs and domain rules: <References, or None>
- Source paths: <Owned packages or directories>
- Dependencies and consumers: <Document IDs and contract sections>

<!--
Copy to LLD-NN-<name>.md for an actual design. Keep section identifiers stable after
publication; use Not applicable with a reason for conditional areas. Adapt language
and interface notation to the confirmed stack. Reference normative contracts rather
than duplicating them. Follow PROJECT_CONFIG.md for approval authority; this template
does not reserve all technical choices or all approvals to the user. Remove this
instruction block from the completed design.
-->

## 1. Scope and Traceability

### 1.1. Responsibilities and Exclusions

<State owned responsibilities and adjacent responsibilities owned elsewhere.>

### 1.2. Requirement Map

| HLD or domain-rule reference | Realized in this LLD | Acceptance IDs |
| --- | --- | --- |
| <Stable reference> | <Section> | <IDs> |

## 2. Dependencies

<Identify provider and consumer contracts, selected external packages or platform facilities, their authority, and compatibility constraints. Record dependency edges explicitly. Document numbers do not impose dependency order. Explain intentional cycles and their interface boundaries.>

## 3. Terms

<Define new terms only; reference existing definitions.>

## 4. Public Contracts

<For each entry point, type, message, or port, specify its exact signature or schema in the selected language or protocol, owning module, input domain and units, outputs, validation, errors, preconditions and postconditions. Distinguish an interface owner from the module implementing it. Cite governing clauses.>

## 5. Internal Design and Invariants

<Describe relevant file responsibilities, data structures, algorithms, lifecycle, and stable invariant IDs. Settle material design choices while leaving routine implementation details within these constraints to the implementer.>

## 6. Error Handling

| Condition | Detected by | Outcome | Recovery or observable effect |
| --- | --- | --- | --- |
| <Condition> | <Owner> | <Error or result> | <Expected behavior> |

## 7. Security and Information Visibility

<When applicable, specify identities, authorization, trust boundaries, sensitive data visibility, and where restrictions are enforced. Otherwise state Not applicable with a reason.>

## 8. Time, Concurrency, and Determinism

<When applicable, specify clock and random sources, event ordering, re-entrant callbacks, equal-time behavior, retries, cancellation, disposal, and reproducibility. Otherwise state Not applicable with a reason.>

## 9. Protocols and Persistence

<When applicable, define or reference messages and stored formats, validation, versions, migration or compatibility, idempotency, malformed inputs, and storage failures. Reference owning contracts instead of redefining them. Otherwise state Not applicable with a reason.>

## 10. User Interface and Accessibility

<When applicable, identify views, interactions, state sources, relevant devices and input methods, accessibility criteria, and observable error/loading behavior. Derive targets from the HLD rather than assuming a phone or browser. Otherwise state Not applicable with a reason.>

## 11. Operations, Tooling, and Performance

<Specify applicable configuration, startup and shutdown, observability, resource limits, build ownership, and measurable budgets with measurement methods. Reference shared tooling rules rather than duplicating them. Explain inapplicable areas.>

## 12. Verification and Testability

| Acceptance ID | Behavior | Governing clause | Test level | Expected observable result |
| --- | --- | --- | --- | --- |
| <T-NN-001> | <Behavior> | <Reference> | <Applicable level> | <Result> |

<Identify meaningful unit, integration, system, and regression coverage as applicable. Specify fixtures, fakes, and injected interfaces. Test-only support belongs in test/; shared production interfaces belong in src/. Recompute examples and test vectors independently.>

## 13. Risks, Assumptions, and Open Decisions

<For each unresolved item, record an ID, impact, options, recommendation, decision owner, and affected scope. Distinguish user-owned decisions from routine choices within delegated authority. Resolve material questions governing this scope before approval.>

## Appendix A. Change History

| Date | Summary | Findings addressed | Affected contracts or consumers |
| --- | --- | --- | --- |
| <YYYY-MM-DD> | <Change> | <IDs or None> | <References> |

## Appendix B. Approval History

| Date | Authority | Exact reviewed revision | Governing audit IDs | Conditions |
| --- | --- | --- | --- | --- |
| <YYYY-MM-DD> | <Configured authority> | <Snapshot or hash> | <IDs> | <Conditions or None> |

<An audit PASS is not approval. Preserve the revision identification method and approval evidence. Substantive edits return this document to Draft and require review of affected contracts.>
