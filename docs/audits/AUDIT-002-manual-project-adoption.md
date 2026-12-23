<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Independent Review: Manual Project Adoption

- Reviewer: `/root/code_reviewer`, context independent of author `/root`.
- Recorded: 2026-12-23T19:17:44.850755+00:00
- Base and proposed main/develop targets: `923383ad0cff68195090354de06d95752195f5bc` (locator; candidate identities are the exact staged file-byte fingerprints below).
- Branch: `feat/adopt-manual-projects`.
- Governing requirement: explicitly enroll existing manual projects for safe future update while preserving custom configuration, authority and project-owned content.
- Current verdict: **PASS** on the corrected exact file fingerprints and fixed integration targets below. ADOPT-001 is independently closed; no unresolved findings remain. Historical first-pass verdict was FAIL; its original finding and fingerprints remain as dated review history below.
- Fingerprint exclusions: this ignored report and the future versioned review/status-only report `docs/audits/AUDIT-002-manual-project-adoption.md`; no substantive candidate file is excluded.

## ADOPT-001 (medium, CLOSED; original finding retained)

Location: `scripts/project_update.py` adopted prerequisites and `docs/installation.md` adoption requirements.

The guide requires existing project instructions. With `PROJECT_CONFIG.md` answers containing `native_tools: []` and no AGENTS.md, `update(root, adopt=True)` nevertheless returns `adopted` and creates the schema2 record. Static adapter validation only checks AGENTS references when a provider is selected, so manual handoffs bypass this documented prerequisite. Independently reproduced in a disposable temporary directory, without application or actual consuming-project writes.

Owner: implementer/coordinator. Closure: enforce an existing readable project instruction file consistently before writes, or explicitly reconcile the documented manual-provider exception; add the regression and independently verify no project changes on a failed prerequisite. Preserve the full documented scope/authority protections.

## Per-file comments

| Path | Comment |
| --- | --- |
| `.gitea/README.md` | Generated private README exposes adopt/current stable release while retaining private host data only under the excluded directory. |
| `.gitea/installation.md` | Generated private view matches canonical adoption scope, enrollment semantics and versioned bootstrap. |
| `.gitea/public-export.json` | Adds only release/v1.5.0 to the explicit allowlist; destination/privacy policy and previously frozen refs remain unchanged. |
| `.github/README.md` | Generated public view matches canonical commands and resolves the adoption guide link. |
| `README.md` | Adds explicit adoption then normal update commands and links shared-only management boundaries. |
| `docs/installation-github.md` | Generated public view matches canonical documentation and stable release commands. |
| `docs/installation.md` | Documents schema2, preserved opaque keys, project-owned files, canonical baseline and recovery. Required project-instruction claim has ADOPT-001 mismatch for manual tools. |
| `docs/releases.md` | Records version1.5.0 adoption, scoped updates, preserved authority and compatibility boundaries without changing historical release notes. |
| `scripts/agents_monitor.py` | Routes explicit adopt/dry-run through normal update machinery; init remains separate and cannot rewrite schema2 records. |
| `scripts/initialize_project.py` | Extracts shared-only renderer while normal initializer retains all existing scaffold paths and content; provider settings remain confirmed rather than inferred. |
| `scripts/project_operations.py` | Recognizes schema2 adopted scope and ignores opaque keys for diagnostics, without claiming full configuration completeness or starting runtime. |
| `scripts/project_update.py` | Preserves original configuration bytes and custom shared files, records canonical baselines, validates planned references and publishes record last. Manual-provider instruction prerequisite needs ADOPT-001 repair. |
| `scripts/toolkit_version.py` | Human version/ref consistently select1.5.0; installer generation stays1, and schema2 fences old project clients. |
| `test/test_project_adoption.py` | Exercises installed CLI preservation, opaque settings, missing runtime, conflict recovery, future shared-only updates, schema discrimination and interrupted record-last enrollment; add manual-provider instruction regression for ADOPT-001. |

## First-pass independent checks and related consumers (historical)

- Read all staged code/test changes and canonical/public/private documentation deltas; checked normal initialization, project record admission, renderer, migration baseline, static validation, diagnostics and recoverable replacement consumers. Generated host views were independently checked against the canonical renderer.
- `python3 -m unittest discover -s test -p test_project_adoption.py -v`: exit0, thirteen tests PASS.
- Host-doc generation check, twenty-adapter contract check, authored licensing check and staged diff whitespace check: exit0. License check covered199 authored files before adding review metadata.
- Additional disposable schema controls reject schema3/adopted, schema2/initialized, schema1/adopted, boolean schema and schema2 without mode without any file changes.
- The ADOPT-001 empty-provider missing-AGENTS control currently reproduces the defect.
- Required full suite: coordinator running `python3 scripts/verify.py --filtered`; source summary observed526 tests PASS, filtered result pending. This is not yet a complete passing gate.
- Actual Rubiks adoption, native model/device/runtime execution and Git operations: NOT_RUN by reviewer.

