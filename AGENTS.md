<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Project Instructions

## Autonomy

- Commit and push changes when appropriate; the user has authorized both actions.
- Use Commitizen/Conventional Commits: `type(scope): imperative summary` in English, with a lowercase type and scope and a subject of at most 72 characters without a final period. Use `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, or `revert`; express licensing changes as `chore(license)`. Separate the subject and body with a blank line, explain substantive changes in the body, and wrap prose at 72 columns without splitting identifiers. Preserve factual validation claims and legitimate human trailers.
- Do not add AI tools, models or providers as commit coauthors, including Claude, Anthropic, OpenAI or ChatGPT. Preserve legitimate human coauthor attribution. Technical references to these tools in commit subjects and bodies remain appropriate when describing the change.
- Continue authorized work autonomously. Ask the user only for decisions that require their input and cannot reasonably be resolved from the available context.

## Language

- For this repository, communicate with the user in Spanish. Keep code, comments, documentation, and other project artifacts in English.
- The reusable toolkit defaults to English. Ask separately for chat and documentation languages during installation and consuming-project initialization, and preserve saved choices.
- Consuming projects follow their saved `chat_language` and `documentation_language` independently; this repository's Spanish chat preference is not a generated-project default.

## Evolving Instructions

- These instructions may be extended as the project develops. Incorporate new user instructions while preserving existing rules unless the user changes them.

## Repository Scope

- Follow Gitflow for changes: use a task branch from `develop`, integrate reviewed work into `develop`, prepare releases from `develop`, and integrate releases into `main` and back into `develop`. Hotfixes start from `main` and return to both branches. Existing frozen release refs remain immutable.
- Assign an independent `code-reviewer` for every change, including documentation and tooling. Follow `docs/git-workflow.md`; retain review comments and resolution evidence. Integration requires a current `PASS` on the exact changes, no unresolved findings, current code/documentation correspondence, and passing required checks. Missing independent review blocks integration; it grants no extra push or publication authority.

- The private upstream and public GitHub export have distinct histories. Never push private source branches directly to GitHub or configure a full mirror/dual push. Follow `docs/repository-mirroring.md`; the public exporter uses private configuration, an explicit branch allowlist and verified content filtering. Preserve upstream history and publish only the reviewed export.
- Keep private host addresses and publication settings under `.gitea/`, which is excluded from public history. The shared installer defaults to GitHub. Edit root `README.md` and `docs/installation.md` as canonical public documentation; regenerate views with `python3 scripts/render_host_docs.py` and check them with `--check`.

- Maintain reusable templates in `templates/`, shared rules in `rules/`, agent definitions in `agents/`, and examples in `examples/`.
- Follow `rules/project-initialization.md` when initializing a consuming project, not when maintaining this template repository.
- Keep this repository's instructions and permissions separate from generated instructions. Use `templates/AGENTS.md` for consuming projects instead of copying this root file.
- Preserve consuming projects' saved preferences when updating templates.
- Maintain the shared agent contract in `agents/README.md`. Keep role definitions independent of provider-specific launch settings and consuming-project technology choices.

## Directory Naming

- Use lowercase names for all project directories.

## Operational Recovery

- Read `docs/operations/guardian/RESUME.md` when present and reconcile its managed checkpoint before resuming work.
- Preserve unfinished work, validation status, and a concrete next action when observed quota or context pressure requires a checkpoint. Follow `docs/guardian-monitor.md`; a preservation commit does not establish completed implementation or design approval.
- Monitoring is explicitly configured per consuming project. Do not initialize this template repository as a consuming project or infer that a watchdog is running merely because these instructions exist.
