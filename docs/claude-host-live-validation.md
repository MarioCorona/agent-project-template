<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Claude Stream Host Live Validation (Linux)

Two separately authorized Linux `host` attempts on 2026-11-11, both interrupted at their 60-second deadline. The first encountered a sandbox network blocker; the second performed real model/tool work and wrote a report outside the sandbox. Neither established successful host completion or an accepted handoff. Both used Linux kernel `6.12.101+deb13-amd64`, CPython 3.13.5, Claude Code 2.1.316, and claude.ai authentication.

## Attempt 1: Network-Blocked Sandbox

Toolkit revision: `f7a6229`.

## Authorization and Fixture

The user explicitly authorized one isolated Linux invocation, a 60-second run/progress limit, no retry, and CLI-reported usage without an account quota measurement. Preparation verified all 32 protected files and CLI availability without launching a model. The fresh fixture used the existing `validate_claude_exec.py` harness with `--transport host`, inherited runtime settings, and a single synthetic diagnostic report as evidence. No application work, commit, push, or recursive delegation was authorized inside the fixture.

## Observed Result

- One launch ended `INTERRUPTED`, reason `run_timeout`, in **60.084 seconds** including launcher cleanup. The provider reported `duration_ms: 59710`.
- The stream handshake and replayed assignment acknowledgment succeeded. The CLI reported model `claude-opus-5`, no effort value, the five requested built-in tools, no MCP servers, and permission mode `default` for the requested `manual` mode. Requested and observed permission modes remain distinct.
- Seven provider-internal `system/api_retry` events appeared, each with `error: unknown` and no HTTP status. No assistant/tool activity or rate-limit windows were observed. These internal retries were within the single CLI launch; the harness did not retry or extend the deadline. The evidence does not identify the underlying connection or service failure.
- At the deadline the stop-file path reached the bridge. Its POSIX interruption record confirms `signal_sent: true`, `result_received: true`, and `provider_confirmed: true`; the native terminal subtype was `error_during_execution`, with `is_error: true`. The final host turn status was `interrupted`.
- The bridge process was absent after cleanup (`child_process_alive: false`). All 32 protected files retained their hashes, with no unexpected files and no report produced.
- Counters retained one launch, one guardian call, and one recovery reservation. The original attempt marker is consumed; remaining numerical capacity grants no further execution authority.

## Verification and Limits

The coordinator inspected the captured terminal result, raw stream event types, retry fields, interruption summary, fixture inventory, and counters. There is no final evidence milestone to confirm or handoff to accept. Inference remains unverified, and no design approval is implied.

This run verifies the native handshake and cooperative POSIX interruption while the provider is retrying API requests. It supplies partial V2 evidence; interruption during productive inference/tool activity remains untested. V1 successful host completion remains pending. The widened line bound was not exercised by a large tool result. Windows interruption, compaction, occupied-context measurement, and automatic quota ingestion were not tested.

The interrupted host summary reports zero token counters and a zero CLI cost estimate; the launcher leaves usage and cost unknown. These observations do not establish zero account consumption or a verified billing total. No account quota window was observed.

Private evidence remains in `/tmp/agents-monitor-claude-host-20261111-linux`: the manifest, consumed attempt marker, preflight, raw `host-stream.jsonl`, launcher result, and SQLite ledger. Session identifiers and raw provider output are not published. Temporary storage is not a permanent evidence archive.

## Follow-Up Network Diagnosis

Read-only checks on 2026-11-11 identified an execution-environment network blocker without another model invocation:

- The sandbox exposes `CODEX_SANDBOX_NETWORK_DISABLED`. Both `api.anthropic.com` and `claude.ai` fail DNS resolution there with `Temporary failure in name resolution`; unauthenticated HTTPS probes fail at the same step.
- The identical public DNS/HTTPS checks outside the sandbox resolve both hosts. HTTPS returns 404 at the API root and 403 at the Claude web root. These responses establish DNS and HTTPS reachability only, not authenticated inference, account eligibility, or service health.
- The completed stderr log contains only the expected untrusted-workspace warning about fixture settings. Command-line write rules remain the intended authorization; there was no report write or permission denial to diagnose in this attempt.

