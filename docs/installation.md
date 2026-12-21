# Install Once, Initialize Each Project

The toolkit provides a user-local installer and the `agents-monitor init` command. Python 3.11 or later is required. Installation and initialization use only the standard library; they make no network/model calls, start no monitor, run no configured verification commands, and perform no Git initialization, commit or push in the consuming project.

## Download and Install

Clone the repository using its URL, or extract a downloaded archive. From that directory:

```sh
python3 scripts/install.py --dry-run
python3 scripts/install.py
```

The installer copies the templates, role contracts, shared rules, documentation, examples, scripts and guardian engine into an independent snapshot. The original download may then be moved or removed. Root maintenance instructions from `AGENTS.md` are not used as consuming-project instructions.

On Linux/macOS, snapshots default to `~/.local/share/agents-monitor/versions/<content-sha256>/` and the command defaults to `~/.local/bin/agents-monitor`. The installer reports the exact command path. If its directory is absent from the current shell's `PATH`, use that path directly or add it yourself, for example:

```sh
export PATH="$HOME/.local/bin:$PATH"
agents-monitor --version
```

On Windows, the default prefix is `%LOCALAPPDATA%\agents-monitor` and the launcher is `bin\agents-monitor.cmd` under that prefix. Use its reported path or add the launcher directory to your own `PATH`. Shell profiles and environment configuration are never edited automatically. The launcher uses the Python interpreter that ran installation; keep that interpreter available.

Custom paths are supported, including paths containing spaces:

```sh
python3 scripts/install.py --prefix /path/to/toolkit-storage --bin-dir /path/to/bin
```

Both paths must be outside the source checkout. Installation refuses symlinked destinations, unrelated existing commands and user-edited managed launchers. It retains earlier snapshots on reinstall. Existing snapshot content is verified before reuse. Interrupted installation can be rerun with the same source and destination; unrelated file changes require reconciliation.

## Initialize a Project

```sh
agents-monitor init /path/to/my-project
```

The target may be new or existing. In a terminal, the command asks only unanswered applicable questions, saves each valid answer in `PROJECT_CONFIG.md`, shows the file plan, and applies it. Questions and prose answers use English because the saved project documentation is English. Lists such as verification checks and selected tools use JSON arrays; manual handoffs are explicitly selected with `[]` for `native_tools`. Choosing agents as a design approval authority adds the corresponding approval-criteria question. Optional monitor/routing/compaction settings are not inferred.

EOF or Ctrl-C stops the wizard and retains valid answers for the next invocation. Invalid answers are requested again. The complete configuration is preflighted before generation; a destination collision leaves existing files untouched. Existing customized instructions, README files, adapters and source are preserved and listed for reconciliation. The command refuses toolkit checkouts and snapshots as consuming projects.

Generation creates draft design documents, reusable role/template files and only the selected adapters. It validates their static contracts, then records the exact toolkit content hash and source revision (when available) in `.agents-monitor.json`. Keep that record alongside the project's generated configuration. A revision is provenance; the content hash identifies the payload even when installation came from an edited checkout or an archive.

In non-terminal environments, `init` returns unanswered questions as JSON instead of blocking for input. An agent can use that output to conduct the configuration conversation in the user's language and translate confirmed prose into English. Save confirmed answers in a JSON file, then run:

```sh
agents-monitor init /path/to/my-project --answers /path/to/confirmed-answers.json --non-interactive
```

Partial answer files merge with saved preferences; omitted values remain unchanged. Explicit per-role runtime settings use the same nested structure and merge rules as the [low-level bootstrap CLI](../rules/bootstrap-cli.md). Example answer files illustrate the schema and do not grant permissions or provide project defaults. `--interactive` explicitly enables the wizard even with redirected stdin.

Preview without saving configuration, creating the target, or writing generated files:

```sh
agents-monitor init /path/to/my-project --answers /path/to/confirmed-answers.json --dry-run
```

Repeating initialization with the same snapshot and unchanged configuration preserves identical file bytes. A project pinned to another snapshot stops with an explanation instead of silently mixing toolkit versions. To continue using an older installed snapshot:

```sh
python3 /path/to/toolkit-storage/versions/RECORDED_CONTENT_SHA256/scripts/agents_monitor.py init /path/to/my-project
```

New `doctor` and project `update` commands are not implemented in this increment. Upgrading the shared tool through the installer preserves existing project pins and customizations; migration remains explicit reconciliation work.

## Shared Guardian Engine

The installation includes the engine and CLI without copying them into every project:

```sh
agents-monitor guardian --help
```

Arguments after `guardian` pass to the installed CLI. This retains its existing authorization, project-specific configuration, claims, budgets and evidence rules. Initialization alone does not configure an account binding or start supervision. Follow the [monitor guide](guardian-monitor.md) when explicitly enabling it for a consuming project. Native compaction still requires the [documented host integration](codex-automatic-compaction.md).

## Exit Codes and Validation

| Code | Meaning |
| --- | --- |
| `0` | Installation, preview or reconciled initialization completed |
| `1` | Invalid input, conflicting version, unsafe destination or operation error |
| `2` | Initialization needs answers or preserved files need reconciliation |

The low-level initializer retains its existing commands and behavior. Installed-command tests cross process boundaries, initialize empty/existing projects, move the download, resume partial answers, preserve edits, exercise dry runs and snapshot version pins, validate generated adapters, and load guardian help without a ledger or model call.

```sh
python3 -m unittest discover -s test -p test_toolkit_installation.py -v
python3 scripts/validate_adapters.py
python3 -m unittest discover -s test -v
```
