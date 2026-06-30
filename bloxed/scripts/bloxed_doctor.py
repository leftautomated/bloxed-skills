#!/usr/bin/env python3
"""Inspect a Roblox project and print a compact Bloxed context report."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path
from typing import Any


TOOL_FILES = {
    "rojo_projects": ["*.project.json", "default.project.json"],
    "aftman": ["aftman.toml"],
    "foreman": ["foreman.toml"],
    "wally": ["wally.toml", "wally.lock"],
    "selene": ["selene.toml"],
    "stylua": ["stylua.toml", ".stylua.toml"],
    "luau_lsp": [".luaurc"],
    "node": ["package.json"],
    "typescript": ["tsconfig.json"],
    "places": ["*.rbxl", "*.rbxlx"],
}

EXECUTABLES = [
    "rojo",
    "aftman",
    "wally",
    "selene",
    "stylua",
    "lune",
    "luau-lsp",
    "npm",
    "pnpm",
    "bun",
]

SERVICE_HINTS = [
    "ServerScriptService",
    "ReplicatedStorage",
    "StarterPlayer",
    "StarterPlayerScripts",
    "StarterGui",
    "ServerStorage",
    "ReplicatedFirst",
    "Workspace",
]


def rel(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def find_patterns(root: Path, patterns: list[str], limit: int) -> list[str]:
    seen: set[Path] = set()
    results: list[str] = []
    for pattern in patterns:
        for path in root.rglob(pattern):
            if any(part in {".git", "node_modules", ".aftman", ".lune"} for part in path.parts):
                continue
            if path not in seen:
                seen.add(path)
                results.append(rel(path, root))
            if len(results) >= limit:
                return sorted(results)
    return sorted(results)


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def summarize_rojo(root: Path, files: list[str]) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for file_name in files[:5]:
        data = read_json(root / file_name)
        if not isinstance(data, dict):
            summaries.append({"file": file_name, "valid_json": False})
            continue
        tree = data.get("tree")
        services: list[str] = []
        if isinstance(tree, dict):
            for key, value in tree.items():
                if key in SERVICE_HINTS:
                    services.append(key)
                elif isinstance(value, dict) and value.get("$className") in SERVICE_HINTS:
                    services.append(str(value.get("$className")))
        summaries.append(
            {
                "file": file_name,
                "valid_json": True,
                "name": data.get("name"),
                "servePlaceIds": data.get("servePlaceIds"),
                "services": sorted(set(services)),
            }
        )
    return summaries


def package_scripts(root: Path, limit: int) -> tuple[dict[str, str], int]:
    package_json = root / "package.json"
    data = read_json(package_json)
    if not isinstance(data, dict):
        return {}, 0
    scripts = data.get("scripts")
    if not isinstance(scripts, dict):
        return {}, 0
    sorted_scripts = [(str(k), str(v)) for k, v in sorted(scripts.items())]
    return dict(sorted_scripts[:limit]), len(sorted_scripts)


def directory_hints(root: Path) -> list[str]:
    candidates = [
        "src",
        "src/server",
        "src/client",
        "src/shared",
        "server",
        "client",
        "shared",
        "tests",
        "test",
    ]
    return [candidate for candidate in candidates if (root / candidate).exists()]


def build_report(root: Path, limit: int) -> dict[str, Any]:
    files = {key: find_patterns(root, patterns, limit) for key, patterns in TOOL_FILES.items()}
    scripts, script_count = package_scripts(root, limit)
    return {
        "root": str(root),
        "files": files,
        "executables": {name: shutil.which(name) for name in EXECUTABLES},
        "rojo": summarize_rojo(root, files["rojo_projects"]),
        "package_scripts": scripts,
        "package_scripts_count": script_count,
        "directories": directory_hints(root),
    }


def print_markdown(report: dict[str, Any]) -> None:
    print("# Bloxed Project Doctor")
    print()
    print(f"- Root: `{report['root']}`")
    print()

    print("## Detected Files")
    for key, values in report["files"].items():
        if values:
            joined = ", ".join(f"`{value}`" for value in values)
            print(f"- {key}: {joined}")
    if not any(report["files"].values()):
        print("- No Roblox tool manifests or place files found.")
    print()

    print("## Tool Availability")
    for name, path in report["executables"].items():
        status = f"`{path}`" if path else "not found"
        print(f"- {name}: {status}")
    print()

    if report["rojo"]:
        print("## Rojo Summary")
        for item in report["rojo"]:
            if not item.get("valid_json"):
                print(f"- `{item['file']}`: invalid JSON")
                continue
            services = ", ".join(item.get("services") or []) or "no service hints found"
            print(f"- `{item['file']}`: name={item.get('name')!r}, services={services}")
        print()

    if report["package_scripts"]:
        print("## Package Scripts")
        total = int(report.get("package_scripts_count", len(report["package_scripts"])))
        shown = len(report["package_scripts"])
        if total > shown:
            print(f"Showing {shown} of {total} scripts.")
            print()
        for name, command in report["package_scripts"].items():
            print(f"- `{name}`: `{command}`")
        print()

    if report["directories"]:
        print("## Directory Hints")
        for directory in report["directories"]:
            print(f"- `{directory}`")
        print()

    print("## Suggested Next Steps")
    if report["files"]["rojo_projects"]:
        print("- Inspect the Rojo project mapping before adding or moving scripts.")
    else:
        print("- Decide whether this should be a Studio-first or Rojo/file-based project.")
    if report["files"]["aftman"]:
        print("- Use the pinned Aftman toolchain where possible.")
    if report["files"]["selene"] or report["files"]["stylua"]:
        print("- Run the configured Luau lint/format checks before finalizing.")
    if report["package_scripts"]:
        print("- Prefer existing package scripts for validation.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect a Roblox project for Bloxed workflow routing.")
    parser.add_argument("root", nargs="?", default=os.getcwd(), help="Project root to inspect.")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of Markdown.")
    parser.add_argument("--limit", type=int, default=20, help="Maximum files per detected category.")
    args = parser.parse_args()

    root = Path(args.root).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        parser.error(f"root is not a directory: {root}")

    report = build_report(root, max(1, args.limit))
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print_markdown(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
