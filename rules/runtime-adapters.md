<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Codex and Claude Code Adapters

## Shared Instructions

The specialist roles have project-scoped adapter templates in `templates/.codex/agents/` and `templates/.claude/agents/`. Both providers refer to the same role bodies, copied from `agents/` to the initialized project's `docs/agents/`. The coordinating session is the parent, not an additional specialist adapter. `requirements-analyst` needs an interactive user channel; a bounded non-interactive child can prepare and queue its questions but cannot conduct the interview.

Adapters supply role discovery metadata and a shared entry instruction. They do not grant approval, enable recursive delegation, or override filesystem permissions. They do not install a CLI or establish account access.

## Project Setup

During runtime setup, determine which supported tools the project will use: Codex, Claude Code, or both. Save the selection and the runtime profile in `PROJECT_CONFIG.md`. Offer inheritance from the configured parent session or explicit per-role models and reasoning levels. Confirm user-owned budget or provider choices; use existing preferences when established.

After the shared project files exist, copy only the selected providers' adapter directories to the project root, preserving existing settings and definitions. Use `templates/CLAUDE.md` for Claude projects. Copy this guide to `docs/runtime-adapters.md` and the validator to `scripts/validate_adapters.py`. The bootstrap CLI performs these operations and can render confirmed per-role runtime settings.

### Codex

Copy the TOML files into `.codex/agents/`. Each defines `name`, `description`, and `developer_instructions`. Model and reasoning settings are omitted in the template so the host resolves them from its session or configured agent defaults. If selecting an explicit model, set supported `model` and `model_reasoning_effort` together and record the choice. Do not insert an `inherit` model identifier.

Do not overwrite `.codex/config.toml` or alter parent sandbox and approval settings. Custom role instructions express write boundaries but do not create isolated filesystem permissions. Use a fresh independent context for an audit.

### Claude Code

Copy the Markdown wrappers into `.claude/agents/`. Keep canonical role instructions in `docs/agents/`; do not duplicate the role bodies or rely on a symlink. Headers set `name`, `description`, tools, and `model: inherit`. Effort is omitted for session inheritance. Replace model and effort only with confirmed supported choices when the project selects an explicit profile.

The tool list excludes further delegation. Auditors, code-reviewer and the diagnostic-only mutation-tester can write their assigned reports but do not receive the Edit tool. Mutation-tester uses Bash for authorized baseline/mutation commands in declared disposable paths; its instruction and write scopes still forbid permanent source/test repair. This does not make Write or Bash a path-level permission boundary; assigned ownership still applies.

Restart the session when introducing its first agent directory if the host does not discover it dynamically. Check for conflicting user or organization definitions and inspect actual launch settings; a requested model is not proof of the model used.

## Validation

From this template repository, run:

```sh
python3 scripts/validate_adapters.py
python3 -m unittest discover -s test -v
```

For an initialized project, run the validator with `--project /path/to/project --providers codex claude`, selecting only the tools actually used. Omit `--providers` to check both; pass it without values for manual handoffs. It checks every required role per selected provider, TOML parsing, generated flat scalar frontmatter, shared references, and matching entry instructions when both providers are selected. It permits additional project role files. It is not a general YAML parser, account check, or host-discovery test.

The official Claude directory check is `claude plugin validate --strict --json .claude/agents`. Inspect the returned coverage and use a disposable malformed-file control before claiming it actually validated the agents. A success exit with an empty inventory is insufficient evidence.

Verify native role discovery and one bounded launch in the target environment before claiming operational validation. Use a harmless role task, inspect the loaded instructions and confirmed settings, and avoid allowing a smoke check to approve real designs or modify application files. Keep this separate from an end-to-end project workflow test.

## Current Validation Scope

The current static contract covers twenty required adapters across ten specialist roles and two providers. Counted CLI/App Server execution and native context reporting have later live validation records in the toolkit documentation. Those executions load role instructions explicitly; native named-role discovery and an end-to-end design-to-implementation workflow remain unverified. The dated record below describes the original adapter check and does not summarize subsequent launcher validation.

## Verification Record: 2026-10-18

- Documentation checked against official provider pages below.
- Installed CLI versions: Codex 0.162.1; Claude Code 2.1.296.
- Repository static checks: twelve adapters parse and share matching entry instructions; negative controls are covered by the validator tests.
- Codex native discovery: blocked locally because `codex debug prompt-input` fails with a read-only filesystem error before rendering a prompt. No model session was launched.
- Claude native validation: the installed directory validator reports an empty `contents` list and success even for a disposable malformed-agent control. This result does not confirm parsing or discovery. The repository's static checks are reported separately.
- Actual role execution, account access, and end-to-end design-to-implementation workflow: not run.

## Sources

- [Official Codex subagent documentation](https://learn.chatgpt.com/docs/agent-configuration/subagents): project TOML files, required fields, inherited settings, and parent permissions.
- [Official Claude Code subagent documentation](https://code.claude.com/docs/en/sub-agents): project Markdown definitions, frontmatter, model inheritance, discovery, and directory validation.
