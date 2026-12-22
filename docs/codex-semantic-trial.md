<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Isolated Semantic Retention Diagnostic

This fixture-specific experiment asks whether selected facts from the accepted host smoke conversation survive native compaction. It uses a read-only fork of the already completed compaction diagnostic and sends one explicit diagnostic turn. It never compacts again or resumes application work. User authorization and a resource bound are required; existing smoke and compaction allowances do not grant standing authority to launch more tests.

```sh
python3 scripts/validate_codex_semantics.py \
  --source /tmp/completed-host-trial \
  --compacted /tmp/accepted-compaction-trial \
  --target /tmp/fresh-semantic-trial \
  --seconds 60 --live --acknowledge-no-hard-quota-cap
```

The original report, its manifest hash, and the compaction handoff hash must match. The compaction run must have independent acceptance in its ledger. A fresh target records the allowance before native activity, and a separate ledger counts one coordinator recovery operation. Existing source budgets and acceptance are preserved. Existing target directories are rejected. Do not create a fresh target to retry an unsuccessful model turn.

The native connection, fork, and diagnostic answer share a deadline of at most 60 seconds. Account preflight/postflight and bounded server shutdown are separate overhead. The preflight requires observed ChatGPT authentication, unexpired reported quota windows, and more than 30% remaining in each reported window. Missing quota windows cannot be assumed healthy. Before/after observations include other projects and are neither an exact cost attribution nor a hard account-wide spending cap.

The host requests the observed source model/effort, approval policy `never`, and read-only sandbox. It checks the native response. The named semantic operation allows exactly one diagnostic answer on a fresh fork; direct work turns, another semantic request, subsequent compaction, and production continuation remain barred. Submission failure or timeout consumes the one-shot model-operation latch. Native approvals, disconnects, unexpected runtime changes, and errors fail closed. This follows the [official App Server fork and turn protocol](https://learn.chatgpt.com/docs/app-server), checked against the installed generated schema.

The question separates two kinds of evidence:

- **Retained conversation facts:** original manifest digest, requested profile, original report's runtime-confirmation status, and original compaction packet mode. The expected answers are held by the coordinator, not written into the new diagnostic workspace or supplied as handoff facts. Unknown answers must be reported as null. The original digest is a high-specificity anchor; the status fields are selected factual checks, not a universal test of semantic fidelity.
- **Durable handoff facts:** a supplied immutable handoff and digest, the source report hash, the checkpoint decision, and the distinction between accounting and occupied context. Echoing or understanding these supplied facts establishes handoff reconciliation only; it cannot establish conversation retention.

The host captures completed native agent messages and observed item types. Retention passes only with one valid JSON answer, exact expected facts, and only user-message/reasoning/agent-message items, with no observed automatic compaction. Tool use, unknown item types, multiple messages, duplicate JSON keys, numeric substitutes for Boolean decisions, or wrong facts prevent the relevant positive result. This is evidence from the observed native item stream, not a general security guarantee about all internal provider activity. The agent's own assertion that it remembers is insufficient.

`SEMANTIC_RESULT.json` retains the answer, separate scores, native usage, quota observations, source/handoff preservation, elapsed time, and cleanup status. `COUNTERS.json` retains the counted operation. Local session identifiers remain private by default. A completed experiment can contain a failed retention result; independent acceptance must distinguish experiment completion from a positive retention finding.

Even a positive retention result leaves `occupied_context_verified`, `reclaimed_space_verified`, and `production_continuation` false, with `next_action: CHECKPOINT`. Native accounting counters have not been established as current occupied-context measurements. This experiment supplies no invented pre/post occupancy samples and does not call the production compaction confirmation gate. Automatic continuation still requires a trustworthy current-context adapter, required recovered capacity, and production source/handoff reconciliation.
