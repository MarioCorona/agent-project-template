<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Private Upstream and Public Publication

The public repository is `https://github.com/MarioCorona/agent-project-template`. Maintainers keep a separate private upstream. Its address and maintainer-only configuration are not part of the public export. Filtering changes commit identifiers; these are not interchangeable Git mirrors.

## Maintainer Workflow

Push source changes only to the private upstream. Never send private branches to GitHub directly or configure a full mirror or dual push. Integrate public contributions into the private source deliberately before preparing the next export; blindly merging the filtered history would mix the two lineages.

Private configuration lives under `.gitea/`:

- `distribution.json` declares optional private distribution host aliases. Without it, the installer uses GitHub.
- `public-export.json` declares the public destination, exact published branches, excluded root paths, historical text replacements and forbidden markers.

The entire directory is removed from every exported commit, including these settings and the private README/installation guide. Runtime backups under `.agent-runtime/` are also excluded. The public clone intentionally lacks the private publication policy.

Prepare a new export from a clean, committed private checkout:

```sh
python3 scripts/export_public.py --output /private/path/publication
```

Preparation captures current public references and backs up the old public history. It reconstructs trees and commits in an isolated repository, removes excluded paths at every revision, applies configured text replacements to blobs and messages, preserves author/committer identities and dates, and scans all reachable output objects and paths for forbidden markers. It refuses unknown destination refs, malformed settings and modified signed commits. It never rewrites source branches.

Review the report and clone the prepared `public.git` locally to run tests and documentation checks. The private manifest records source/export mappings and backups; never commit or publish it. Publish exactly that reviewed export:

```sh
python3 scripts/export_public.py --prepared /private/path/publication --publish
```

Publishing revalidates the policy, source refs, output refs and privacy scan. An atomic push uses exact force-with-lease values captured during preparation; concurrent destination changes block publication. Exports with an unchanged policy are deterministic. A source fast-forward produces a public fast-forward, while historical cleanup or policy changes can require an explicitly reviewed rewrite. Only configured branches are published; new private branches are not automatically included. Unexpected destination branches or tags require review rather than silent deletion.

Keep backups until verification succeeds. Recheck public refs and scan a fresh public clone. Filtering cannot erase existing third-party clones, forks, caches or internal hosting references. If old data remains accessible, request review through the hosting provider's support options; do not promise complete internet erasure.

## Documentation and Installation

The root README, shared installation guide, `.github/README.md` and generated GitHub guide use public GitHub commands. The documentation generator creates private views only when local distribution configuration exists:

```sh
python3 scripts/render_host_docs.py
python3 scripts/render_host_docs.py --check
python3 scripts/install.py --print-command --host github
```

Explicit private host aliases can be retained in installed snapshot metadata. Neither that local runtime state nor private source configuration is published. The upstream owner must separately set its repository visibility to private and authorize collaborators; filtering GitHub does not change upstream access permissions.
