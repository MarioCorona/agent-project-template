<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Project Initialization

These rules apply when initializing a consuming project from this repository.

Use the [bootstrap CLI workflow](bootstrap-cli.md) for inspection, incremental answer persistence, preview, generation, and reconciliation. The agent owns the interactive conversation; the script never invents answers or runs project checks.

The [installed front end](../docs/installation.md) provides `agents-monitor init` for new and existing projects. Its optional terminal wizard collects explicit language choices and confirmed answers without a model; it applies the same configuration schema, conditional questions, preservation rules and static adapter validation. In agent-led sessions use `--non-interactive` and confirmed answer files in the selected documentation language. `.agents-monitor.json` records the exact toolkit snapshot; it does not grant runtime or Git authority.

1. Read existing project instructions and configuration, if present, and inspect available context. Preserve existing files.
2. Start with only missing basic decisions: chat and documentation languages (English defaults, saved independently), project name, a brief purpose, and assistant tools. Explain numbered choices and allow custom answers. Offer advanced configuration for scope, project type, technologies, independent HLD/LLD approval, checks, Git and runtime policies; each may be decided later. Resolve postponed decisions when dependent work requires them.
3. Save `chat_language`, `documentation_language` and answers in the selected documentation language in the consuming project's root `PROJECT_CONFIG.md`, starting from `templates/PROJECT_CONFIG.md`. Pending values are unanswered questions, not authorization or defaults. Record intentionally deferred choices explicitly.
4. Once basic choices are confirmed and remaining required decisions are explicitly deferred, create `docs/design/lld/`, `docs/design/adr/`, `docs/audits/`, `src/`, and `test/`. Prepare root instructions, README, requirements and HLD from templates using confirmed information and explicit pending placeholders. Initialization never fabricates a requirement. Reconcile existing files instead of overwriting them blindly.
5. Create individual LLDs, ADRs, and audit reports only when needed. Do not copy template filenames as project records. Use stable identifiers and English descriptive filenames.
6. Consult saved configuration in subsequent sessions without repeating answered questions. The user may change preferences at any time; update the configuration and explain effects on pending work.

Save postponed choices as null and list their keys in `answers.deferred_decisions`. Basic choices cannot be deferred. Null approvals, checks, Git, delegation, cost or runtime policies grant no authority; obtain the necessary decision before dependent work and agree on checks before claiming completion. Tool selection alone does not install provider adapters while runtime settings remain undecided. `agents-monitor init --advanced` revisits pending choices. Confirmed answers remove their deferral markers without changing unrelated preferences.

For selected providers, copy the portable session starter to `scripts/start_agent.py` and generate the corresponding `start-codex.cmd` / `start-claude.cmd` shortcuts. Include these exact paths in Git exclusions and generated-file baselines. These are interactive coordinator entry points, independent of specialist adapter installation. They send a startup instruction to read configuration, reconcile recovery state and continue the next authorized step. Creating them does not launch a model or grant additional authority; preserve customized files through the normal reconciliation workflow. See [session startup](../docs/installation.md#start-the-next-project-step-automatically).

Copy `docs/supervision-startup.md` into the consuming project's same path. The LLM offers supervision after session context initialization, not as a required bootstrap question. `supervision_startup` is optional: missing/null/`later` prompts once per new session, `ask` retains per-session choice, `enabled` reuses project consent with preflight, and `disabled` skips the offer. Preserve the choice across initialization and updates. Do not launch watchers in the initializer or infer operational coverage from saved consent.

Create the consuming project's `.gitignore` if absent; otherwise append missing exact root-relative exclusions while preserving existing rules and bytes. Exclude all generated files (including README and initial design/testing documents), `PROJECT_CONFIG.md`, `.agents-monitor.json`, and the private `.agent-runtime/` directory. Do not exclude entire application source, test, documentation or provider-agent directories. Save configuration exclusions even for an interrupted wizard. Keep `.gitignore` eligible for version control, never alter the Git index, and include this change in dry-run output. Existing tracked files remain tracked. Users can remove selected exclusions after initialization to version generated documents.

Copy `rules/documentation.md` to `docs/documentation-rules.md` in the initialized project, reconciling any existing version. Generated instructions reference that local copy.

Copy the Markdown files from `agents/` to `docs/agents/`, including the shared README, specialist role instructions, and runtime policy, reconciling existing versions. This provides role instructions, not executable provider adapters. Use delegation only when authorized and supported by the host.

Copy `templates/docs/agents/TASK-TEMPLATE.md` to `docs/agents/TASK-TEMPLATE.md` as an unassigned handoff template. Reserve task and audit IDs centrally before parallel assignments to prevent collisions; never overwrite an existing record.

Prepare `docs/testing/README.md` from its template using the selected stack and completion checks. Unselected tooling must remain explicitly unresolved, without invented commands or claimed check results. When the project uses `CLAUDE.md`, prepare it from `templates/CLAUDE.md` as a thin reference to shared instructions; preserve any applicable existing instructions.

Copy `templates/docs/design/lld/LLD-TEMPLATE.md` to `docs/design/lld/LLD-TEMPLATE.md` as the project's reusable design template. It is a template, not an actual LLD record. Adapt it to the confirmed HLD before authoring the first LLD; assess affected existing documents and arrange review of substantive requirements when changing it later.

Copy the ADR and audit templates to `docs/design/adr/ADR-TEMPLATE.md` and `docs/audits/AUDIT-TEMPLATE.md` for later use. These are reusable templates and must not be counted as decisions or completed audit reports.

Preserve project preferences when updating templates. Permissions granted to maintain this repository do not establish a consuming project's Git policy.

Use `agents-monitor update --dry-run` and the [migration workflow](../docs/installation.md#update-an-initialized-project) to preview an explicitly authorized toolkit upgrade. Update preserves configuration bytes, compares generated files with their original baseline, backs up replacements and changes the project pin only after static validation. Never delete the version record or overwrite customized files to bypass conflicts. `--keep PATH` explicitly retains a reviewed custom file; it does not apply upstream changes to it. Reconcile retained provider adapters that would otherwise mix versions. Legacy projects require a verified original snapshot when they lack recorded generated-file hashes.

When configuring native agents, follow [the runtime adapter guide](runtime-adapters.md) to confirm tool selection and model inheritance or explicit per-role settings. Copy the selected adapter templates only after their shared instructions exist, preserve existing configurations, and distinguish static validation from actual host discovery and model execution.