## First-pass candidate content fingerprints (historical)

Instrument: Python hashlib.sha256 over complete staged file bytes obtained through `git show :PATH`, retaining all original newline bytes without normalization or stripping.

```json
{
  ".gitea/README.md": "8da41d7eb9a888ae269fc8e8cef7511096f53de1c48110b3bdf61f3c5834c822",
  ".gitea/installation.md": "b3ff1b98f0e07bd5e639ac8005161d8ba1d78d727a45d7a7b4e2b754eb50be56",
  ".gitea/public-export.json": "e21e5d3db98e06a3e91147fe1ab758221daa15149bdf322b0d9acf3938993ff2",
  ".github/README.md": "fda5f1988aa02ab7e69216ae417cef6a3e52d3b5f4642619d3c9d6d3f40f7409",
  "README.md": "fba77e9cb2b4337405d49e1fc0c2065272636c3c9b07131d6dd28ec1c2565678",
  "docs/installation-github.md": "94886e5b83294475170f4f76772e98367bb9b37365796f317da8b9545fd97c69",
  "docs/installation.md": "f4933c2e4a61824a381021b9a592509bdd98fd9bb32608cd8b1931eeaf904eb1",
  "docs/releases.md": "7d402fd02e7e94b1d44ea67c93315f81ee66961b24fa9ca76746d97d893c7648",
  "scripts/agents_monitor.py": "d3da4fed07fa61c60337fa4939c8293b6a7a8632084b974c82da9bd5e883da32",
  "scripts/initialize_project.py": "056175ba72cb6a583b513cc839faf1bf0b3a75f72baa51b13c1460d06c270541",
  "scripts/project_operations.py": "7bc43f0795f787dc29c5e1961351ca83c4f73222059c86c8af4cdabaade21b1c",
  "scripts/project_update.py": "253096646a3c4e0a1d0b304e5af12f3edd1d96da1ca9b91ef92f1d29c2e148a5",
  "scripts/toolkit_version.py": "e63e69ba11094914708d7aea7255c11174b3906922857d23c071af395bc5fd7d",
  "test/test_project_adoption.py": "a71a5d2cb7e2842686b89f1680d2b5e3cde5cf4539a1bc805326f579504d50c6"
}
```

## First-pass next action (historical; superseded by closure and final gate)

Repair ADOPT-001, rerun affected checks and return the exact staged candidate for independent closure. Final PASS also requires complete source/filtered verification and fresh candidate/target identities. Planned release/task integrations are not approved while this finding remains open.

## ADOPT-001 independent closure

The corrected adopted path explicitly requires existing readable AGENTS.md before staging/backup/file publication, including empty native_tools. The new installed-CLI test covers manual handoffs. Independently reran the focused suite: fourteen tests PASS (1.706s). Additional disposable controls confirmed no-write rejection for missing instructions during actual adoption, adoption dry-run and later adopted update; no actual consuming project was touched. The instruction requirement now agrees with canonical/generated documentation.

The earlier source gate passed526 tests but does not cover the later repair; use the final revised source/filtered gate before PASS.

## Corrected candidate fingerprints

Same whole-staged-byte SHA-256 instrument as the original table; both maps remain as review history.

```json
{
  ".gitea/README.md": "8da41d7eb9a888ae269fc8e8cef7511096f53de1c48110b3bdf61f3c5834c822",
  ".gitea/installation.md": "b3ff1b98f0e07bd5e639ac8005161d8ba1d78d727a45d7a7b4e2b754eb50be56",
  ".gitea/public-export.json": "e21e5d3db98e06a3e91147fe1ab758221daa15149bdf322b0d9acf3938993ff2",
  ".github/README.md": "fda5f1988aa02ab7e69216ae417cef6a3e52d3b5f4642619d3c9d6d3f40f7409",
  "README.md": "fba77e9cb2b4337405d49e1fc0c2065272636c3c9b07131d6dd28ec1c2565678",
  "docs/installation-github.md": "94886e5b83294475170f4f76772e98367bb9b37365796f317da8b9545fd97c69",
  "docs/installation.md": "f4933c2e4a61824a381021b9a592509bdd98fd9bb32608cd8b1931eeaf904eb1",
  "docs/releases.md": "7d402fd02e7e94b1d44ea67c93315f81ee66961b24fa9ca76746d97d893c7648",
  "scripts/agents_monitor.py": "d3da4fed07fa61c60337fa4939c8293b6a7a8632084b974c82da9bd5e883da32",
  "scripts/initialize_project.py": "056175ba72cb6a583b513cc839faf1bf0b3a75f72baa51b13c1460d06c270541",
  "scripts/project_operations.py": "7bc43f0795f787dc29c5e1961351ca83c4f73222059c86c8af4cdabaade21b1c",
  "scripts/project_update.py": "253096646a3c4e0a1d0b304e5af12f3edd1d96da1ca9b91ef92f1d29c2e148a5",
  "scripts/toolkit_version.py": "e63e69ba11094914708d7aea7255c11174b3906922857d23c071af395bc5fd7d",
  "test/test_project_adoption.py": "a71a5d2cb7e2842686b89f1680d2b5e3cde5cf4539a1bc805326f579504d50c6"
}
```

