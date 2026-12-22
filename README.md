<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Agent Project Templates

Reusable templates, agent instructions, and design documentation rules for software projects.

Hosted on Gitea with a [GitHub replica](https://github.com/MarioCorona/agent-project-template). Each host has a generated homepage with matching installation commands. See [repository synchronization](docs/repository-mirroring.md) for publication setup and [GitHub installation](docs/installation-github.md) when viewing a direct Markdown file rather than the homepage.

The toolkit includes specialist role instructions, adapter templates for both supported tools, and a reproducible project initializer. The [guardian version 1 design](docs/design/guardian-proposal.md) has a [local controller](docs/guardian-controller.md), [authorized runtime planner](docs/guardian-routing.md), and [foreground launcher](docs/guardian-launcher.md), plus optional guardian instructions and wrappers. The launcher has fake-process coverage and one [authenticated Codex smoke validation](docs/guardian-live-validation.md). One [authenticated Claude Code exec validation](docs/claude-exec-live-validation.md) completed on Windows and passed independent handoff verification. Native named-agent discovery remains unverified.

## Quick Start

On a machine with Python 3.11+, Git and HTTPS access to this repository, download and install with one command (Linux/macOS):

```sh
python3 -c 'import subprocess,sys,tempfile; from pathlib import Path; sys.version_info >= (3,11) or sys.exit("Python 3.11+ is required"); t=tempfile.TemporaryDirectory(prefix="agents-monitor-download-"); p=Path(t.name)/"toolkit"; subprocess.run(["git","clone","--depth","1","--branch","main","--","https://github.com/MarioCorona/agent-project-template.git"]+[str(p)],check=True,timeout=120); subprocess.run([sys.executable,str(p/"scripts/install.py")]+[],check=True,timeout=120); t.cleanup()'
```

For Windows PowerShell, custom paths or selecting a branch/tag, see [one-command installation](docs/installation.md#install-with-one-command). From an already downloaded checkout, `python3 scripts/install.py` still performs the local installation.

The command generator recognizes known GitHub/Gitea `origin` URLs and retains that source in installed snapshots. Use `--print-command --host github` or `--print-command --host gitea` to choose explicitly. Static Markdown code blocks cannot inspect the browser host; use the matching installation guide.

Then initialize a new or existing project using the installed command:

```sh
agents-monitor init /path/to/my-project
```

The terminal wizard asks only missing configuration questions. Installation and initialization ask independently for chat and documentation languages, with English defaults. For agent/script use, pass `--answers /path/to/confirmed-answers.json --non-interactive`; use `--dry-run` to preview without writing. Existing project files and saved preferences are preserved. Initialization makes no model calls and starts no monitor.

## License

Code, documentation, templates, adapters and examples are available under the [MIT License](LICENSE), copyright 2026 Mario Corona. Installed snapshots and generated projects retain the toolkit notices. A consuming project's own application license remains its owner's decision; see [licensing and generated files](docs/licensing.md).

See the [installation guide](docs/installation.md) for command paths and `PATH` setup, Windows, versioned snapshots, project pins, partial configuration, and the shared `agents-monitor guardian` CLI.

## Repository Layout

- `AGENTS.md`: instructions for maintaining this repository.
- `agents/`: [shared contract and specialist role instructions](agents/README.md).
- `templates/`: reusable project files.
- `rules/`: shared workflow and documentation rules.
- `examples/`: illustrative configurations and designs, to be added as agreed.
- `scripts/`: project initialization, adapter validation, and the guardian CLI.
- `src/guardian/`: local supervision controller, runtime planner, and launcher.
- `test/`: regression and integration checks for the repository tooling.

## Templates

- [Project instructions](templates/AGENTS.md)
- [Optional shared-instruction bridge](templates/CLAUDE.md)
- [Project configuration](templates/PROJECT_CONFIG.md)
- [Project README](templates/README.md)
- [High-level design](templates/docs/design/HLD.md)
- [Low-level design](templates/docs/design/lld/LLD-TEMPLATE.md)
- [Architecture decision record](templates/docs/design/adr/ADR-TEMPLATE.md)
- [Audit report](templates/docs/audits/AUDIT-TEMPLATE.md)
- [Task assignment and handoff](templates/docs/agents/TASK-TEMPLATE.md)
- [Testing guide](templates/docs/testing/README.md)
- [Codex adapter templates](templates/.codex/agents/)
- [Claude Code adapter templates](templates/.claude/agents/)

See the [runtime setup and verification guide](rules/runtime-adapters.md) for installation, model inheritance, and the distinction between static checks and confirmed runtime operation. Native named-role discovery remains unverified. Counted CLI and App Server execution have separate [recorded live validations](docs/guardian-launcher.md#validation), including explicit evidence verification; those do not establish native role discovery.

Validate the repository adapters with Python 3.11 or later:

```sh
python3 scripts/validate_adapters.py
python3 scripts/validate_licenses.py
python3 -m unittest discover -s test -v
```

## Initialization

Follow the [initialization workflow](rules/project-initialization.md). Inspect existing project context, ask only for missing preferences, and save answers in the consuming project's root `PROJECT_CONFIG.md`. Then create the structure without overwriting existing files.

The installed `agents-monitor init` command asks only for languages, name, purpose and assistant tools, with numbered options and custom input. Other decisions remain explicitly pending without granting permissions. Use `agents-monitor init --advanced` to review them now or later, or provide confirmed answer files. For agent-led conversations, the low-level CLI saves choices and confirmed prose in the documentation language before generating files. Its individual steps remain available:

```sh
python3 scripts/initialize_project.py inspect --target /path/to/project
python3 scripts/initialize_project.py configure --target /path/to/project --answers /path/to/answers.json
python3 scripts/initialize_project.py apply --target /path/to/project --dry-run
python3 scripts/initialize_project.py apply --target /path/to/project
```

Partial answers persist across sessions. Repeated clean runs preserve identical content. Existing differing files are retained and reported for reconciliation. See the [CLI guide](rules/bootstrap-cli.md) for answer types, conditional questions, runtime profiles, and exit codes. The [example answers](examples/bootstrap-answers.json) are illustrative, not defaults or authorization.

Initialization creates or appends to the consuming project's `.gitignore`, excluding every generated file by its exact path and the private runtime directory. Application code and future documents remain eligible for Git. Existing ignore rules and tracked files are preserved; see the [installation guide](docs/installation.md) for details.

After installing a newer toolkit, preview project migration with `agents-monitor update . --dry-run`, then apply it with `agents-monitor update .`. The updater preserves saved configuration and local changes, stops on conflicting edits, creates recovery backups, and advances the version pin only after validation. See the [update workflow](docs/installation.md#update-an-initialized-project) for reviewed custom-file retention and older-project baselines.

To open an interactive client and automatically continue the next authorized project step, run `agents-monitor start codex` or `agents-monitor start claude`. Windows projects also receive `start-codex.cmd` and `start-claude.cmd` for their selected providers. The startup prompt reads project instructions, saved preferences and recovery state; unresolved permissions stay pending. See [automatic session startup](docs/installation.md#start-the-next-project-step-automatically) for prerequisites and preview commands.

After loading project context, the LLM offers to start the monitor and guardian workflow: enable for this project, keep disabled, or ask next session. It saves `supervision_startup`, checks missing prerequisites after consent, and reports actual supervision coverage. See the [supervision offer](docs/supervision-startup.md); initialization and the Python starter themselves launch no watcher or guardian model.

## Operating a Consuming Project

The [coordinator workflow guide](docs/coordinator-workflow.md) describes how a Claude Code session opened inside an initialized project runs the design-first cycle: briefs and assignments, `plan-runtime`/`launch`/`confirm-progress`/`accept-completion`, evidence and write scopes, failure modes, budgets, and a worked example.

## Guardian Controller

Use `python3 scripts/guardian.py --help` for the local checkpoint interface and the [controller guide](docs/guardian-controller.md) for a synthetic replay. The example policy under `examples/guardian/` is illustrative. The shared installation includes the guardian engine through `agents-monitor guardian`; initialization does not enable supervision in a consuming project. Project-specific configuration and explicit execution remain required.

The [runtime planning guide](docs/guardian-routing.md) covers project-specific profiles, per-task selection, bounded escalation, and optional guardian adapters. Planning and rendering definitions do not launch models or alter shared runtime settings.

The [launcher guide](docs/guardian-launcher.md) covers explicit CLI execution, process heartbeats, timeouts, cancellation, and observed settings. `launch` can invoke paid models; it requires a reserved plan and project instructions. Automated tests use fake executables without model calls. The launcher is a foreground process supervisor; automatic guardian diagnosis and crash recovery remain future work. The guardian runs on Linux and Windows through a single compatibility module (`src/guardian/compat.py`). The [bounded Claude exec trial harness](docs/claude-exec-preflight.md) has two [live Windows records](docs/claude-exec-live-validation.md): the first was interrupted because workspace trust discarded the fixture's write permissions, which led to command-line write rules and MCP isolation in the launcher; the second completed in 42.9 seconds and was independently accepted. Live Codex execution on Windows is not yet recorded. Two [Linux Claude host attempts](docs/claude-host-live-validation.md) reached their deadlines: the first during sandbox-blocked API retries, the second after model/tool work and report creation outside the sandbox. Cooperative SIGINT interruption is confirmed during productive work; successful host completion remains pending. The accepted [Claude Code host bridge design](docs/design/claude-host-bridge-proposal.md) is implemented through increment 2 as the [Claude stream host adapter](docs/claude-host-adapter.md) behind `launch --transport host`: documented stream observation, SIGINT turn interruption on POSIX, compaction and rate-limit observation, fail-closed configuration checks. Fake-server coverage plus interrupted live attempts on Windows and Linux; successful host completion remains pending.

Declare final output reports with `launch --evidence <workspace-relative-path>`. The launcher attaches their hashes to the terminal handoff; the coordinator must inspect the report, explicitly confirm evidence, and accept all assignment criteria. Process success never automatically accepts a handoff or approves a design.

The [quota/context monitor](docs/guardian-monitor.md) implements the [shared checkpoint design](docs/design/guardian-quota-checkpoint-proposal.md): account-wide observations, admission gates, a context hook, resumable state in both instruction entry points, and explicitly authorized commit/push preservation. It is opt-in per project; configure its shared registry and run the foreground watcher. The initializer installs no service, and context measurement needs a consuming-host adapter.

Optional [context compaction](docs/guardian-compaction.md) requests 70% occupied context for the coordinator and 75% for specialists, with checkpoint at 80%. Its host protocol preserves handoffs, bounds attempts, and checks reclaimed space without resetting work budgets. Native settings remain requested until the host confirms the event and revalidates sources. An opt-in [fresh-context recovery](docs/guardian-context-recovery.md) can recover interrupted Codex specialists when context telemetry is optional: one counted recovery, a fresh conversation, unchanged work budgets, and a maximum 60-second deadline. One [native recovery trial](docs/codex-recovery-live-validation.md) completed in 55.498 seconds after a deterministic source interruption and verified local checkpoint push.

The [simulated lifecycle validation](docs/guardian-lifecycle-validation.md) connects task execution, quota/context interruption, checkpoint commit/push, and fresh-process continuation using fake models and real local Git remotes. It verifies that findings and budgets survive recovery; it makes no model calls.

An opt-in [Codex App Server host adapter](docs/codex-host-adapter.md) adds native thread/turn events, bounded interruption, and explicit host-driven compaction to the counted launcher. It has fake-server coverage and one [authenticated App Server smoke validation](docs/codex-host-live-validation.md); independent full-context metering remains unverified. An opt-in [versioned native source](docs/codex-native-context.md) integrates Codex 0.179.0 active-context reports while keeping their precision limits explicit. An opt-in [automatic compaction cycle](docs/codex-automatic-compaction.md) now connects trusted host boundary measurements, semantic revalidation, and bounded same-thread continuation; its end-to-end validation uses simulated hosts.

## Generated Project Layout

At the project root:

- `AGENTS.md`
- `PROJECT_CONFIG.md`
- `.agents-monitor.json`: exact toolkit snapshot record when using the installed initializer.
- `README.md`
- `docs/`
- `src/`: application source code.
- `test/`: project tests.

The [mutation-testing review guide](docs/mutation-testing.md) describes the diagnostic-only mutation-tester role, critical-code review gate, isolation, project profiles and compatibility with existing routing policies.

Selected tool adapters are installed under root `.codex/agents/` and/or `.claude/agents/` after runtime configuration. Both providers are supported; installation preserves existing project settings.

Inside `docs/design/`:

- `requirements.md`: elicited requirements, owned by `requirements-analyst`.
- `HLD.md`: overall design.
- `lld/`: detailed designs named `LLD-01-<name>.md`.
- `adr/`: decision records named `ADR-001-<decision>.md`.

Inside `docs/audits/`:

- Reports named `AUDIT-001-<scope>.md`.

Inside `docs/agents/`:

- Shared workflow, nine specialist role instructions, and runtime policy copied from `agents/`.

The local `docs/design/lld/LLD-TEMPLATE.md` is a reusable template, not an actual design record. Shared documentation rules are copied to `docs/documentation-rules.md`.

The testing guide is generated at `docs/testing/README.md`. Projects using `CLAUDE.md` receive a thin reference to the shared instructions. See the [reference adaptation notes](examples/reference-adaptation.md) for retained practices, corrected inconsistencies, and runtime-validation limits.

Create individual LLDs, ADRs, and audit reports when needed. Example filenames are not real project records. See the [documentation rules](rules/documentation.md) for naming and traceability.

The [Codex host preflight](docs/codex-host-preflight.md) checks native authentication/quota without creating threads or model turns. An isolated trial can be prepared without models; live execution requires explicit opt-in and a separately authorized usage bound.

An [isolated native compaction trial](docs/codex-compaction-live-validation.md) completed successfully without a new work turn. It preserved the source fixture and durable handoff. A subsequent [semantic retention trial](docs/codex-semantic-live-validation.md) recovered four original facts in one 8.418-second turn without observed retrieval. A later [native context reporting trial](docs/codex-native-context-live-validation.md) verified the optional 0.179.0 source in one 45.309-second launch. Independent full-context measurement, verified space recovery, and production continuation remain pending.
