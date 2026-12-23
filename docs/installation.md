<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Install Once, Initialize Each Project

**Installation source: GitHub.**

The public documentation and download commands use GitHub. Private source editions can generate a separate guide from maintainer-only configuration without publishing that address.

The toolkit provides a user-local installer and the `agents-monitor init` command. Python 3.11 or later is required. The local installer and initializer use only the standard library; they make no network/model calls, start no monitor, run no configured verification commands, and perform no Git initialization, commit or push in the consuming project. The optional standalone bootstrap uses Git to download the toolkit before running that local installer.

## Install with One Command

On Linux/macOS or a POSIX shell, copy this single command into the destination machine:

```sh
python3 -c 'import subprocess,sys,tempfile; from pathlib import Path; sys.version_info >= (3,11) or sys.exit("Python 3.11+ is required"); t=tempfile.TemporaryDirectory(prefix="agents-monitor-download-"); p=Path(t.name)/"toolkit"; subprocess.run(["git","clone","--depth","1","--branch","release/v1.5.0","--","https://github.com/MarioCorona/agent-project-template.git"]+[str(p)],check=True,timeout=120); subprocess.run([sys.executable,str(p/"scripts/install.py")]+[],check=True,timeout=120); t.cleanup()'
```

For Windows Command Prompt (CMD, including Cmder's default CMD shell), use `python` with double quotes around the program. CMD does not treat single quotes as argument delimiters:

```bat
python -c "import subprocess,sys,tempfile; from pathlib import Path; sys.version_info >= (3,11) or sys.exit('Python 3.11+ is required'); t=tempfile.TemporaryDirectory(prefix='agents-monitor-download-'); p=Path(t.name)/'toolkit'; subprocess.run(['git','clone','--depth','1','--branch','release/v1.5.0','--','https://github.com/MarioCorona/agent-project-template.git']+[str(p)],check=True,timeout=120); subprocess.run([sys.executable,str(p/'scripts/install.py')]+[],check=True,timeout=120); t.cleanup()"
```

For Windows PowerShell, use the Python launcher:

```powershell
py -3 -c "import subprocess,sys,tempfile; from pathlib import Path; sys.version_info >= (3,11) or sys.exit('Python 3.11+ is required'); t=tempfile.TemporaryDirectory(prefix='agents-monitor-download-'); p=Path(t.name)/'toolkit'; subprocess.run(['git','clone','--depth','1','--branch','release/v1.5.0','--','https://github.com/MarioCorona/agent-project-template.git']+[str(p)],check=True,timeout=120); subprocess.run([sys.executable,str(p/'scripts/install.py')]+[],check=True,timeout=120); t.cleanup()"
```

Prerequisites are Python 3.11+, Git, and HTTPS access to `https://github.com/MarioCorona/agent-project-template.git`. The default download uses the public domain and does not require Meshnet or SSH configuration. If the repository requires authentication, the destination machine still needs authorized Git credentials; a public server domain does not itself grant anonymous repository access. The bootstrap does not publish the repository, copy credentials, change transport verification settings, or install system prerequisites.

The command creates a temporary directory, shallow-clones the stable `release/v1.5.0` ref, runs the existing user-local installer with the same Python interpreter, and cleans up the download. Both clone and install have individual 120-second subprocess deadlines and no automatic retry. A failed download prevents installation; an installer failure retains existing user commands and earlier installed snapshots. The standalone command works without a pre-existing checkout and leaves its independent installed snapshot after the temporary clone is removed.

The local installer prints the command path and exact source revision. Existing `PATH` behavior remains unchanged; use the reported absolute command path if the launcher directory is not already available. Repeating the bootstrap installs the current selected version while preserving previous snapshots and existing consuming-project pins. It starts no model, monitor or consuming-project initialization.

To generate commands for a mirror, a specific branch/tag, or custom installation paths, use a downloaded checkout:

```sh
python3 scripts/install.py --print-command
python3 scripts/install.py --print-command --shell powershell
python3 scripts/install.py --print-command --shell cmd
python3 scripts/install.py --print-command --host github
python3 scripts/install.py --print-command --repository YOUR_GIT_URL --ref YOUR_BRANCH_OR_TAG --prefix /path/to/storage --bin-dir /path/to/bin
```

Rendering with `--print-command` performs no download or installation. Without an explicit override it uses GitHub, or a source explicitly configured in the private checkout. Installed snapshots retain their recorded source and configured host aliases. Archives, older snapshots and unknown origins fall back to GitHub. Embedded credentials are never copied into generated commands. `--host github` chooses the public source; `--repository` selects a custom URL, and the two flags are mutually exclusive. No network request is made to detect the host. Private host aliases are available only with explicit local source configuration; the public repository contains no private host address.

Adding `--dry-run` prints a bootstrap that downloads the selected source and only previews installation, without persistent installation writes. Repository/host/ref/shell options apply only to command generation. These bootstraps execute the installer from the selected repository; select a source you intend to install. Two sources with identical payloads reuse the same content-addressed snapshot and retain that snapshot's original recorded source; use an explicit override to choose another mirror.

## Download and Install

Clone the repository using its URL, or extract a downloaded archive. From that directory:

```sh
python3 scripts/install.py --dry-run
python3 scripts/install.py
```

The installer copies the templates, role contracts, shared rules, documentation, examples, scripts and guardian engine into an independent snapshot. The original download may then be moved or removed. Root maintenance instructions from `AGENTS.md` are not used as consuming-project instructions.

Each snapshot includes the complete MIT `LICENSE` and per-file SPDX notices, including sidecars for JSON examples. Initialization retains notices in reused files and copies the full toolkit license to `docs/licenses/agents-monitor/LICENSE`. It preserves the application's root license. See the [licensing guide](licensing.md) for scope and generated-file behavior.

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

## Independent Language Preferences

The installer asks separately for `chat_language` and `documentation_language`, offering English for each. Choose a numbered language, type a language name or tag, or press Enter to confirm the default. A custom option accepts other languages. Confirmations such as `yes` are rejected; invalid languages saved by an older installer are requested again while valid choices are preserved. Choices are saved in `<prefix>/preferences.json`, outside immutable snapshots, and preserved across reinstalls. A project keeps its own confirmed choices in `PROJECT_CONFIG.md`; changing installation defaults does not change existing project preferences.

For unattended installation, provide both choices explicitly:

```sh
python3 scripts/install.py --chat-language Spanish --documentation-language English --non-interactive
```

A noninteractive first installation without both choices returns `needs_answers`, exit 2, and the missing questions instead of inventing answers. Reinstalling with saved choices does not ask again. EOF/Ctrl-C preserves valid partial choices for resuming. A dry run saves no preference file. `--print-command` never prompts and forwards language flags and `--non-interactive` into the generated download command.

Projects request only missing language choices, suggesting installation defaults (or English without an installation). Confirmed project settings override installation suggestions. Explicit `init --chat-language ... --documentation-language ...` flags or answer-file patches change those choices independently. Existing files are preserved and any required document/instruction changes are reported for reconciliation. Existing version pins remain enforced; this is not an automatic project migration.

New generated instructions name both selected languages. Shared contracts, initial scaffolding, machine keys, stable identifiers, filenames and MIT notices retain their canonical form; the project agent adapts project-authored prose according to the saved documentation preference. Historical validation reports retain the language and evidence of their original trials.

## Initialize a Project

```sh
agents-monitor init /path/to/my-project
```

The target may be new or existing. Quick setup asks only five missing choices: chat language, documentation language, project name, one-sentence purpose, and assistant tools (Codex, Claude Code, both, or manual handoffs). Numbered menus explain choices and provide a custom answer option; direct typed answers also work. Language defaults are English, or the installation's saved choices when available. Prose answers use the documentation language; the agent follows the independent chat preference. Prompts and canonical scaffolding are supplied in English; agents adapt project documents to the selected language before authoring or completing them. No translation model is invoked.

Other required decisions are saved as null and listed in `deferred_decisions`: scope, technologies, design approvals, checks, Git policies and, for selected native tools, runtime/delegation/cost policies. These are pending decisions, not defaults, permissions or completed verification. Generated instructions require the agent to resolve each when dependent work needs it. Provider adapters are installed only after the runtime profile and any explicit per-role settings are confirmed; choosing a tool alone launches nothing.

To review remaining decisions now or later, use:

```sh
agents-monitor init /path/to/my-project --advanced
```

Advanced setup explains HLD (overall design) and LLD (component design), offers predefined policies and custom input, and lets you choose **Decide later** or type `later` for optional decisions. Approval authorities retain structured `user`/`agents` choices; agent approval adds a custom-criteria question. Runtime profiles retain `inherit`/`explicit`. Custom tool lists use JSON arrays; a verification check can be plain text or a JSON array. Explicit runtime settings use a JSON object. Previously answered choices are preserved. Answer-file patches resolving deferred choices remove their pending markers. Changes to existing generated documents are preserved and reported for reconciliation. Optional monitor/routing/compaction settings are not inferred.

Partially supplied advanced settings are preserved and requested for completion even in quick setup; the initializer never discards them to shorten the questionnaire.

EOF or Ctrl-C stops the wizard and retains valid answers for the next invocation. Invalid answers are requested again. Configuration and explicit deferrals are preflighted before generation; a destination collision leaves existing files untouched. Existing customized instructions, README files, adapters and source are preserved and listed for reconciliation. The command refuses toolkit checkouts and snapshots as consuming projects.

Generation creates draft design documents, reusable role/template files and only the selected adapters. It validates their static contracts, then records the exact toolkit content hash and source revision (when available) in `.agents-monitor.json`. Keep that record alongside the project's generated configuration. A revision is provenance; the content hash identifies the payload even when installation came from an edited checkout or an archive.

Project initialization creates `.gitignore` when absent or appends missing exclusions to the existing file, preserving its original bytes and rules. Exact root-relative paths exclude every generated file, including README and design scaffolding, toolkit instructions, selected adapters, configuration, version metadata and the toolkit license copy. The private `.agent-runtime/` directory is also excluded. Partial configuration already excludes its saved configuration and metadata. Application source, tests, custom agents and future design records remain eligible for Git because their containing directories are not excluded. `.gitignore` itself remains eligible for Git. Preview reports the planned change without writing it, and repeated initialization does not append duplicate rules unless a later negation requires restoring an exclusion.

These exclusions keep initialization artifacts local. Remove the corresponding rules after initialization if you want to version selected generated documents. Already tracked files remain tracked: initialization never changes the Git index or removes files from an existing commit. Installing or updating the shared toolkit alone does not modify an unrelated project's `.gitignore`; exclusions are applied when initializing that project.

In non-terminal environments, `init` returns unanswered questions as JSON instead of blocking for input. An agent can use that output to conduct the configuration conversation in the user's language and record confirmed prose in the selected documentation language. Save confirmed answers in a JSON file, then run:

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

## Prepare a Feature in an Existing Project

Starting with 1.2.0, use `agents-monitor feature .` to prepare a new feature in an existing codebase, including projects that have not been initialized with this toolkit. It preserves existing instructions, application files, configuration and pins. The command records a bounded static inventory and a draft handoff, asks only unanswered questions with custom/deferred options, and executes no model, project check or supervision.

```sh
agents-monitor feature . --dry-run --non-interactive
agents-monitor feature .
agents-monitor start codex --target .
# Or: agents-monitor start claude --target .
```

The starter reads the active handoff automatically; a draft does not approve implementation. Resume with `feature .`, select another plan with `--id`, or refresh observations with `--refresh`. Existing generated portable starters receive this integration only through explicit project migration; the shared installed starter supports it without changing the project pin. See [feature intake and handoff](feature-workflow.md) for the complete schema, examples, recovery and limitations.

Starting with 1.3.0, `feature . --plan FILE` records an implementation plan and `feature . --status` inspects its tasks, dependencies, review gates and evidence freshness. Record explicit reviews with `--record-approval FILE`, observed check artifacts with `--record-check FILE`, and transitions with `--task ID --state STATE --note REASON`. Delivery requires fresh checks and separate user acceptance. See [plan schema, examples and progress](feature-plans.md). The current shared starter reads tracked plans without migrating project pins; older portable starters need an explicit `update .` to read feature schema 2.

## Check and Update the Installed Tool

These commands are available starting with 1.1.0. Older installations need one final installation from the current published bootstrap before using them.

```sh
agents-monitor --version
agents-monitor check-updates
agents-monitor self-update --dry-run
agents-monitor self-update
```

`check-updates` queries `release/vX.Y.Z` branches in the installed source and compares numeric stable versions. Prereleases and unrelated branches are ignored. It reports `update_available`, `up_to_date` or `no_releases`; unavailable sources and timeouts report an error, never a false successful check. Successful checks cache metadata in the installation's `updates/cache.json`; cache-write failure does not hide a successful remote query.

`self-update` downloads the latest stable release to a temporary directory, verifies its advertised Git revision and declared version, checks Python syntax and installer compatibility, then installs a new immutable snapshot. It keeps the existing command path and interpreter, language preferences, notification settings and all previous snapshots. It calls the trusted installed installer without running the downloaded installer or starting a model. It never initializes or migrates a consuming project, rewrites its configuration, changes its version pin, or starts supervision. Even when invoked from a retained older snapshot, it compares against the active global installation and never downgrades it.

Choose a specific available stable release with `self-update --version X.Y.Z`; an older version is refused. `--dry-run` queries the source and prints the plan without a download, preference/cache write or activation. A compatibility-generation change requires that release's published bootstrap instead of an older self-updater. An interrupted activation retains recovery originals and previous snapshots; if only the updater's launcher changed while its original marker remains, it restores that launcher. Concurrent installation edits cause a stop for reconciliation rather than overwriting them.

The update source defaults to the source recorded by installation. Both commands support `--host github`, a privately configured host alias, or an explicit `--repository YOUR_GIT_URL`. HTTPS, SSH and explicit file URLs are supported. Credentials belong in Git credential storage, SSH configuration or an agent; embedded HTTPS credentials and passwords are rejected. Commands use noninteractive Git, bounded requests and owned-process cleanup. A successful upgrade through an explicit source retains that source for future updates. A query or a no-op upgrade does not change the saved source. Custom SSH wrappers can be supplied through `GIT_SSH_COMMAND`.

```sh
agents-monitor check-updates --host github
agents-monitor self-update --host github
```

### Optional Startup Notices

Startup notices are disabled by default. Configure the installation independently of chat and documentation languages:

```sh
agents-monitor check-updates --notify-on-start
agents-monitor check-updates --no-notify-on-start
```

These two configuration forms perform no network request. Run plain `check-updates` to prime the cache immediately. Settings live in `update-preferences.json` beside the existing language preferences; self-update preserves both files. They are installation preferences and are not exported as project configuration.

`agents-monitor start codex` / `start claude` read cached metadata before opening the interactive client. A missing or expired cache schedules a short, owned background Git check; the foreground launch never waits for that network request. Concurrent refreshes share a kernel lock, and successful or failed attempts back off for 24 hours. The first uncached check can therefore produce a notice at a later start. A previously observed newer release remains visible if a refresh fails or the next start occurs days later; the message explicitly labels it as a previous result. Self-update always queries the source again before installing.

Updated portable project starters delegate the same cached-notice operation to the shared `agents-monitor` command when it is on PATH, with a one-second local-helper deadline. Notice failures cannot prevent the provider from opening. Existing projects receive this starter integration through an explicit `agents-monitor update .`; their pins are never changed by self-update. Bare provider commands and IDE launches do not execute the toolkit starter. `start --dry-run` performs no notice check, cache refresh or network call.

## Update an Initialized Project

First rerun the installer to obtain the desired toolkit version. Installing the shared tool preserves project pins; `update` explicitly migrates a project to that installed version without downloading another release:

```sh
agents-monitor update /path/to/my-project --dry-run
agents-monitor update /path/to/my-project
```

In Windows CMD/Cmder, from the project directory:

```bat
"%LOCALAPPDATA%\agents-monitor\bin\agents-monitor.cmd" update . --dry-run
"%LOCALAPPDATA%\agents-monitor\bin\agents-monitor.cmd" update .
```

The command preserves `PROJECT_CONFIG.md` byte for byte, including confirmed answers, languages, deferred decisions and surrounding notes. It never changes application source, tests, the application license, runtime bindings or the Git index. It makes no model call, starts no monitor, and runs no configured project verification commands. Existing supervision is not rebound or restarted. Use `agents-monitor doctor .` and `agents-monitor status .` to inspect prerequisites and observed supervision without starting models or creating a ledger.

New initializations record expected generated-file hashes in `.agents-monitor.json`. Update compares each current file against that baseline and the newly rendered file using the saved configuration:

| Local state | Migration behavior |
| --- | --- |
| Matches the original generated file | Update to the new generated content |
| Already matches the new content | Leave unchanged; supports retries |
| Customized, with no upstream change | Preserve the customization |
| Customized, with an upstream change | Report a conflict; write nothing |
| New generated path, absent locally | Create it and append its exact Git exclusion |
| Previously generated file deleted locally | Report a conflict instead of recreating it silently |
| Obsolete generated path | Retain it; never delete automatically |

Retired provider adapters that still exist require reconciliation before migration, so host-discoverable old adapters are not silently mixed with the new configuration. Move or remove those files explicitly after reviewing them. Other conflicts can be reconciled against the original and target snapshots. To deliberately retain a reviewed local file, repeat `--keep` for its exact project-relative path:

```sh
agents-monitor update . --dry-run --keep AGENTS.md
agents-monitor update . --keep AGENTS.md
```

This acknowledges that the local content should survive the upgrade; it does not merge new instructions into it. The file remains customized against the new baseline, and a future upstream change can conflict again. Unknown paths and missing files cannot be kept. Preserved adapters must still pass the static contract check. Any remaining conflict or validation error stops the migration without project writes.

Before applying changes, update validates the planned result in a temporary directory. It then backs up every file it will replace, including the old project record, under `.agent-runtime/toolkit-updates/<id>/`, with a manifest identifying new paths and the source/target versions. It appends missing `.gitignore` exclusions, writes only safe planned changes, validates the resulting adapters, and updates the version record last. An interrupted write can leave some generated files updated with the old pin still present; inspect the reported backup and retry. Backups are retained and never automatically removed or restored. A successful rerun reports `up_to_date` without another backup. Dry runs create no project files, backups or version changes.

Legacy projects without generated-file hashes need their original installed snapshot to reconstruct the baseline from its verified renderer and saved answers. The command searches retained installed versions automatically. If the snapshot was moved, supply it explicitly:

```sh
agents-monitor update . --from-snapshot /path/to/original/snapshot --dry-run
agents-monitor update . --from-snapshot /path/to/original/snapshot
```

The older snapshot must have a valid `TOOLKIT.json` matching the project's content hash. Its renderer runs in an isolated temporary directory without project code or configured commands. A missing, edited or mismatched snapshot cannot be used to guess a baseline. Legacy preferences changed since original generation may produce conservative conflicts requiring review. Incomplete or invalid saved configuration must be reconciled before migration; update does not invent missing choices. Once migrated, the project records its baseline and no longer needs the older snapshot for subsequent updates. Unrecorded projects can explicitly enroll shared tooling through `adopt` below. Adoption records the current shared baseline without claiming a historical toolkit origin or full-project initialization.

## Start the Next Project Step Automatically

Initialization and project updates create a portable `scripts/start_agent.py` and `start-codex.cmd` / `start-claude.cmd` for the selected providers, including quick setups whose specialist runtime decisions remain pending. From Windows CMD/Cmder, open the interactive client through the corresponding project shortcut:

```bat
start-codex.cmd
start-claude.cmd
```

In PowerShell use `./start-codex.cmd` or `./start-claude.cmd`. These shortcuts require the Windows Python launcher (`py -3`). They locate their project from the shortcut path, so they also work when the project is moved or opened from another directory. The portable startup script and its adjacent `project_configuration.py` parser do not import the shared toolkit. Keep both generated files together.

The installed command works across platforms:

```sh
agents-monitor start codex
agents-monitor start claude --target /path/to/project
agents-monitor start codex --dry-run
```

Alternatively use `python3 scripts/start_agent.py codex` (or `py -3 scripts/start_agent.py claude` on Windows). Install the selected provider CLI separately and make it available on PATH. The launcher excludes project-local commands from provider lookup to avoid recursively invoking wrappers. It runs in the project directory, keeps the session attached to the terminal, and returns the native client's exit code.

The client receives an initial instruction to read `AGENTS.md`, `PROJECT_CONFIG.md` and the Claude bridge where applicable; respect both language preferences; reconcile any recovery checkpoint with current work; and continue the next authorized step. It asks one necessary question if a pending decision blocks progress. After session context initialization and before the next task, it offers to start the monitor and guardian workflow according to the supervision preference below. The launch itself does not authorize delegation, Git publication, model changes, automatic approvals or monitoring. Specialist adapters continue to require their confirmed runtime settings. The client itself determines the next step from project evidence; the launcher does not claim that a file's existence establishes approval or completed verification.

### Supervision Offer in the Chat

The LLM asks the supervision question in the saved chat language after loading project context, rather than adding another required installer/wizard question. It offers Yes (enable for this project), No (keep disabled), and Later (ask next session). It waits for an explicit answer and records `answers.supervision_startup` in `PROJECT_CONFIG.md` while preserving other choices and notes.

| Saved value | Next session behavior |
| --- | --- |
| Missing, null or `later` | Ask once after context initialization |
| `ask` | Ask once per new session; a session answer does not implicitly change this policy |
| `enabled` | Reuse consent and check prerequisites before launching supported supervision |
| `disabled` | Continue without the offer or launch until the user changes the choice |

The generated [supervision startup guide](supervision-startup.md) explains preflight, explicit account/policy configuration and honest status reporting. The [operations guide](project-operations.md) documents managed watcher commands, recovery and troubleshooting. Consent does not grant Git, model, delegation or additional runtime authority. Missing settings remain pending, and the installed `supervision start/status/stop` commands own a persistent watcher with an identity, heartbeat, log and cooperative stop request. The guardian is a controller/launcher workflow, not a second autonomous model daemon; the already open native client is not automatically adopted. Only registered launches receive guardian enforcement. No/later permits the next otherwise authorized task to continue. This behavior is delivered through instructions to the LLM; the Python starter itself never launches monitoring.

Both clients document an initial prompt argument for interactive sessions: [Codex CLI reference](https://developers.openai.com/codex/cli/reference/) and [Claude CLI reference](https://code.claude.com/docs/en/cli-reference). These entry points use that supported mechanism. Opening the bare provider command or an IDE window does not execute the toolkit launcher; use the project shortcut or `agents-monitor start` to submit the automatic first turn. No global aliases, shell profiles or hook settings are changed. Claude's documented [SessionStart initialUserMessage](https://code.claude.com/docs/en/hooks#sessionstart-decision-control) applies to other specified surfaces and is not used to promise an automatic first turn in the interactive terminal.

`--dry-run` previews the command and initial instruction without opening a client, writing files or making a model call. Initialization and update themselves still start no session. Existing projects receive the startup files through the [update workflow](#update-an-initialized-project); customized startup files are subject to the same baseline/conflict rules as other toolkit files.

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
| `2` | Missing answers, reconciliation required, or doctor reports attention needed |

Standalone-bootstrap tests also exercise real local Git downloads, branch/tag selection, quoted installation paths, failed downloads, preserved existing commands, download cleanup and installer dry runs. POSIX commands execute through a real shell; PowerShell payload quoting is checked separately when that shell is unavailable. The CMD test runs through `cmd.exe` on Windows, including delayed expansion and literal environment-variable syntax in paths; elsewhere it executes the exact generated Python payload without claiming native CMD validation.

The low-level initializer retains its existing commands and behavior. Installed-command tests cross process boundaries, initialize empty/existing projects, move the download, resume partial answers, preserve edits, exercise dry runs and snapshot version pins, validate generated adapters, and load guardian help without a ledger or model call.

```sh
python3 -m unittest discover -s test -p test_toolkit_installation.py -v
python3 -m unittest discover -s test -p test_remote_installation.py -v
python3 scripts/validate_adapters.py
python3 -m unittest discover -s test -v
```

## Portable Preferences and Releases

Use `agents-monitor export-config . --output /private/path/preferences.json` before moving to another machine. Install the toolkit there, clone the application and run `agents-monitor import-config . --input /private/path/preferences.json`. Both commands support `--dry-run`; import refuses to replace existing saved configuration. The profile includes confirmed identity, languages, tool/runtime choices and verification descriptions. It excludes approval policies, Git/delegation/cost authority, account bindings, monitor/compaction state and supervision consent. Review prose for private information before sharing it. Missing authority remains pending on the destination.

`agents-monitor --version` reports the human release, compatibility generation and exact immutable content hash. Stable bootstrap commands select `release/v1.5.0`; use `--print-command --ref main` explicitly for development. Project migration always remains explicit, even for documentation-only hash changes. See [release policy](releases.md).

`AGENTS_MONITOR_DATA_DIR` selects a separate user-data prefix and its `bin` directory when explicit installation paths are absent. Tests and validation use temporary values instead of changing a user's home or consulting their real installation. Explicit `--prefix` and `--bin-dir` remain available.

Retained file replacements are stored in `.agents-monitor-recovery/` beside their destination. The generated `.gitignore` ignores this name at every depth. Storage must support hard links; unsupported filesystems fail safely and retain the displaced original. Recovery data can contain private configuration; do not publish it. Use the [recovery commands](project-operations.md#recover-file-replacements) before manually cleaning it up.

## Gitflow and Independent Change Review

Newly initialized projects receive [Gitflow instructions](git-workflow.md) and the `code-reviewer` role for both selected providers. Every change requires durable review comments, current documentation, and an independent PASS with no unresolved findings before integration. Initialization creates no branches or host protections and grants no extra Git/delegation authority. Existing projects receive the files through explicit `agents-monitor update .`; saved configuration and custom files remain protected. Explicit runtime profiles must confirm the new role settings before generation; guardian routes and compaction thresholds are configured separately, never inferred for saved projects.

## Adopt a Manually Imported Project

Starting with 1.5.0, enroll an existing project whose tooling was copied manually:

```sh
agents-monitor adopt . --dry-run
agents-monitor adopt .
agents-monitor update . --dry-run
agents-monitor update .
```

Adoption requires an existing readable `PROJECT_CONFIG.md` and project instructions. It preserves configuration bytes, custom answer keys, notes and authority. It interprets only known settings; unknown project keys remain opaque and are reported, never executed or rewritten. Saved provider selection and runtime settings must be explicit and valid; missing choices return questions without writes. Adoption does not ask for languages because it does not author project instructions or documents; existing language instructions continue to govern.

Existing files are preserved, including custom role bodies and wrappers; missing shared files may be created. Static adapter validation must pass on the planned preserved result before any write. Adoption records the current canonical shared baseline, not the custom local contents as upstream and not a guessed historical version. Conflicting or invalid adapters require reconciliation; repeated adoption cannot replace an existing project record.

The record uses schema 2 with `mode: adopted`. Older clients reject it rather than incorrectly treating shared tooling as a fully initialized project. Use 1.5.0 or later for adopted updates; installer compatibility remains generation 1. Existing fully initialized schema 1 records retain their full-scaffold migration behavior.

Future `update` operations manage only shared agent contracts, documentation/runtime guides, the static validator, the toolkit license and selected provider wrappers. They leave `AGENTS.md`, `CLAUDE.md`, application README, designs, source, tests, project-specific import records, starter files and all configuration project-owned. Custom shared files are preserved when upstream is unchanged; simultaneous local/upstream edits, local deletion or retired adapters require reconciliation and support the normal explicit `--keep` workflow. This scope does not automatically add a workflow bridge to customized project instructions. Read the shared contract or add a separately reviewed project-specific bridge when adopting its policies.

Adoption uses the normal backup/recovery mechanism, appends exact exclusions, writes the project record last and makes no Git, model, device or monitor calls. Dry runs do not create the record, backups or files. If enrollment is interrupted before the record exists, inspect the backup and repeat `adopt`; after it exists, use `update`. Self-update never enrolls or migrates projects automatically. `status` can inspect adopted projects while still reporting unresolved full-project setup choices; adoption does not assert completed project configuration or activate supervision.
