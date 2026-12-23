<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A template repository, not an application. It ships (1) reusable agent role instructions and adapter templates for Codex and Claude Code, (2) a project initializer that stamps those templates into a *consuming* project, and (3) the "guardian" — a Python (stdlib-only, 3.11+) local supervision layer that routes, launches, monitors, checkpoints, and recovers model-driven specialist runs. `AGENTS.md` (repo root) is the authoritative maintenance policy for this repo; read it first. Key rules from it: communicate with the user in Spanish by default, write all docs in English, use lowercase directory names, commit and push are pre-authorized, and never copy the root `AGENTS.md` into generated output (`templates/AGENTS.md` is the consuming-project version).

## Commands

Run everything from the repo root (tests import `src.guardian` and `scripts.*` as packages, so `python -m unittest test.test_x` from elsewhere or by dotted name of a file fails to import).

```sh
python3 scripts/validate_adapters.py              # static check of agents/ vs templates/.claude + .codex adapters
python3 -m unittest discover -s test -v           # full suite (fake executables; no model calls)
python3 -m unittest discover -s test -p "test_guardian_routing.py" -v   # one file
python3 -m unittest discover -s test -p "test_guardian_routing.py" -k <name> -v   # one test

python3 scripts/initialize_project.py inspect|configure|apply --target <dir> [--dry-run]
python3 scripts/guardian.py --help                # guardian CLI (many subcommands)
```

**Platforms:** the guardian runs on Linux and Windows with native Python. Everything OS-specific (process-tree stop, pipe reading, file lock, boot-scoped clock, console interrupt, executable resolution) lives in `src/guardian/compat.py` — add platform branches there, never inline `os.name` checks in the supervision modules. Tests write fake CLIs through `test/fakes.py` (`fake_executable`, `process_alive`, `requires_symlinks`), which also pins `GIT_CONFIG_GLOBAL`/`GIT_CONFIG_NOSYSTEM` so a developer's global gitignore cannot break checkpoint commits. Symlink tests skip when the host cannot create symlinks.

`scripts/validate_codex_*.py`, `scripts/validate_claude_exec.py --live`, and `guardian.py launch`/`probe-codex-host` invoke real Codex/Claude and can spend paid model quota; do not run them casually. Their `--prepare` modes and the automated tests use fake executables instead.

## Architecture

**Content layers (mostly Markdown/TOML):**
- `agents/` — provider-neutral contract (`README.md`) plus specialist role files (requirements-analyst, requirements-auditor, hld-architect, hld-auditor, lld-architect, lld-auditor, implementer, tester, mutation-tester) and `guardian.md`/`runtime-policy.md`. Roles must stay independent of provider launch settings and consuming-project tech choices.
- `templates/` — files copied into consuming projects, including per-runtime adapters (`.claude/agents/*.md`, `.codex/agents/*.toml`) and optional `templates/guardian/` adapters. `validate_adapters.py` enforces that adapters match `agents/`; changing a role usually means updating the role file, both adapters, and re-running it.
- `rules/` — workflow rules (documentation/HLD/LLD/ADR/audit conventions, initialization flow, bootstrap CLI, runtime adapters). Normative contracts have a single owning location; cite rather than duplicate.
- `docs/` — guardian user guides plus `docs/design/` proposals, and `*-live-validation.md` records of real-runtime trials. Docs deliberately distinguish confirmed facts from unverified claims (e.g. successful Claude host completion and native named-agent discovery remain unverified; Claude exec has an accepted Windows validation) — preserve that honesty when editing.
- `examples/` — illustrative only (policies, answers); not defaults or authorization.

**Initializer (`scripts/initialize_project.py`):** agent asks questions, CLI persists confirmed answers in the selected documentation language into the consuming project's `PROJECT_CONFIG.md`, then `apply` generates files without overwriting differing existing ones (reported for reconciliation). Idempotent.

**Guardian (`src/guardian/`, CLI `scripts/guardian.py`):** layered, each module building on the previous:
- `controller.py` — SQLite-backed task/assignment/handoff state; process success never auto-accepts work, coordinator must confirm evidence and accept criteria.
- `routing.py` — authorized runtime planner: project profiles, per-task selection, bounded escalation, atomic reservations producing immutable plans.
- `launcher.py` — foreground process supervisor executing a *reserved* plan (heartbeats, timeouts, cancellation, token-usage capture, evidence hashing). `launch` spends real model budget.
- `quota.py`, `quota_reader.py`, `monitor.py`, `checkpoint.py` — opt-in quota/context monitoring, admission gates, resumable state (`docs/operations/guardian/RESUME.md` in consuming projects), and authorized commit/push preservation.
- `compaction.py`, `recovery.py` — opt-in context compaction and bounded fresh-context recovery (one counted recovery, work budgets unchanged).
- `codex_host.py`, `preflight.py` — optional Codex App Server adapter (native thread/turn events, bounded interruption).
- `claude_host.py` — optional Claude stream host (documented `stream-json` events only, SIGINT turn interruption, rate-limit normalization). `launcher.py` `--transport host` dispatches to `scripts/codex_host.py` or `scripts/claude_host.py` by provider; both bridges share the stop-file protocol and `guardian.host`/`guardian.checkpoint` event lines.

