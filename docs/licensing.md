<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Licensing

The toolkit's original code, tests, documentation, role instructions, provider adapters, templates and examples are licensed under the [MIT License](../LICENSE), copyright 2026 Mario Corona. SPDX identifiers record that license in each authored source file. Formats that cannot carry comments, including JSON examples, use adjacent `.license` files instead of changing their data schema. Retain those sidecars with redistributed examples.

## Distribution

Every installed toolkit snapshot includes the complete root `LICENSE`, with its copyright, permission notice and warranty disclaimer. The installer verifies and records it as part of the snapshot's content identity. Source downloads and archives must include that file as well. Preserve any separately identified third-party notices when incorporating external material; a reference to another product does not license that product or its services under this project's MIT terms.

The source validator checks the root MIT notice and per-file identifiers:

```sh
python3 scripts/validate_licenses.py
```

This checks the toolkit source or an installed toolkit snapshot, not the license of an independently developed consuming application.

## Generated Projects

Initialization copies the full toolkit notice to `docs/licenses/agents-monitor/LICENSE`. Reused templates, documentation, role instructions, adapters and the adapter validator retain their SPDX notices. A newly generated `PROJECT_CONFIG.md` embeds the full notice in an HTML comment so that partial configuration remains self-contained before file generation completes. Existing project notes and configuration are preserved.

The toolkit's MIT license applies to the reused toolkit material; it does not automatically select a license for independently authored application code. The consuming project's owner chooses its own application license and may add notices for its own contributions, while retaining the applicable notices for copied toolkit material. Initialization never creates or overwrites the application's root `LICENSE`.

On an existing project, the namespaced notice follows the same preservation rules as other generated files: identical content remains unchanged, differing existing content is reported for reconciliation, and symlinked destinations are rejected. No source or licensing preference from a consuming project is silently replaced.
