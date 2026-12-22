<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# High-Level Design: <Project Name>

- Status: Draft

## 1. Purpose and Scope

<State goals, expected outcomes, scope, and explicit exclusions from confirmed configuration.>

## 2. Requirements and Constraints

<Cite the approved requirement identifiers from docs/design/requirements.md that this design develops, with applicable domain rules, assumptions, and technical or operational constraints. Do not restate or silently amend an owned requirement; route corrections to the requirements-analyst. Assign stable references for traceability.>

## 3. Context and Architecture

<Describe system and trust boundaries, external actors, component responsibilities, and interactions. Include diagrams when useful.>

## 4. Data and External Interfaces

<Describe conceptual data, ownership, visibility, major flows, integrations, and compatibility constraints. Leave exact module contracts to LLDs.>

## 5. Key Flows and Failure Behavior

<Trace important normal, boundary, and failure paths through the responsible components. Address lifecycle and recovery where relevant.>

## 6. Decisions and Tradeoffs

<Explain major choices, alternatives, and consequences. Link important decisions to ADRs and record actual decision authority. Do not treat every routine technical choice as a user-only decision.>

## 7. Operations and Quality Targets

<Describe relevant deployment assumptions, supported platforms, security, accessibility, reliability, observability, and measurable performance targets. Do not import device or framework choices from examples.>

## 8. Detailed Design Index

| LLD ID | Responsibility | Owned requirements | Dependencies |
| --- | --- | --- | --- |
| <LLD-NN> | <Scope and owner> | <Stable references> | <IDs or None> |

<Partition responsibilities without gaps or duplicate normative definitions. IDs remain stable; dependency edges are explicit and are not inferred from numbering. Link actual LLD documents when created.>

## 9. Verification Approach

<Explain how requirements and key flows will be verified, consistent with configured completion checks.>

## 10. Risks, Assumptions, and Open Decisions

<Record impact, alternatives, recommendation, decision owner, and affected scope. Resolve material questions governing this scope before approval.>

## Appendix A. Change History

| Date | Summary | Findings addressed | Affected LLDs |
| --- | --- | --- | --- |
| <YYYY-MM-DD> | <Change> | <IDs or None> | <IDs or None> |

## Appendix B. Approval History

| Date | Authority | Exact reviewed revision | Governing audit IDs | Conditions |
| --- | --- | --- | --- | --- |
| <YYYY-MM-DD> | <Configured authority> | <Snapshot or hash> | <IDs> | <Conditions or None> |

<Record actual approval under PROJECT_CONFIG.md after an independent PASS. A template does not establish approval.>
