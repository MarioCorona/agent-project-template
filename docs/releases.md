<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Releases and Compatibility

`scripts/toolkit_version.py` owns the human version. Installation results, new project records and `agents-monitor --version` expose:

| Field | Meaning |
| --- | --- |
| `version` | Semantic release version |
| `compatibility_version` | Configuration/CLI compatibility generation |
| `content_sha256` | Exact immutable payload identity |
| `source_revision` | Source commit when available |

The initial named release is `1.0.0`, compatibility generation `1`. Older records remain supported through their hashes. Human versions never relax snapshot verification or silently migrate pins. Documentation-only changes still change hashes without necessarily changing compatibility generation.

Stable commands select `release/v1.5.0`. The exporter publishes allowlisted branches only, so releases use versioned branches rather than unreviewed tags. Create each branch from its tested release commit and explicitly allowlist it in the private publication policy. Candidate branches may advance in the private upstream while validation is pending. Freeze each release ref at its first verified public publication, then protect it against updates/force-pushes on both hosts. Create a new release branch for subsequent versions. Host protection requires administrator configuration; this repository does not automatically establish it.

Use `python3 scripts/install.py --print-command --ref main` explicitly for development snapshots. They retain their base human version plus a distinct content hash and are not interchangeable with stable artifacts.

Before releasing, run `python3 scripts/verify.py --filtered`, commit, prepare the filtered export and run `--prepared PATH --validate` before `--publish`. Validation checks every exact exported branch tip. Missing, failed or stale validation blocks publication. See [publication](repository-mirroring.md).

## 1.5.0

- Add explicit adopt enrollment for manually imported shared tooling. Preserve all project configuration bytes, opaque policy keys and existing files.
- Scope adopted updates to shared contracts, guides, validator, license and selected provider adapters; preserve project instructions, designs and application files.
- Use project-record schema 2 for adopted scope so older clients reject it safely. Fully initialized schema 1 projects and installer compatibility generation 1 remain supported.
- Report actual missing runtime settings, validate preserved adapters before writes and retain normal backups, conflict detection and record-last recovery.

## 1.4.0

- Retain the guardian completion-reconciliation correction already integrated in development.

- Add Gitflow with independent code-reviewer comments and a repair loop before every integration.
- Check code/documentation correspondence, exact candidate/target identities and current verification evidence; incomplete review blocks integration.
- Install twenty adapters across ten roles, with bounded reviewer write ownership and explicit guardian review routing.
- Preserve existing project policies, runtime settings and pins; migration remains explicit and host protections remain administrator-managed.

## 1.3.1

- Verify watcher liveness with held owner locks and fresh heartbeats, avoiding recycled or invisible PID assumptions across isolated execution hosts.
- Retain legacy worker observation and add token-specific ownership for new workers; status probes never create or write lock files.
- Classify bounded provider startup failures without exposing raw stderr or credentials; surface saved poll errors and exit 2 for failed/unobserved quota refresh.
- Document persistent-host execution and independently verify recovery without resetting counters, checkpoints, pins or Git authority.

## 1.3.0

- Add feature implementation plans with explicit task dependencies, affected paths, observable criteria and declared checks.
- Record independent scope/requirements/design/implementation reviews, observed check artifacts and separate user delivery acceptance without running imported commands or models.
- Bind reviews to the plan, feature inputs and governing revisions; detect stale scoped source or evidence, require explicit plan revision and preserve history/recovery originals.
- Track blockers, dependency reopening and verification; resume the next authorized step from installed and portable Codex/Claude starters without changing project preferences or pins.
- Preserve legacy intake schema 1 until explicit plan creation upgrades that feature document to schema 2. Installer compatibility generation remains 1.

## 1.2.1

- Accept CRLF managed feature blocks after Windows editor saves, preserving notes outside the block.
- Normalize Git discovery line endings and keep fixture byte assertions independent of platform newline translation.
- Write generated module fixtures in UTF-8 so language validation code is independent of the Windows ANSI code page.
- Add an explicit CRLF resume regression. Preserve the already published 1.2.0 ref; compatibility generation remains 1.

## 1.2.0

- Add `feature` for existing codebases with or without toolkit initialization: bounded static survey, progressive choices and a persistent draft handoff.
- Preserve source, instructions, preferences, project pins and notes; support partial answer patches, multiple feature IDs, dry runs and explicit survey refresh.
- Resume the active feature preparation step from installed and updated portable Codex/Claude starters, without granting implementation or runtime authority.
- Document the schema, operational limits, approval boundaries and recovery; test local repositories, linked worktrees, concurrent edits and simulated provider startup without model calls.

## 1.1.0

- Add `check-updates` and `self-update` using numeric stable-release discovery on configured Git sources.
- Preserve language and notification preferences, custom installation paths, retained snapshots and project pins; verify downloaded refs and declarations before activation.
- Add explicit opt-in daily startup notices with cached results, bounded background checks and offline backoff.
- Keep project migration explicit through `update`; add local-remote and simulated-startup regressions without model calls.

## 1.0.3

- Bound retries for transient Windows sharing violations when publishing owned compaction requests, stop requests and watcher heartbeats; user-file recovery remains separate.
- Wait for the simulated compaction host's readiness before starting its client, include terminal diagnostics in cycle assertions and give local Git fixture setup a 60-second deadline.
- Exercise contention recovery, expiry, cancellation and permanent errors without model calls. Runtime/model budgets are unchanged.

## 1.0.2

- Keep Claude quota-observation sequences strictly increasing within each owned stream even when the wall clock repeats or moves backwards.
- Make the rate-limit stream regression deterministic by simulating repeated and decreasing clock readings. Windows Python 3.11 exposed the original collision; Windows 3.13/3.14 and all Linux jobs passed 1.0.1.
- Preserve both previous published release refs; compatibility generation remains 1.

## 1.0.1

- Verify historical release metadata against the inspected snapshot, preserving legacy migrations across human versions.
- Normalize tracked text to LF across checkout platforms while retaining CRLF for batch files.
- Fix Windows writer-lock contention and run simulated Python hosts through the interpreter.
- Use cooperative owned-run interruption for recovery fixtures on hosts without an attached console.
- Compare Git ignore paths through its NUL-delimited protocol and avoid testing an identical public copy twice.
- The initial Windows matrix exposed these issues in 1.0.0; the remaining Windows 3.11 clock-resolution issue is corrected in 1.0.2.

## 1.0.0

- Retain actual displaced files, reject concurrent-save overwrites and provide explicit restoration.
- Isolate user data in tests and add Windows/Linux CI for Python 3.11, 3.13 and 3.14.
- Add read-only diagnostics and an opt-in owned watcher with heartbeat and cooperative stop.
- Bind mandatory functional validation to exported refs and reconcile interrupted push receipts.
- Add release/compatibility identity and portable preferences excluding authority and bindings.
- Share the configuration parser and separate onboarding, operations and capability evidence.

Unchanged historical public branch tips may predate a static checker. Their full test suites and available static checks are still mandatory; unavailable historical checks are explicitly recorded as `unchanged_legacy_unavailable`. A new or changed tip missing any mandatory checker is rejected. This exception cannot excuse removed checks in a new release.
