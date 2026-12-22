<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Reference Adaptation Notes

## Scope

The existing `paskahousu` project supplied a reference for shared agent instructions, six specialist roles, runtime adapters, an LLD template, and a testing guide. It was read as reference material and was not modified. This note records a maintenance assessment, not an independent audit PASS or a runtime compatibility certification.

## Retained Practices

- Separate design authoring, independent auditing, and recorded approval.
- Give each role bounded write ownership and an explicit handoff.
- Treat approved contracts as the source of expected behavior.
- Preserve finding IDs and verify correction effects on dependent contracts.
- Identify exact reviewed revisions and report incomplete coverage honestly.
- Keep requested runtime settings distinct from confirmed execution settings.
- Distinguish product failures, harness defects, and environment blockers.

## Corrected or Generalized

- The reference LLD template reserved approval to the user while its shared policy allowed delegated approval. Reusable instructions consistently use the consuming project's independently configured HLD and LLD authorities.
- Dated standing permissions, active branches, game decisions, device targets, package commands, and fixed ports do not transfer to another project.
- Directory names use lowercase. Document identifiers and file prefixes remain stable.
- Document identifiers do not impose dependency order. Dependencies are explicit and checked for valid ownership and interface boundaries.
- Domain rules are optional. Requirements have a clear normative owner; a requirement may span several modules with explicitly divided responsibilities.
- Review scope includes the relevant dependency closure and affected consumers. Unread or unavailable dependencies are reported rather than implicitly counted as covered.
- Audit results include INCOMPLETE; missing tools or quota limits cannot become PASS or fabricated design defects.
- Shared manifests and lockfiles have one scheduled writer. Generated tracked changes remain subject to write ownership.
- Test commands, manual acceptance, and delivery gates come from the initialized project's configuration and actual toolchain.

## Runtime Adapters

The reference's provider-specific adapters and model assignments were inspected but were not copied as validated registrations. This repository now supplies separate Codex and Claude Code adapter templates using the shared role bodies and inherited session settings. Their formats were checked against official provider documentation. Static checks do not establish native discovery, account access, or actual role execution; see the [runtime verification record](../rules/runtime-adapters.md) for observed limits.
