<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Isolated Native Compaction Diagnostic

This diagnostic validates a native compaction event on a read-only fork of the completed App Server smoke conversation. It does not start another agent work turn, generate filler context, resume the accepted smoke assignment, or grant production continuation. The source report and its acceptance remain separate evidence.

Only run the live path within the user's current resource authority. The existing smoke allowance does not authorize repeating that smoke test. The coordinator retains the agreed bounds for this diagnostic: one explicit native compaction request, at most 60 seconds for connection/fork/compaction, bounded shutdown, before/after quota reads, and no host retry. Account observations are not a hard spending cap.

```sh
python3 scripts/validate_codex_compaction.py \
  --source /tmp/completed-host-trial \
  --target /tmp/fresh-compaction-trial \
  --seconds 60 --live --acknowledge-no-hard-quota-cap
```

The source must be a completed App Server fixture with an independently accepted report and an unchanged captured report hash. The target must be fresh, outside the toolkit and source directory. A durable marker consumes the attempt before native activity; an existing target is rejected rather than reused to reset the allowance.

The harness saves an English handoff with decisions, source revisions/hashes, unresolved context questions, and a concrete next action. A dedicated diagnostic ledger counts one coordinator recovery operation. It does not alter or reset the source work item's launch/guardian counters. This diagnostic register is not a new guardian assignment and does not override the guardian's fresh-incident policy.

The client requests `thread/fork` at the exact completed source turn, with `excludeTurns: true`, the source's observed model/effort, approval policy `never`, and a read-only sandbox. It checks the returned workspace, native policy, model, and distinct fork ID. The compaction-only operation cannot replace the fork with a new work thread, call `turn/start`, enter the production compaction/continuation method, or send a second compaction request. A separately authorized [semantic diagnostic](codex-semantic-trial.md) can instead submit exactly one diagnostic answer on a fresh read-only fork; it cannot compact or authorize production work. See the [official App Server reference](https://learn.chatgpt.com/docs/app-server) for fork and compact lifecycles; the implementation follows the generated local protocol schema.

The diagnostic sends `thread/compact/start` once and requires both the observed `contextCompaction` item start/completion and a completed native compaction turn before the common deadline. An acknowledgment alone, disconnection, rejection, timeout, or policy mismatch fails the diagnostic. On failure, interruption is attempted only for the exact known owned turn, followed by bounded owned-server cleanup. Remote cancellation cannot be guaranteed.

`COMPACTION_RESULT.json` records the native observation, account snapshots, runtime accounting when reported, elapsed time, handoff/source file checks, and error/unknown status. `COUNTERS.json` retains the counted operation. Private native/session evidence stays in the temporary diagnostic workspace and is not published by default.

Even a successful native event leaves these fields false:

- `occupied_context_verified`: no reliable occupied-context measurement has been established.
- `reclaimed_space_verified`: accounting totals are not proof of percentage points reclaimed.
- `semantic_revalidation`: unchanged files do not prove the model retained the meaning of the conversation.

The next action remains `CHECKPOINT`. The result cannot authorize automatic continuation or approve a design. Native lifecycle success, durable handoff preservation, actual context recovery, and semantic rereading are independent validation steps. This test intentionally performs no extra model turn to obtain a semantic acknowledgment.

One [authenticated native diagnostic](codex-compaction-live-validation.md) completed in 27.331 seconds. It verified the native lifecycle and unchanged durable handoff, while retaining checkpoint for unverified context recovery and semantic continuation.

A subsequent [semantic retention experiment](codex-semantic-live-validation.md) verified selected original facts and reconciled the handoff without observed retrieval. Occupied context and recovered space remain unverified, so production continuation remains blocked.
