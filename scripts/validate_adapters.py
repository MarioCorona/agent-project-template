#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mario Corona
# SPDX-License-Identifier: MIT
"""Check the repository's adapter contract without launching model sessions."""

import argparse
import json
from pathlib import Path
import sys
import tomllib


ROLES = {
    "requirements-analyst", "requirements-auditor",
    "hld-architect", "hld-auditor", "lld-architect", "lld-auditor",
    "implementer", "tester", "mutation-tester", "code-reviewer",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_frontmatter(path):
    """Read our flat scalar header; native Claude validation checks full YAML."""
    text = path.read_text()
    require(text.startswith("---\n"), f"{path}: missing opening frontmatter")
    header, separator, body = text[4:].partition("\n---\n")
    require(bool(separator), f"{path}: missing closing frontmatter")
    fields = {}
    for line in header.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition(":")
        require(bool(separator) and key == key.strip(), f"{path}: unsupported header line")
        require(key not in fields, f"{path}: duplicate {key}")
        value = value.strip()
        require(bool(value), f"{path}: empty {key}")
        if value.startswith('"'):
            value = json.loads(value)
        else:
            require(not value.startswith(("[", "{", "'", "|", ">", "&", "*", "!", "%", "@")) and ": " not in value, f"{path}: unsupported scalar; use a JSON-quoted string")
        fields[key] = value
    return fields, body.strip()


def validate(target, shared, project=False, providers=None):
    providers = {"codex", "claude"} if providers is None else set(providers)
    require(providers <= {"codex", "claude"}, "Unknown provider")
    directories = {"codex": (target / ".codex/agents", ".toml"), "claude": (target / ".claude/agents", ".md")}
    for provider in providers:
        directory, suffix = directories[provider]
        actual = {p.stem for p in directory.glob(f"*{suffix}")}
        require(ROLES <= actual if project else actual == ROLES, f"{directory}: expected every required role; found {sorted(actual)}")
    for name in ("README.md", "runtime-policy.md"):
        require((shared / name).is_file(), f"missing shared instructions: {shared / name}")
    for role in sorted(ROLES):
        loaded = {}
        if "codex" in providers:
            directory, suffix = directories["codex"]
            fields = tomllib.loads((directory / f"{role}{suffix}").read_text())
            require(set(fields) <= {"name", "description", "developer_instructions", "model", "model_reasoning_effort"}, f"{role}: unexpected Codex fields")
            require(isinstance(fields.get("developer_instructions"), str), f"{role}: missing Codex instructions")
            loaded["Codex"] = (fields, fields["developer_instructions"].strip())
            for key in ("model", "model_reasoning_effort"):
                if key in fields:
                    require(isinstance(fields[key], str) and bool(fields[key].strip()), f"{role}: invalid {key}")
        if "claude" in providers:
            directory, suffix = directories["claude"]
            fields, body = read_frontmatter(directory / f"{role}{suffix}")
            require(set(fields) <= {"name", "description", "tools", "model", "effort"}, f"{role}: unexpected Claude fields")
            require(isinstance(fields.get("tools"), str), f"{role}: tools must be a comma-separated string")
            tools = {part.strip() for part in fields["tools"].split(",")}
            expected = {"Read", "Grep", "Glob", "Write", "Bash"}
            if not role.endswith("auditor") and role not in {"mutation-tester", "code-reviewer"}:
                expected.add("Edit")
            require(tools == expected, f"{role}: unexpected Claude tool surface")
            loaded["Claude"] = (fields, body)
        for provider, (fields, body) in loaded.items():
            for key in ("name", "description"):
                require(isinstance(fields.get(key), str) and bool(fields[key].strip()), f"{role}: missing {provider} {key}")
            require(fields["name"] == role, f"{role}: mismatched {provider} name")
            for name in ("AGENTS.md", "PROJECT_CONFIG.md", "docs/agents/README.md", f"docs/agents/{role}.md", "docs/agents/runtime-policy.md", "docs/documentation-rules.md"):
                require(name in body, f"{role}: missing instruction reference {name}")
                if project:
                    require((target / name).is_file(), f"{role}: unresolved project reference {name}")
        require((shared / f"{role}.md").is_file(), f"{role}: missing shared role body")
        if len(loaded) == 2:
            codex, claude = loaded["Codex"], loaded["Claude"]
            require(codex[1] == claude[1], f"{role}: provider instruction bodies differ")
            require(codex[0]["description"] == claude[0]["description"], f"{role}: descriptions differ")
    return len(ROLES) * len(providers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="Validate an initialized project's adapters and shared paths")
    parser.add_argument("--providers", nargs="*", choices=("codex", "claude"), help="Providers to validate; defaults to both")
    args = parser.parse_args()
    repository = Path(__file__).resolve().parents[1]
    target = args.project.resolve() if args.project else repository / "templates"
    shared = target / "docs/agents" if args.project else repository / "agents"
    try:
        count = validate(target, shared, project=bool(args.project), providers=args.providers)
    except (OSError, ValueError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(f"PASS: {count} adapters, matching provider instructions, and shared role references")
    print("Static contract check only; native discovery, account access, and model execution are separate checks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