Tests in `test/` mirror these modules; `test_guardian_lifecycle.py` ties them together with fake models and real local Git remotes.

## Conventions

- Commits: follow the Commitizen/Conventional Commits policy in `AGENTS.md`. Use an English `type(scope): imperative summary` header of at most 72 characters, a blank line, and an explanatory body for substantive changes with prose wrapped at 72 columns. Use a standard type (`chore(license)` for licensing), preserve technical identifiers, and never invent validation results. Keep commits focused and include relevant documentation and validation updates.
- Follow the commit attribution policy in `AGENTS.md`: never append AI model, tool or provider coauthors (including Claude, Anthropic, OpenAI or ChatGPT); retain legitimate human coauthors. Product names may still describe the technical change.
- When touching guardian behavior, update the matching `docs/guardian-*.md` and the README paragraph; the README is the index of what is implemented vs. unverified.
- Do not initialize this repo as a consuming project or assume a watchdog is running because the operational-recovery instructions exist; if `docs/operations/guardian/RESUME.md` is present, reconcile it before resuming.

## Operations and Releases

`scripts/project_configuration.py` owns the managed JSON envelope shared by the initializer and portable starter. `scripts/file_transactions.py` coordinates toolkit writers and retains displaced inodes before no-clobber publication. Recovery originals are intentionally retained, including late external-editor writes. See `docs/project-operations.md`.

`agents-monitor doctor/status` inspect configuration without creating a controller. `supervision start/status/stop` own an opt-in watcher; its process identity and heartbeat never imply that the interactive client is supervised. Only registered guardian launches receive execution enforcement. Monitor settings and runtime state remain project-local.

Watcher status requires an existing held kernel owner lock plus a fresh boot-scoped heartbeat; it never trusts PID visibility alone. New workers also hold a token-specific lock, with legacy global-lock observation retained. `compat.lock_is_held` probes read-only and must never create lock files. Quota startup stderr is classified into fixed host-error categories, never copied into shared metadata. `refresh-quota` exposes `poll_error` and exits 2 for a failed/unobserved read. A sandbox may make provider runtime writes impossible or remove background processes on command exit; verify separate status calls on an explicitly authorized persistent host without resetting gates or reading credentials.

Human versions and compatibility generations live in `scripts/toolkit_version.py`; immutable content hashes remain authoritative. Portable profiles exclude authority and machine bindings. `python3 scripts/verify.py --filtered` is the offline development gate. The publisher requires successful tests and static checks bound to every exact prepared public branch tip; use `--prepared PATH --validate` before `--publish`.

Tracked text uses LF through `.gitattributes`; batch files retain CRLF. Windows lock contenders must attempt the byte lock before reading its byte. Run fake Python hosts through `sys.executable` or `compat.resolve_command`; a shebang alone is not a Windows executable. Recovery fixtures use cooperative owned-run interruption on hosts without a console.

`scripts/toolkit_updates.py` owns stable discovery, explicit self-update and opt-in startup notices. Update checks use noninteractive Git in isolated temporary directories. Downloaded installers are not executed; verified payloads go through the installed distribution code. Preferences and project pins stay separate. Foreground startup reads cached metadata and schedules bounded background refreshes; portable starters delegate to the shared CLI when available.

`scripts/project_features.py` owns `agents-monitor feature`: a bounded static repository survey, progressive/custom/deferred intake and a draft managed handoff at `docs/features/<id>.md`. It executes no repository scripts, baseline or model and never initializes or migrates the project. `scripts/feature_context.py` is the shared portable reader for `.agent-runtime/features/active.json` and its plan. Generated starters also carry `project_languages.py` to validate both language choices consistently. Startup resumes feature preparation after recovery; draft intake never grants design or implementation approval. Preserve notes outside the managed block, project configuration and pins. See `docs/feature-workflow.md`; tests use local Git worktrees and simulated provider clients.

`scripts/feature_plans.py` records explicit task/check plans, gate attestations, observed evidence, task transitions and delivery acceptance. `feature_plan_context.py` provides portable validation and read-only progress assessment, including source/artifact freshness and governing-policy bindings. Legacy intake schema 1 is preserved until plan creation upgrades only that feature to schema 2. Plan revision resets reviews/progress explicitly while retaining events and recoverable originals. The CLI never runs stored commands or authenticates claimed reviewer identities. See `docs/feature-plans.md`; preserve project pins and require explicit user acceptance of a currently verified delivery.
