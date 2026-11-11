# Claude Stream Host Live Validation (Linux)

Date: 2026-11-11. Toolkit revision: `f7a6229`. Linux kernel `6.12.101+deb13-amd64`, CPython 3.13.5, Claude Code 2.1.316, authenticated through claude.ai. This records one interrupted `host` attempt, not successful inference or an accepted handoff.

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

Next action: use a fresh fixture and separately authorize one live attempt outside the network-disabled sandbox, preserving the 60-second bound and no-retry policy. Any sandbox execution approval is separate from model-usage authorization. Do not rerun the consumed fixture.
