<!--
SPDX-FileCopyrightText: 2026 Mario Corona
SPDX-License-Identifier: MIT
-->

# Project Configuration

## Saved Initialization Answers

The managed JSON block is the authoritative configuration. Preserve other notes; reconcile legacy summaries when their meaning conflicts with these answers. Null or missing values are unanswered. Record prose in the selected documentation language. Chat and documentation languages are independent; English is the default until a choice is confirmed. Preferences may change at any time.

Quick setup confirms languages, name, purpose and assistant tools. List intentionally postponed optional choices in `deferred_decisions` and leave their answers null. These pending choices grant no approval, Git, delegation, cost or runtime authority. Resolve them when dependent work needs them, or review them with `agents-monitor init --advanced`. Agree on verification checks before claiming completion.

<!-- agent-project-config:start -->
```json
{
  "schema_version": 1,
  "answers": {
    "deferred_decisions": [],
    "chat_language": null,
    "documentation_language": null,
    "name": null,
    "purpose": null,
    "scope": null,
    "project_type": null,
    "technologies": null,
    "deferred_technologies": null,
    "hld_approval": null,
    "hld_criteria": null,
    "lld_approval": null,
    "lld_criteria": null,
    "verification_checks": null,
    "branch_policy": null,
    "commit_policy": null,
    "push_policy": null,
    "native_tools": null,
    "runtime_profile": null,
    "runtime_settings": null,
    "delegation_scope": null,
    "cost_policy": null,
    "supervision_startup": null,
    "guardian_routing": null,
    "guardian_monitor": null,
    "guardian_compaction": null
  }
}
```
<!-- agent-project-config:end -->
