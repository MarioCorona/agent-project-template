<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Agent Project Templates

Reusable project instructions, specialist roles, design workflows and optional local supervision for Codex and Claude Code. Python 3.11+ and Git are required; the toolkit uses the Python standard library.

The public repository is on [GitHub](https://github.com/MarioCorona/agent-project-template). A separate private upstream retains maintainer configuration; publication uses a [filtered export](docs/repository-mirroring.md).

## Install, Initialize and Start

Install version 1.5.0 on Linux/macOS:

```sh
python3 -c 'import subprocess,sys,tempfile; from pathlib import Path; sys.version_info >= (3,11) or sys.exit("Python 3.11+ is required"); t=tempfile.TemporaryDirectory(prefix="agents-monitor-download-"); p=Path(t.name)/"toolkit"; subprocess.run(["git","clone","--depth","1","--branch","release/v1.5.0","--","https://github.com/MarioCorona/agent-project-template.git"]+[str(p)],check=True,timeout=120); subprocess.run([sys.executable,str(p/"scripts/install.py")]+[],check=True,timeout=120); t.cleanup()'
```

See [installation](docs/installation.md#install-with-one-command) for Windows CMD, PowerShell, custom locations and development versions. From an existing download, run `python3 scripts/install.py`.

Initialize a consuming project, then open its selected assistant:

```sh
agents-monitor init /path/to/my-project
cd /path/to/my-project
agents-monitor start codex
# Or: agents-monitor start claude
```

Installation and initialization ask separately for chat and documentation languages, defaulting to English. Quick setup asks only for languages, name, purpose and tools. Other decisions stay pending; use `init --advanced` when ready. Existing preferences and custom files are preserved. Installation and initialization start no model or watcher.

The assistant reads saved instructions and recovery state, continues the next authorized step and asks about optional supervision. Windows projects also include `start-codex.cmd` / `start-claude.cmd`. See [session startup](docs/installation.md#start-the-next-project-step-automatically).

## Prepare a Feature in Existing Code

```sh
agents-monitor feature . --dry-run --non-interactive
agents-monitor feature .
agents-monitor start codex --target .
# Or: agents-monitor start claude --target .
```

Feature intake works with or without toolkit initialization. It saves a bounded static inventory and a resumable draft in `docs/features/<id>.md`, offers numbered/custom answers and deferred decisions, and reuses existing language preferences. The starter reads the active feature automatically. Existing instructions, code, configuration and toolkit pins stay intact; no baseline, model, supervision or implementation starts during intake. See [the feature workflow](docs/feature-workflow.md) for partial answer files, multiple features, refresh, limits and approval boundaries.

After source/design review, record a verifiable implementation plan and inspect its progress:

```sh
agents-monitor feature . --plan /path/to/feature-plan.json
agents-monitor feature . --status
```

[Plan tracking](docs/feature-plans.md) records task dependencies, acceptance criteria, independent review gates, observed check artifacts and explicit delivery acceptance. It detects stale scoped evidence, preserves revision history and resumes the next authorized step. Saving a plan grants no implementation, Git or runtime authority; stored commands are never executed by the recorder.

## Check and Control Supervision

```sh
agents-monitor doctor .
agents-monitor status .
# After explicit guardian policy and account-binding configuration:
agents-monitor supervision start
agents-monitor supervision status
agents-monitor supervision stop
```

`doctor` inspects prerequisites; `status` reports observed configuration, watcher heartbeat and registered-run coverage. A running watcher does not establish available quota or adopt the interactive assistant. Missing telemetry keeps admission closed. Start requires saved consent or an explicitly accepted session offer. See [operations and troubleshooting](docs/project-operations.md) and [the supervision offer](docs/supervision-startup.md).

Watcher liveness requires a held owner lock and a fresh heartbeat, including when host isolation hides or reuses a PID. Run quota refresh and supervision on a persistent host with provider startup permissions; verify status independently after start. Failed/unobserved quota refresh exits 2 and reports a redacted host diagnostic. Existing checkpoint gates, counters and Git authority remain unchanged. See [persistent-host requirements](docs/project-operations.md#persistent-host-and-provider-permissions).

## Update or Move a Project

```sh
agents-monitor update . --dry-run
agents-monitor update .
agents-monitor export-config . --output /private/path/preferences.json
# On another machine, after installing the toolkit and cloning the project:
agents-monitor import-config /path/to/project --input /private/path/preferences.json
```

Updates preserve configuration, detect conflicts and retain recoverable displaced files. Profiles transfer preferences without Git/delegation authority, account bindings or runtime state. Generated files remain excluded from Git by default. See [updates](docs/installation.md#update-an-initialized-project), [recovery](docs/project-operations.md#recover-file-replacements) and [versions](docs/releases.md).

## Update the Installed Tool

```sh
agents-monitor check-updates
agents-monitor self-update --dry-run
agents-monitor self-update
# Optional, disabled by default:
agents-monitor check-updates --notify-on-start
```

Self-update preserves preferences and project pins. Use `agents-monitor update .` separately to migrate a project. Startup notices use cached results and a background refresh once per day; turn them off with `check-updates --no-notify-on-start`. See [tool updates and notices](docs/installation.md#check-and-update-the-installed-tool).

## Project Workflow and Runtime Support

- [Initialization workflow](rules/project-initialization.md) and [CLI schema](rules/bootstrap-cli.md).
- [Shared specialist contract](agents/README.md), [templates](templates/) and [examples](examples/).
- [Coordinator workflow](docs/coordinator-workflow.md): requirements, HLD, LLD, implementation and independent verification.
- [Runtime capabilities and recorded evidence](docs/runtime-capabilities.md): Codex/Claude execution, host adapters, compaction and remaining limits.
- [Architecture](CLAUDE.md) and [guardian controller](docs/guardian-controller.md).

## Development Checks

```sh
python3 scripts/verify.py --filtered
```

The gate runs the full offline test suite, generated-document checks, adapter validation and license checks on the source and, when filtering changes it, a temporary public tree. Public checkouts need no duplicate run. GitHub CI covers Windows/Linux and Python 3.11, 3.13 and 3.14; the private workflow also verifies its filtered tree. Running workflows requires an available runner. Release publication additionally checks every exact exported branch tip before pushing.

## License

Code, documentation, templates, adapters and examples use the [MIT License](LICENSE), copyright 2026 Mario Corona. Generated projects retain toolkit notices; their application's license remains their owner's decision. See [licensing](docs/licensing.md).

## Gitflow and Code Review

Changes follow [Gitflow and independent review](docs/git-workflow.md). The `code-reviewer` specialist leaves durable comments on every change, verifies code/documentation correspondence and independently closes findings before integration. Existing projects adopt these instructions through explicit toolkit migration; saved permissions and pins are preserved.

Manually imported projects can enroll shared tooling without regenerating the application:

```sh
agents-monitor adopt /path/to/project --dry-run
agents-monitor adopt /path/to/project
agents-monitor update /path/to/project
```

Adoption preserves custom configuration and project-owned documents; subsequent updates manage shared tooling only. See [manual-project adoption](docs/installation.md#adopt-a-manually-imported-project).
