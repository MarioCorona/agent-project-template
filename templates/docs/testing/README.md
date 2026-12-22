<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Testing Guide

This is a project-specific guide to complete after the stack and verification requirements are confirmed. It supplies no executable commands or implicit delivery defaults. Approved designs own expected behavior; actual runner configuration owns executable command behavior. Report and reconcile disagreements instead of silently choosing whichever passes.

## Prerequisites and Setup

<List supported runtimes, pinned tool versions and their authoritative files, dependency installation commands, required system libraries, and any applicable services. State the command working directory. Do not copy the reference project's package manager, browser matrix, or port numbers.>

## Test Levels and Ownership

<Select applicable levels under root test/: unit, integration, system, and regression. Explain what each verifies, its runner, and its fixtures. Create subdivisions only when needed. Test-only support belongs under test/; production helpers belong under src/.>

Derive expected results from approved contracts. Trace tests to acceptance IDs or governing clauses where useful. Keep tests deterministic and independent. Reuse meaningful coverage rather than duplicating assertions or mirroring implementation details.

## Commands and Completion Gates

| Scope | Exact command | Working directory | Required when | Expected result |
| --- | --- | --- | --- | --- |
| <Focused, integration, or full delivery> | <Confirmed command> | <Directory> | <Trigger> | <Result> |

<Document commands for one test, relevant suites, and configured delivery checks. Identify checks omitted by aggregate commands. A filter matching no tests is not evidence of coverage. After a change, rerun affected checks; evidence from an earlier revision does not certify later content.>

## Services and Environment Failures

<When applicable, describe who starts and stops test services, readiness checks, assigned ports, isolation, and cleanup. Identify an occupied port's owner before stopping a process; stop only a process known to belong to the task.>

Distinguish product defects, harness defects, and host restrictions. Record missing dependencies or blocked subprocesses as environment blockers when supported by evidence. Retry in a permitted context when available. A focused retry passing does not erase an earlier full-suite failure.

## Results and Artifacts

<Document locations for reports, traces, logs, and screenshots, and which outputs are disposable or maintained fixtures. Avoid committing generated diagnostics unless explicitly needed.>

For each reported check, record the exact command or manual procedure, tested revision, completion, exit status, useful pass/fail/skip counts, and evidence. Use `PASS`, `FAIL`, `BLOCKED`, or `NOT_RUN`; do not describe partial verification as a passing full suite.

## Manual Acceptance and Release

<Identify any manual acceptance criteria and release checks required by the actual project. Automated emulation does not prove physical-device acceptance. Local tests and private previews do not establish production deployment approval. Follow the configured authority for external commitments.>
