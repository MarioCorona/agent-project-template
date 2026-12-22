<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# AUDIT-<Number>: <Scope>

- Date: <YYYY-MM-DD>
- Auditor: <Name or agent identity>
- Report status: <Describe the current review and follow-up state>
- Verdict: INCOMPLETE

## Objective and Scope

<State the purpose, covered areas, criteria, and exclusions.>

## Reviewed References and Evidence

<Identify reviewed paths and their exact revisions, including dependencies and uncommitted content. Use immutable snapshots or content hashes; document any excluded status and approval-history metadata. A base commit alone cannot identify working-tree edits.>

## Findings

### Finding <Stable Identifier>: <Title>

- Severity: <State severity and rationale>
- Governing requirement or contract: <Cite the exact clause>
- Evidence: <Provide concrete references and observed behavior>
- Impact: <Explain the consequence>
- Recommended action: <Describe the correction>
- Correction owner: <Identify the responsible role or document>
- Closure criterion: <Specify what must be verified to resolve the finding>
- Resolution status: <Record the current state>

<Repeat for each finding. If none were found, state that explicitly and retain review limitations.>

## Resolution and Verification History

<For each finding, append dated actions, related changes, verification evidence, and closure results. Preserve original findings.>

## Overall Result and Limitations

<State the outcome, unresolved findings, and review limitations.>

<Set PASS only after completing the stated scope with no open required findings. Use FAIL for substantiated open required findings. Retain INCOMPLETE when coverage or execution is incomplete, and describe missing coverage and blockers separately from defects. Separate optional suggestions from required findings.>
