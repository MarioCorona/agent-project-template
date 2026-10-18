# Project Instructions

## Autonomy

- Commit and push changes when appropriate; the user has authorized both actions.
- Continue authorized work autonomously. Ask the user only for decisions that require their input and cannot reasonably be resolved from the available context.

## Language

- Communicate with the user in Spanish by default. Switch to English when requested.
- Write all project documentation in English, including `AGENTS.md` and `CLAUDE.md`.

## Evolving Instructions

- These instructions may be extended as the project develops. Incorporate new user instructions while preserving existing rules unless the user changes them.

## Repository Scope

- Maintain reusable templates in `templates/`, shared rules in `rules/`, agent definitions in `agents/`, and examples in `examples/`.
- Follow `rules/project-initialization.md` when initializing a consuming project, not when maintaining this template repository.
- Keep this repository's instructions and permissions separate from generated instructions. Use `templates/AGENTS.md` for consuming projects instead of copying this root file.
- Preserve consuming projects' saved preferences when updating templates.
- Maintain the shared agent contract in `agents/README.md`. Keep role definitions independent of provider-specific launch settings and consuming-project technology choices.

## Directory Naming

- Use lowercase names for all project directories.
