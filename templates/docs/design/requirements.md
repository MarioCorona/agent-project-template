<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Requirements: <Project Name>

- Status: Draft

## 1. Purpose and Scope

<State goals, expected outcomes, scope, and explicit exclusions from confirmed configuration.>

## 2. Interview Status

| Scope area | Questions answered | Open questions | Ready for audit |
| --- | --- | --- | --- |
| <Area> | <Count or list of REQ IDs> | <IDs or None> | <Yes or No> |

<The requirements-analyst asks one question per turn and records each answer before asking the next. An area without an acceptance criterion is not ready for audit.>

## 3. Functional Requirements

| ID | Requirement | Source | Acceptance criterion | Priority | Status |
| --- | --- | --- | --- | --- | --- |
| REQ-001 | <Single observable behavior> | <User decision, date, or governing document> | <Condition that decides pass or fail> | <Must, Should, or Could> | <Proposed, Accepted, or Superseded> |

<One atomic, testable statement per row. Record no solution design; identifiers are never reused or renumbered.>

## 4. Quality Requirements

| ID | Attribute | Measurable target | Condition | Verification | Priority |
| --- | --- | --- | --- | --- | --- |
| REQ-NNN | <Performance, accessibility, reliability, or other> | <Threshold with units> | <When the threshold applies> | <How it will be checked> | <Priority> |

<Unmeasurable adjectives are not quality requirements. State the condition under which each threshold holds.>

## 5. Constraints

<Record technical, operational, legal, device, and process constraints with their source. Distinguish a constraint imposed on the project from a decision the project may still make.>

## 6. Explicit Exclusions

<List what is deliberately out of scope, with the reason. An exclusion must not contradict the configured scope.>

## 7. Assumptions and Deferred Decisions

| ID | Statement | Kind | Owner | Resolution condition |
| --- | --- | --- | --- | --- |
| <ASM-001 or DEF-001> | <Assumption or deferred decision> | <Assumption or Deferred> | <User or role> | <What must happen to settle it> |

<An assumption is not a confirmed requirement. A deferred decision records what was intentionally postponed, not what was forgotten.>

## 8. Open Questions

| ID | Question | Blocks | Priority |
| --- | --- | --- | --- |
| <OPQ-001> | <Single specific question for the user> | <REQ IDs or scope area> | <Priority> |

<Queue pending questions here, in priority order, when no interactive user channel is available. A declared open question is missing coverage, not a settled decision.>

## 9. Traceability

<Map requirement identifiers to the HLD sections, LLDs, and tests that realize or verify them once those exist. Requirements own the expected outcome; designs own how it is achieved.>

## Appendix A. Change History

| Date | Summary | Findings addressed | Affected requirements |
| --- | --- | --- | --- |
| <YYYY-MM-DD> | <Change> | <IDs or None> | <IDs or None> |

## Appendix B. Approval History

| Date | Authority | Exact reviewed revision | Governing audit IDs | Conditions |
| --- | --- | --- | --- | --- |
| <YYYY-MM-DD> | <Configured HLD authority> | <Snapshot or hash> | <IDs> | <Conditions or None> |

<Record actual approval under PROJECT_CONFIG.md after an independent PASS. A template does not establish approval.>
