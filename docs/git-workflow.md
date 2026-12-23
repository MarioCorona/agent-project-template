<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Gitflow and Independent Change Review

Every change follows Gitflow and an independent `code-reviewer` review. This
includes code, tests, configuration, dependencies, agent instructions and
documentation-only changes. The coordinator owns Git operations under saved
project permissions. Neither initialization nor this guide creates branches,
changes saved policies, grants delegation, or installs server branch protection.

## Branch Lifecycle

| Branch | Starts from | Integrates into | Purpose |
| --- | --- | --- | --- |
| `main` | Existing production history | Release/hotfix targets only | Stable published work |
| `develop` | Confirmed stable baseline | Release branch | Reviewed development work |
| `feat/<scope>` or `fix/<scope>` | `develop` | `develop` | One bounded change |
| `release/vX.Y.Z` | `develop` | `main` and back into `develop` | Release preparation and corrections |
| `hotfix/<scope>` | `main` | `main` and back into `develop` | Urgent stable correction |

Documentation, tests and maintenance use task branches too. Conventional Commit
types remain independent of branch names. Do not work directly on `main` or
`develop`, silently rewrite shared history, or delete existing branches. Before
adopting Gitflow in an existing project, identify its stable/development branch
names and reconcile any conflicting saved branch policy with the user. A
missing branch or unresolved permission blocks the affected Git operation,
not authorized read-only preparation. Do not initialize Git solely for review.

For this toolkit, the public exporter still publishes only explicitly
allowlisted filtered refs. Private source branches never go directly to GitHub.
Published `release/vX.Y.Z` refs are frozen; back-merges and later fixes advance
development or a new release, never an already published release ref.

## Review and Repair Loop

1. Prepare one coherent candidate on its task branch. Record the intended
   integration target, governing requirements/designs and actual check results.
2. Assign `code-reviewer` in a context independent of the author. Give it the
   complete base-to-candidate diff, affected consumers, related documentation,
   required checks, allowed report paths and existing finding IDs. Review every
   changed file; report any coverage limit rather than silently skipping it.
3. The reviewer writes comments to a unique `docs/audits/AUDIT-NNN-<scope>.md`,
   or to an explicitly assigned local report when repository writes are not
   authorized. A pull/merge request review can supplement that durable report;
   posting remote comments requires authorization and is not automatic.
4. Route findings to the responsible code, test or document owner. Preserve the
   original comments, stable finding IDs, correction references and reviewer
   closure evidence. Return every correction to the independent reviewer.
5. Integrate only after the reviewer returns `PASS` with no unresolved findings
   or unreviewed files, code and documentation agree, and required checks pass.
   Optional suggestions must be explicitly identified and dispositioned; they
   cannot conceal an unresolved defect. Repeat until these conditions hold.
6. Recheck the candidate and target identities immediately before integration.
   Subsequent substantive edits, target advances and conflict resolutions need
   renewed review and affected checks. Review release and hotfix integrations,
   including the back-merge; do not assume an earlier task review covers them.

If delegation is forbidden or unavailable, retain `INCOMPLETE` and the concrete
blocker. Do not self-approve or integrate. Review does not replace configured
design authority, final user acceptance, mutation review when required, or
commit/push permission. Commits preserving unfinished work may remain on a task
branch under existing permission, but do not establish completed review.

## Required Review Record

Record the change/assignment ID, independent reviewer context, date, base,
candidate and intended target revisions, reviewed paths and governing document
revisions. Include uncommitted content through explicit file hashes or an
immutable snapshot: branch names and commit IDs alone do not identify dirty
files. Identify report/status-only metadata excluded from a content fingerprint.

Each finding records its ID, severity, file/location, relevant contract,
observable defect or contradiction, impact, correction owner and closure
criterion. Append the actual correction and independent verification. Record
checks with commands, results and limitations, then `PASS`, `FAIL`, or
`INCOMPLETE`. Even a clean review records what was checked and why there are no
findings; silence is not approval.

The reviewer maps behavior changes to relevant requirements, designs, README,
installation/run commands, CLI/API references, configuration, migration guides
and examples. Changed behavior requires corresponding documentation in the same
candidate. When no documentation update is needed, record a concrete rationale
and the documents checked. Correct implementation that violates an approved
contract; do not rewrite that contract merely to excuse the defect.

These are workflow gates enforced by the coordinator and reviewer instructions.
The toolkit does not authenticate reviewer attestations, automatically merge
branches, or configure host protections. Configure protected branches and
required PR/MR reviews separately when server enforcement is desired. Existing
feature-plan approval records alone do not satisfy this independent review gate.