The sandbox restriction is a confirmed blocker consistent with the unknown-status API retries. The stream itself does not expose the original low-level network exception, so authenticated API operation still needs verification. No trust setting, credential, model configuration, or permission boundary was changed.

The separately authorized second attempt below used a fresh fixture outside the network-disabled sandbox. The first fixture remains consumed and must not be rerun.


## Attempt 2: Productive Work, Deadline Interruption

Toolkit revision: `1366c97`. The user separately authorized a fresh fixture, execution outside the sandbox, one invocation limited to 60 seconds, no harness retry, and CLI-reported consumption. The command received the required sandbox execution approval before starting. No code, model setting, fixture task, or runtime limit was changed to obtain a different result.

### Observed Execution

- One launch ended `INTERRUPTED`, reason `run_timeout`, in **60.711 seconds** including cleanup. The native terminal reported `duration_ms: 59145`, `error_during_execution`, `is_error: true`, 14 turns, and `stop_reason: tool_use`.
- The handshake and replay acknowledgment succeeded with reported model `claude-opus-5`, effort unreported, the five requested tools, no MCP servers, and reported permission mode `default` for the requested `manual` mode.
- The raw stream contains ten `Read`, one `Glob`, and one `Write` tool call, zero API retry events, no permission denials, and no native compaction. It contains no shell tool invocation or delegation. Authenticated model/tool activity outside the sandbox establishes that the first attempt's network blocker was avoided.
- The report `docs/audits/EXEC-SMOKE.md` was present after interruption: 152 words, SHA-256 `2d54e5e6ffeffce5128558de9593e5d2b307a67bd63c25deb301d833f9f80157`. It includes all three required statements. Its self-assigned `PASS` and exec-oriented title do not override the actual host transport's interrupted status.
- The POSIX stop path sent SIGINT and received a native error result: `signal_sent`, `result_received`, and `provider_confirmed` are all true. The final host turn status is `interrupted`. This adds V2 evidence during real model/tool work to the first attempt's interruption during API retries.
- Independent post-run checks found no bridge process or owned process group. All 32 protected files retained their hashes; only the declared report appeared. There were no unexpected files. The largest retained stream line was 28,564 bytes, so this run did not exercise the widened limit above 64 KiB.
- The ledger retained one launch, one guardian call, and one recovery reservation for this fixture; no second launch was made. The consumed marker prevents reuse.

### Usage and Acceptance

The interrupted host summary retained 12 uncached input tokens, 26,746 cache-creation input tokens, 85,387 cache-read input tokens, and 3,722 output tokens, with CLI cost estimate USD 0.4032635. These are reported counters and an estimate, not a verified subscription bill. The top-level launcher usage and cost remain unknown for the interrupted execution. One rate-limit event reported the seven-day window at 4% used, status `allowed`; there is no before/after account measurement or exact usage attribution. The reported 1,000,000-token context window is capacity; occupied context remains null and unconfirmed.

The coordinator independently read the report and checked its word count, required statements, hash, raw stream, inventory, process cleanup, and counters. The launcher attached no final evidence milestone because the run was interrupted. No `confirm-progress` or `accept-completion` was issued; acceptance remains `UNVERIFIED`. A report existing on disk is not successful transport completion, an audit verdict, or design approval.

Private evidence remains in `/tmp/agents-monitor-claude-host-20261111-linux-02`. The unchanged raw result has SHA-256 `d41f8a7fbb395a738da7584b227404cf6752e1a78901df0094465e15eaacd9ee`. Session identifiers and provider transcripts are not published; temporary storage is not a permanent evidence archive.

Next action: review the smoke task and mandatory instruction-reading load offline before proposing another bounded completion trial. V1 successful host completion remains pending. Any new live invocation requires separate authorization and a fresh fixture; neither consumed fixture may be reused. No further invocation is authorized by this record.