## Final Verification and Current Per-file Disposition

- Finalized: 2026-12-23T19:20:38.526253+00:00
- Coordinator observed `python3 scripts/verify.py --filtered` exit0; reviewer inspected the final result summary. Source527 tests PASS (64.416s); filtered public tree527 tests PASS (67.895s). Both host-doc checks, twenty-adapter checks and licensing checks pass (source199 authored files, filtered194 before this evidence-only report).
- Independent focused installed-CLI adoption suite: fourteen tests PASS (1.706s), including the repaired manual-provider instruction prerequisite. Independent no-write controls additionally cover actual adoption, dry-run and adopted-update missing-instruction cases.
- Independent unsupported-schema/mode controls rejected schema3/adopted, schema2/initialized, schema1/adopted, boolean schema and schema2 without mode without any file changes.
- Compared the baseline full initializer renderer with the extracted shared-renderer implementation using identical current canonical inputs across empty, Codex, Claude and both providers with inherit/explicit runtime profiles: all rendered paths and file bodies match. This checks the refactor's full-init preservation independently of the added adoption tests.
- Coordinator-supplied disposable rehearsal using the actual consuming configuration reports adoption preview, adoption and repeat update success with custom configuration and project-owned content preserved. This is rehearsal evidence, not actual target adoption; the reviewer performed no writes to the real consuming project.
- All current staged/working-tree bytes for the fourteen substantive candidate files match the corrected fingerprints above. No substantive edit after those checks was accepted.
- Current comments for `scripts/project_update.py`: ADOPT-001 is corrected before staging or writes, including native_tools=[]; canonical-baseline/custom-content preservation, record-last recovery, scoped future updates and unsupported-schema rejection were independently checked.
- Current comments for `test/test_project_adoption.py`: fourteen installed-CLI cases now include the missing-instruction no-write regression; future installed snapshot update, conflicts, schema scope, preserved configuration/authority and partial enrollment recovery are covered. Other per-file comments above remain applicable; the documentation prerequisite mismatch is now closed.

## Code and Documentation Correspondence

The explicit `adopt` command, shared-only renderer, schema2/mode admission, opaque
custom-key preservation, current canonical baseline and independent scoped update
are described consistently in canonical installation/README/release documentation
and the generated host views. Project-owned root instructions, bridges, designs,
application files, starter scripts and custom configuration are excluded from
the adopted renderer. Missing shared contracts may be created; existing custom
shared files are preserved and later simultaneous local/upstream changes need
reconciliation. Static validation inspects the exact proposed preserved result,
including project-owned reference files. Full schema1 initialization retains its
existing scaffold and strict configuration behavior.

No project authority is invented by adopting known provider/runtime settings.
Unknown project keys remain in the unchanged original configuration rather than
being executed or copied as approved settings. Diagnostic completeness remains
a full-project observation, not a claim that adoption approved any design or
enabled monitoring. Native providers, monitoring, device work, application tests
and actual consuming-project adoption remain outside this review's execution.

## Fixed Integration Stage Reviews

Each following stage was reviewed separately for the same exact corrected
candidate content. The coordinator must bind the final committed candidate to
these fingerprints, including only this explicitly excluded evidence metadata,
and recheck each exact target immediately before its Git operation.

| Stage | Reviewed target | Candidate/result | Verdict |
| --- | --- | --- | --- |
| Feature into develop | `923383ad0cff68195090354de06d95752195f5bc` | Corrected fingerprinted candidate plus excluded report metadata | PASS for conflict-free fast-forward |
| Create release/v1.5.0 from develop | The exact reviewed feature result | Same commit/tree, no release-only modifications | PASS for exact ref creation |
| Release into main | `923383ad0cff68195090354de06d95752195f5bc` | Same reviewed release content | PASS for conflict-free fast-forward |
| Release back into develop | Develop already at that same release result | Identical commit/tree | PASS for already-integrated/no-op result |

Main and develop were independently observed at the fixed baseline above during
final review. No stage permits unreviewed conflict resolution or changed target
content. Existing frozen release refs remain unchanged; the new release freezes
at first verified public publication. Public publication still requires the
exporter's exact-ref, functional validation and privacy gates.

## Current Next Action and Limits

The exact candidate is eligible for the reviewed integration sequence under
existing Git authority after final fingerprint/target checks. Stage this durable
report and apply normal static/export checks; the report itself is review/status
metadata, excluded together with the ignored copy from substantive fingerprints.
The reviewer checked its factual history, per-file coverage, counts and absence
of private host addresses. Later substantive changes, target advances or conflict
resolutions invalidate this PASS and require renewed independent review and
affected checks. This review grants no additional Git, model, design approval,
application-test or final user-acceptance authority, and it does not approve the
actual consuming-project adoption plan that will be reviewed separately.
