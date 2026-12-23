<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Bounded Context Compaction

This optional policy preserves working state before context pressure interrupts a role. Percentages measure occupied conversation context, independently of account quota. Configuration does not compact the current chat or install a host hook.

## Initial Policy

| Role | Request compaction at occupied context |
| --- | --- |
| Coordinator | 70% |
| Design, review, implementation, and testing specialists | 75% |
| Guardian | Fresh bounded context per incident |

At 80% occupied context, checkpoint takes priority. The host protocol permits at most two compaction requests per context; each must reclaim at least ten percentage points of total capacity and return below the role threshold. These are configurable initial guardrails, not measured savings or benchmark results. Quota gates always take priority; compaction itself may consume allowance.

Save the complete [policy example](../examples/guardian/compaction-policy.json) as the optional `guardian_compaction` answer in `PROJECT_CONFIG.md`, then explicitly activate it:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project configure-compaction --from-project
```

Alternatively use `--input /path/to/policy.json`. Saved preferences alone do not alter running processes. Initialization validates this preference but starts no service. Changing policy while a context is tracked requires checkpoint and reconciliation rather than resetting its allowance.

## Native Launch Requests

Provide the actual model context capacity, confirmed by the host. Never invent a capacity or enlarge `model_context_window` to create apparent room. Only when the actual capacity is 200000 tokens, for example:

```sh
python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project plan-compaction --role coordinator --provider codex --context-window-tokens 200000
```

Existing project policies may omit the optional mutation-tester threshold and continue serving their existing roles. Configure that threshold explicitly before requesting native compaction or a context observation for mutation-tester; no threshold is inferred for a saved project. The illustrative policy includes it for newly configured examples.

This exports requested settings without launching or modifying the coordinator's existing conversation. Specialist `launch` accepts `--context-window-tokens` and `--compaction-handoff` in addition to its existing required arguments. The handoff must exist before launch and match the reserved role, run, target revision, and dependency revisions.

For Codex, the launcher requests `model_auto_compact_token_limit` and an explicit `total` scope using per-command configuration. See the [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference). For Claude Code it requests a task-scoped `--autocompact` token threshold; the supported range is 100000–1000000 tokens. Unsupported thresholds fail instead of being rounded; a conflicting `CLAUDE_CODE_AUTO_COMPACT_WINDOW` also fails before launch. See [Claude Code model configuration](https://code.claude.com/docs/en/model-config).

A requested native setting does not prove compaction occurred, was timely, or preserved meaning. Native automatic compaction alone cannot enforce this toolkit's safe-point rule or two-request allowance. Those controls require the cooperating host protocol below. The launcher records native confirmation as unknown and does not infer it from cumulative token totals. Existing runtime and progress deadlines remain active when native events are unavailable. Guardian launches remain fresh per reserved incident; the toolkit does not disable the provider's own default compaction behavior.

## Cooperating Host Protocol

The host supplies genuine current context measurements and performs compaction itself. These commands do not invoke a model or a native `/compact` action.

1. At meaningful work boundaries, maintain a small JSON [handoff](../examples/guardian/compaction-handoff.json) with prose in the selected documentation language and unchanged machine keys: task, decisions, exact governing revisions, unresolved findings, evidence hashes, and next action. `governing_revisions.target` must match the assignment; each assigned dependency uses `dependency:<name>`. Coordinator handoffs use `run_id: null`. Limits are 16 KiB, eight evidence references, and workspace-relative paths without symlinks.
2. Submit a monotonically increasing observation sequence. Declare `--safe-point` only after writes and tool operations have settled. For a reserved specialist with an actual 200000-token capacity:

   ```sh
   python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project request-compaction --context-session context-1 --role lld-auditor --run example-run-1 --sequence 1 --used-tokens 150000 --context-window-tokens 200000 --safe-point --handoff docs/handoff.json
   ```

3. Honor the returned action. `SAVE_HANDOFF` and `WAIT_FOR_SAFE_POINT` require preparation; `COMPACT` contains a unique pending request ID. Only then may the host perform compaction within existing authority. Pending requests cannot create another attempt; duplicate observations are ignored.
4. After compaction, reread governing clauses and unresolved findings, verify the recorded sources, and obtain a new actual context measurement. Confirm with the returned request ID:

   ```sh
   python3 /path/to/toolkit/scripts/guardian.py --workspace /path/to/project confirm-compaction --context-session context-1 --request REQUEST_ID --sequence 2 --used-tokens 100000 --revalidated
   ```

`--revalidated` is a trusted host assertion of rereading and semantic reconciliation. The controller additionally rechecks recorded file hashes; hashes cannot establish semantic correctness. Changed evidence, ineffective compaction, missing revalidation, exhaustion of the request allowance, or 80% occupancy returns `CHECKPOINT`. Preserve the handoff while confirmation is pending; revise it only after confirmation. No heartbeat or model turn is needed solely for compaction monitoring.

## Checkpoint and Continuation

A blocked specialist is interrupted by its launcher. Any blocked compaction context gates new admission and stops locally supervised work even without account monitoring, allowing a consistent project checkpoint. Automatic recovery-file and Git preservation still requires a configured [monitor](guardian-monitor.md) and current `save-work` record. Without that binding, the host must stop writers and explicitly invoke `checkpoint` under its existing authority; a returned action alone does not save files or push.

Use `inspect-compaction --context-session ID` to inspect durable state. After reconciling incomplete work, `retire-compaction --context-session ID --reconciled` retires the old context without deleting attempts. A specialist's original run must first be terminal. A coordinator requires a fresh healthy context observation from a different session, with more than 25% remaining capacity. Reconcile any monitor gates through their normal resume commands as well. Retired contexts cannot resume; renaming a specialist context cannot reset its assignment allowance.

Compaction does not reset launch/review budgets, establish progress, resolve findings, or approve a design. Preserve independent author and auditor contexts. The original controller tests use synthetic measurements and fake CLI children. A later [native compaction diagnostic](codex-compaction-live-validation.md) verified one real lifecycle and preserved handoff; it did not establish measured space recovery or production continuation. No savings benchmark is claimed.

The optional [Codex host adapter](codex-host-adapter.md) implements native event handling and an explicit in-process compaction operation. Its default CLI bridge requests checkpoint after automatic native compaction; accounting events alone do not establish occupied context. The optional [automatic host cycle](codex-automatic-compaction.md) connects trusted boundary measurements, durable handoffs, explicit compaction, semantic revalidation and bounded same-thread continuation through the launcher. The complete cycle has simulated-host coverage. The optional [versioned native source](codex-native-context.md), selected with `--context-source codex-native`, has one [live reporting validation](codex-native-context-live-validation.md); independent full-context measurement and real compaction/continuation remain unverified.

When reliable occupancy telemetry is unavailable, projects that explicitly permit optional context telemetry can use [bounded fresh-context recovery](guardian-context-recovery.md) for interrupted Codex specialists. This alternative preserves checkpoint evidence and counters; it does not confirm compaction effectiveness or change strict telemetry preferences.

The same preservation rule applies to `code-reviewer`: legacy policies may omit its threshold, but an explicit threshold is required before its context/compaction operations. The example includes 75%; saved projects never acquire it implicitly.
