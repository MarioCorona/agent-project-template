<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Repository Hosting and Synchronization

The canonical repository is Gitea at `https://github.com/MarioCorona/agent-project-template`. The GitHub replica is `https://github.com/MarioCorona/agent-project-template`. Both carry the same Git history, branches and tags. Continue integrating changes in Gitea; GitHub is the publication replica. Issues, pull requests and other service metadata are not synchronized by Git pushes.

## Current Checkout

This maintainer checkout keeps Gitea as `origin` for fetches and has two explicit `origin` push URLs: its existing Gitea address and `git@github.com:MarioCorona/agent-project-template.git`. A separate `github` remote provides direct access to the replica. Verify local configuration before relying on it:

```sh
git remote -v
git config --get-all remote.origin.pushurl
git push origin main
```

The push sends the selected branch to both destinations. This is local Git configuration, not a server-side mirror, and it is not inherited by another clone. It does not force updates, delete remote branches or mirror unselected branches automatically. Push a new branch or tag explicitly when publishing it.

The two server writes are not atomic. Inspect both push results and compare remote references before reporting publication complete:

```sh
git ls-remote --heads --tags origin
git ls-remote --heads --tags github
```

If one destination fails, preserve the successful push, resolve the failure and retry the same references. Do not force-push to conceal divergence or rewrite existing history. GitHub SSH authentication and host-key verification must work on each publishing machine; verify host keys against the [official GitHub fingerprints](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints).

## Server-Side Gitea Mirror

To synchronize changes pushed from any machine, configure an authenticated push mirror in the Gitea repository's **Settings → Repository → Mirror Settings**:

- Remote URL: `https://github.com/MarioCorona/agent-project-template.git`.
- Authorization username: `MarioCorona`.
- Authorization password: a GitHub access token authorized to write this repository; enter it directly in Gitea, never in project files or chat.
- Enable **Sync when commits are pushed** and select an appropriate periodic synchronization interval.
- Add the push mirror, run **Synchronize Now**, and inspect its result and the remote references.

The [Gitea mirror guide](https://docs.gitea.com/usage/repository/repo-mirror/) documents the supported authentication and permissions. Its built-in push mirror uses HTTPS. A push mirror can overwrite the destination, so GitHub must remain a replica with changes integrated through Gitea. Administrative Gitea access and mirror credentials are needed separately from Git SSH push access. The local dual-push configuration does not prove that the server-side mirror is enabled.

Once server-side synchronization has been observed working, a checkout can return to pushing only to its canonical `origin` URL:

```sh
git config --unset-all remote.origin.pushurl
```

Keep the existing fetch URL and verify it still identifies Gitea before using this command. Other clones can then push to Gitea normally and rely on the server's verified mirror configuration.

## Installation Sources

Repository homepages use generated host views: `.gitea/README.md` keeps Gitea commands and `.github/README.md` uses GitHub commands with links to `docs/installation-github.md`. The root README and `docs/installation.md` are canonical sources and remain a compatible Gitea fallback. GitHub selects `.github/README.md`; newer Gitea versions prefer `.gitea/README.md`, while older versions can use the root README. See [GitHub README precedence](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes) and [Gitea README discovery](https://github.com/go-gitea/gitea/pull/38532).

Regenerate the views after editing either canonical source, and check them before publishing:

```sh
python3 scripts/render_host_docs.py
python3 scripts/render_host_docs.py --check
```

All views are committed identically on both hosts; no host-specific branch or rewritten history is needed. The installed payload includes both installation guides but not the host homepage directories. Direct Markdown code blocks cannot detect a browser host; the guides expose explicit links to switch editions.

The command generator also recognizes a checkout's known public GitHub/Gitea `origin` and records the source in installed snapshot metadata. Unknown origins, archives and older snapshots retain the public Gitea fallback without exposing private hosts or credentials. To select a source explicitly, run:

```sh
python3 scripts/install.py --print-command --repository https://github.com/MarioCorona/agent-project-template.git
python3 scripts/install.py --print-command --shell cmd --repository https://github.com/MarioCorona/agent-project-template.git
python3 scripts/install.py --print-command --host github
python3 scripts/install.py --print-command --host gitea
```

Toolkit content hashes and consuming-project version pins retain their existing meaning across both hosts.
