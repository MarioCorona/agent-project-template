<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Mutation-Testing Review

The mutation-tester specialist diagnoses test effectiveness independently of the implementer and tester. Its canonical instructions are in agents/mutation-tester.md; consuming projects receive them at docs/agents/mutation-tester.md. Provider wrappers inherit their host settings.

## Place in the Workflow

Use this sequence for completed changes: approved contract, implementation, ordinary tests passing, mutation review, tester-owned improvements, independent re-verification, coordinator acceptance. Implementation and ordinary test development may proceed in parallel under their existing ownership rules; mutation review waits for a stable, passing baseline.

Mutation review is required for project-identified critical logic and available on coordinator request elsewhere. The assignment declares critical scope, exclusions, execution budget and acceptance policy. Do not make a full-project mutation run a prerequisite to every coherent commit. A consuming project that has not identified critical scope must resolve that policy before claiming the critical-code gate satisfied.

The agent owns reports and isolated temporary mutations, not permanent source or test edits. A surviving mutant is analyzed against the approved contract: substantiated contract-breaking survivors require correction; justified equivalence, suspected gaps, tool errors and incomplete runs remain distinct. No universal mutation percentage substitutes for that analysis. The canonical role defines evidence, verdicts and re-verification.

## Toolkit Integration and Existing Projects

Newly initialized projects receive the shared role and both selected providers' wrappers. Static adapter validation expects the role to be installed; this does not enable a mutation campaign or prove native discovery.

The controller accepts mutation-tester in a review reservation. Runtime routing requires a review-eligible profile even if an assignment calls the category work. Add an explicit mutation-tester route to a project's authorized routing policy before planning this role. Existing policies without that optional route remain valid for their existing specialists, but cannot launch the new role.

If a project enables compaction, it must also explicitly supply the mutation-tester occupied-context threshold before using this role. Existing compaction policies that omit the optional role remain valid for the other roles. The illustrative policies include an inherited route and a specialist threshold; they are not project authorization.

Explicit per-role installation settings require a model/effort pair for the newly installed role. An older saved explicit configuration remains preserved but incomplete for reapplying the expanded adapter set until that pair is supplied. Do not fill it silently or overwrite existing preferences. Normal initializer reconciliation preserves differing existing files; review updates before applying them to a consuming project.

## Suggested Project Profiles

These recommendations were agreed in the defining discussion on 2026-12-20. They are project-level starting points, not toolkit defaults, proven rankings, account-access evidence or automatic escalation permission.

| Provider | Normal diagnosis | Difficult-case profile |
| --- | --- | --- |
| Codex | GPT-6.2 Sol, high effort | GPT-6.3 Astra, high effort |
| Claude Code | Sonnet 5.5, high effort | Opus 5.5, high effort |

A proposed initial project choice is Codex GPT-6.2 Sol at high effort, with an independent Claude second opinion for a justified disagreement. A switch to a stronger profile or xhigh effort needs the project's configured authority and bounded routing transition. Verify model IDs, supported effort, account access and actual observed settings before a real launch; the same effort label does not establish equal resource use between models.

Keep reusable adapters inherited. A consuming project may pin confirmed model/effort pairs in its own runtime_settings or guardian_routing. Calibrate on representative review tasks before standardizing a profile, and keep mutation-engine execution separate from semantic model analysis.

Model references consulted for the recommendation: [OpenAI model selection](https://learn.chatgpt.com/docs/models) and [Claude Code model and effort configuration](https://code.claude.com/docs/en/model-config). Later availability changes require rechecking these sources, not silently relabeling a saved profile.

## Validation Limits

Toolkit tests exercise role discovery metadata, initializer output, routing/eligibility, compaction compatibility and fake-process launch/acceptance. They make no paid model calls and do not establish real provider discovery, a successful mutation campaign, mutation-engine availability or effectiveness on an application.

### Repository verification for this change

- PASS: python3 scripts/validate_adapters.py; shared role references and matching inherited provider wrappers validated.
- PASS: python3 -m unittest discover -s test -p test_mutation_tester.py -v; focused role, migration, routing, eligibility, compaction and fake-launch checks completed.
- PASS: python3 -m unittest discover -s test -v; complete toolkit regression suite completed.
- PASS: git diff --check.
- NOT_RUN: authenticated provider execution, native named-agent discovery and a real application mutation campaign. No model account, dependency or paid runtime was activated.
