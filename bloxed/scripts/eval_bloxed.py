#!/usr/bin/env python3
"""Deterministic evals for the Bloxed skill package."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


CASES = [
    {
        "id": "new_game_simulator",
        "prompt": "Build a Roblox simulator game with pets, upgrades, saving, and a first playable loop.",
        "intent": "bloxed:new-game",
        "refs": ["game-design.md", "tooling-projects.md", "architecture.md", "validation-loops.md"],
    },
    {
        "id": "datastore_feature",
        "prompt": "Add safe player inventory saving with DataStores and schema migration.",
        "intent": "bloxed:feature",
        "refs": ["architecture.md", "subsystems.md", "validation-loops.md"],
    },
    {
        "id": "remote_security_review",
        "prompt": "Security review the RemoteEvents for currency exploits and purchase duplication.",
        "intent": "bloxed:security",
        "refs": ["architecture.md", "subsystems.md", "validation-loops.md"],
    },
    {
        "id": "studio_mcp_debug",
        "prompt": "Use Studio MCP to inspect Explorer, run a playtest, and debug this broken LocalScript.",
        "intent": "bloxed:debug",
        "refs": ["studio-mcp.md", "validation-loops.md"],
    },
    {
        "id": "persona_playtest",
        "prompt": "Playtest like a bored kid and a speedrunner. Quit mid reward and check progress on rejoin.",
        "intent": "bloxed:playtest",
        "refs": ["playtest.md", "studio-mcp.md", "validation-loops.md"],
    },
    {
        "id": "performance_pass",
        "prompt": "Players report lag around NPC pathfinding and particle effects; profile and optimize it.",
        "intent": "bloxed:performance",
        "refs": ["subsystems.md", "studio-mcp.md", "validation-loops.md"],
    },
    {
        "id": "icon_asset_generation",
        "prompt": "Create matching transparent Roblox UI icons from these reference images and keep the same dimensions.",
        "intent": "bloxed:asset",
        "refs": ["subsystems.md", "validation-loops.md"],
    },
    {
        "id": "rojo_sync_setup",
        "prompt": "Set up Rojo serve, plugin sync, sourcemaps, and a multi-place project file layout.",
        "intent": "bloxed:rojo",
        "refs": ["rojo-workflows.md", "tooling-projects.md", "validation-loops.md"],
    },
    {
        "id": "observability_traceability",
        "prompt": "Make inventory save failures traceable across RemoteEvents, DataStores, Error Report, and live dashboards.",
        "intent": "bloxed:observability",
        "refs": ["observability-external-services.md", "architecture.md", "validation-loops.md"],
    },
    {
        "id": "external_backend_decision",
        "prompt": "Should this Roblox game connect to an external Postgres database for inventory and moderation dashboards?",
        "intent": "bloxed:external",
        "refs": ["observability-external-services.md", "current-docs.md", "architecture.md"],
    },
    {
        "id": "current_api_lookup",
        "prompt": "What is the current Roblox API for deprecated BodyVelocity replacements?",
        "intent": "bloxed:docs",
        "refs": ["current-docs.md"],
    },
    {
        "id": "ship_release",
        "prompt": "Prepare this Roblox game for publishing with rollback, monetization checks, and launch validation.",
        "intent": "bloxed:ship",
        "refs": ["game-design.md", "subsystems.md", "validation-loops.md"],
    },
]


REQUIRED_DESCRIPTION_TERMS = [
    "Roblox Studio",
    "Luau",
    "Rojo",
    "Rojo serve/build/sourcemaps",
    "DataStores",
    "remotes",
    "icons",
    "image assets",
    "monetization",
    "Open Cloud",
    "HttpService",
    "observability",
    "external services",
    "performance",
    "security",
    "playtesting",
    "player personas",
]

REQUIRED_DOC_URLS = [
    "https://create.roblox.com/docs/llms.txt",
    "https://create.roblox.com/docs/reference/engine/llms.txt",
    "https://create.roblox.com/docs/cloud/llms.txt",
    "https://create.roblox.com/docs/reference/engine/deprecated.md",
    "https://create.roblox.com/docs/en-us/cloud-services/data-stores-vs-memory-stores",
    "https://create.roblox.com/docs/en-us/cloud-services/http-service",
    "https://create.roblox.com/docs/en-us/cloud-services/secrets",
    "https://create.roblox.com/docs/en-us/cloud-services/data-stores/observability",
    "https://create.roblox.com/docs/en-us/cloud-services/memory-stores/observability",
    "https://create.roblox.com/docs/en-us/production/analytics",
    "https://create.roblox.com/docs/en-us/production/analytics/event-types",
    "https://create.roblox.com/docs/en-us/production/analytics/error-report",
    "https://rojo.space/docs/v7/",
    "https://rojo.space/docs/v7/getting-started/installation/",
    "https://rojo.space/docs/v7/project-format/",
    "https://rojo.space/docs/v7/sync-details/",
    "https://rojo.space/docs/v7/workflows/",
    "https://developers.openai.com/codex/skills",
    "https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices",
]

REQUIRED_README_SNIPPETS = [
    "npx skills add leftautomated/bloxed-skills --skill bloxed",
    "npx skills add leftautomated/bloxed-skills --skill bloxed -g -a codex -y",
    "npx skills add https://github.com/leftautomated/bloxed-skills --skill bloxed",
    "npx skills add . --list",
    "npx skills update bloxed -y",
    "npx skills update bloxed -g -y",
    "python3 bloxed/scripts/eval_bloxed.py bloxed",
]


@dataclass
class Result:
    name: str
    ok: bool
    detail: str


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_frontmatter(skill_md: str) -> dict[str, str]:
    match = re.match(r"^---\n(.*?)\n---\n", skill_md, re.DOTALL)
    if not match:
        return {}
    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    return fields


def parse_router(skill_md: str) -> dict[str, str]:
    router: dict[str, str] = {}
    for line in skill_md.splitlines():
        match = re.match(r"^\|\s*`(bloxed:[^`]+)`\s*\|\s*([^|]+)\|", line)
        if match:
            router[match.group(1)] = match.group(2)
    return router


def linked_reference_files(skill_md: str) -> set[str]:
    return set(re.findall(r"\[references/([^)\]]+\.md)\]\(references/[^)\]]+\.md\)", skill_md))


def result(name: str, ok: bool, detail: str) -> Result:
    return Result(name=name, ok=ok, detail=detail)


def check_metadata(skill_dir: Path, skill_md: str) -> list[Result]:
    fields = parse_frontmatter(skill_md)
    description = fields.get("description", "")
    checks = [
        result("frontmatter.name", fields.get("name") == "bloxed", "name is bloxed"),
        result("frontmatter.description", bool(description), "description is present"),
        result("no.todo", "TODO" not in skill_md, "SKILL.md has no TODO placeholders"),
    ]
    for term in REQUIRED_DESCRIPTION_TERMS:
        checks.append(
            result(
                f"description.term.{term}",
                term.lower() in description.lower(),
                f"description mentions {term}",
            )
        )

    openai_yaml = read(skill_dir / "agents" / "openai.yaml")
    checks.append(
        result(
            "openai.default_prompt",
            "Use $bloxed" in openai_yaml,
            "default prompt explicitly invokes $bloxed",
        )
    )
    return checks


def check_router_and_refs(skill_dir: Path, skill_md: str) -> list[Result]:
    router = parse_router(skill_md)
    checks: list[Result] = []
    for case in CASES:
        intent = case["intent"]
        refs = case["refs"]
        router_text = router.get(intent, "")
        checks.append(result(f"case.{case['id']}.intent", intent in router, f"{intent} exists"))
        for ref_name in refs:
            checks.append(
                result(
                    f"case.{case['id']}.ref.{ref_name}",
                    ref_name in router_text and (skill_dir / "references" / ref_name).exists(),
                    f"{intent} routes to existing {ref_name}",
                )
            )

    linked_refs = linked_reference_files(skill_md)
    for ref_name in sorted(linked_refs):
        checks.append(
            result(
                f"reference.link.{ref_name}",
                (skill_dir / "references" / ref_name).exists(),
                f"linked reference exists: {ref_name}",
            )
        )

    reference_files = {path.name for path in (skill_dir / "references").glob("*.md")}
    for ref_name in sorted(reference_files):
        checks.append(
            result(
                f"reference.mapped.{ref_name}",
                ref_name in skill_md,
                f"reference is discoverable from SKILL.md: {ref_name}",
            )
        )
    return checks


def check_current_docs(skill_dir: Path) -> list[Result]:
    text = read(skill_dir / "references" / "current-docs.md")
    checks = [
        result(
            "docs.engine-vs-open-cloud",
            "Engine APIs" in text and "Open Cloud APIs" in text and "Do not mix them" in text,
            "Engine/Open Cloud boundary is explicit",
        )
    ]
    for url in REQUIRED_DOC_URLS:
        checks.append(result(f"docs.url.{url}", url in text, f"contains {url}"))
    return checks


def check_observability_guidance(skill_dir: Path) -> list[Result]:
    path = skill_dir / "references" / "observability-external-services.md"
    if not path.exists():
        return [result("observability.reference.exists", False, "observability reference exists")]

    text = read(path)
    phrases = [
        ("native_first", "Default to Roblox-native services"),
        ("datastore", "DataStoreService"),
        ("memorystore", "MemoryStoreService"),
        ("configs", "experience configs"),
        ("secrets_store", "Secrets Store"),
        ("error_report", "Error Report"),
        ("analytics_service", "AnalyticsService"),
        ("trace_context", "TraceContext"),
        ("stable_errors", "Keep production `error()` and `warn()` messages stable"),
        ("httpservice", "server-only `HttpService`"),
        ("external_database", "external database"),
        ("not_default", "not as the default gameplay data store"),
        ("idempotency", "idempotency"),
        ("circuit_breaker", "circuit breaker"),
        ("datastore_observability", "DataStore observability"),
        ("memorystore_observability", "MemoryStore observability"),
    ]

    checks = [result("observability.reference.exists", True, "observability reference exists")]
    for name, phrase in phrases:
        checks.append(result(f"observability.{name}", phrase in text, f"contains `{phrase}`"))
    return checks


def check_rojo_guidance(skill_dir: Path) -> list[Result]:
    path = skill_dir / "references" / "rojo-workflows.md"
    if not path.exists():
        return [result("rojo.reference.exists", False, "Rojo reference exists")]

    text = read(path)
    phrases = [
        ("not_manual", "This file is not a Rojo manual"),
        ("fetch_docs", "Fetch current Rojo docs"),
        ("local_cli_version", "rojo --version"),
        ("local_cli_help", "rojo <subcommand> --help"),
        ("project_local_truth", "Prefer project-local truth"),
        ("project_format_source", "https://rojo.space/docs/v7/project-format/"),
        ("sync_details_source", "https://rojo.space/docs/v7/sync-details/"),
        ("installation_source", "https://rojo.space/docs/v7/getting-started/installation/"),
        ("workflow_source", "https://rojo.space/docs/v7/workflows/"),
        ("upload_guard", "Do not run `rojo upload`"),
        ("deletion_boundary", "data-loss boundary"),
        ("output_docs_checked", "Current docs or CLI help checked"),
    ]

    checks = [result("rojo.reference.exists", True, "Rojo reference exists")]
    for name, phrase in phrases:
        checks.append(result(f"rojo.{name}", phrase in text, f"contains `{phrase}`"))

    brittle_manual_phrases = [
        "Key fields to notice",
        "Common rules:",
        "emitLegacyScripts",
        "init.server.lua",
        "$className",
        "$properties",
    ]
    for phrase in brittle_manual_phrases:
        checks.append(
            result(
                f"rojo.not_hardcoded.{phrase}",
                phrase not in text,
                f"does not hard-code `{phrase}` in Rojo workflow reference",
            )
        )
    return checks


def check_icon_asset_guidance(skill_dir: Path, skill_md: str) -> list[Result]:
    subsystems = read(skill_dir / "references" / "subsystems.md")
    checks = [
        result("icon_assets.router", "bloxed:asset" in skill_md, "router includes bloxed:asset"),
    ]

    skill_phrases = [
        ("referenced_art_style", "preserve the referenced art style"),
        ("transparent_background", "transparent background by default"),
        ("exact_dimensions", "exact pixel dimensions"),
        ("verify_generated_output", "verify the generated output"),
    ]
    for name, phrase in skill_phrases:
        checks.append(result(f"icon_assets.skill.{name}", phrase in skill_md, f"SKILL.md contains `{phrase}`"))

    subsystem_phrases = [
        ("section", "## Icon And Image Assets"),
        ("match_style", "Match any referenced image or icon art style"),
        ("transparent", "Use transparent backgrounds by default"),
        ("dimensions", "Preserve the referenced asset's exact pixel dimensions"),
        ("verify_alpha", "Verify output dimensions and alpha transparency"),
    ]
    for name, phrase in subsystem_phrases:
        checks.append(result(f"icon_assets.subsystems.{name}", phrase in subsystems, f"subsystems contains `{phrase}`"))
    return checks


def check_ui_guidance(skill_dir: Path, skill_md: str) -> list[Result]:
    subsystems = read(skill_dir / "references" / "subsystems.md")
    skill_phrases = [
        ("existing_gui_instances", "prefer editing existing GUI instances"),
        ("rojo_mapped_assets", "Rojo-mapped UI assets"),
        ("runtime_script_overrides", "runtime script overrides"),
        ("dynamic_generation", "genuinely dynamic UI generation"),
    ]
    subsystem_phrases = [
        ("section", "## UI, Input, And UX"),
        ("gui_source_of_truth", "GUI tree as the visual source of truth"),
        ("startergui", "`StarterGui`"),
        ("local_script_overrides", "LocalScripts that override layout, colors, labels, or visibility"),
        ("persistent_gui_edits", "not as a substitute for persistent GUI edits"),
    ]

    checks: list[Result] = []
    for name, phrase in skill_phrases:
        checks.append(result(f"ui_guidance.skill.{name}", phrase in skill_md, f"SKILL.md contains `{phrase}`"))
    for name, phrase in subsystem_phrases:
        checks.append(result(f"ui_guidance.subsystems.{name}", phrase in subsystems, f"subsystems contains `{phrase}`"))
    return checks


def check_doctor(skill_dir: Path) -> list[Result]:
    with tempfile.TemporaryDirectory(prefix="bloxed-eval-") as tmp:
        root = Path(tmp)
        (root / "default.project.json").write_text(
            json.dumps(
                {
                    "name": "eval-place",
                    "servePort": 34872,
                    "servePlaceIds": [123456],
                    "globIgnorePaths": ["**/*.spec.lua"],
                    "tree": {
                        "$className": "DataModel",
                        "ServerScriptService": {
                            "$path": "src/server",
                            "$ignoreUnknownInstances": True,
                        },
                        "ReplicatedStorage": {"$path": "src/shared"},
                        "StarterPlayer": {
                            "StarterPlayerScripts": {"$path": "src/client"},
                        },
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        (root / "aftman.toml").write_text("[tools]\nrojo = \"rojo-rbx/rojo@7.4.4\"\n", encoding="utf-8")
        (root / "rokit.toml").write_text(
            '[tools]\nrojo = "rojo-rbx/rojo@7.4.4"\n',
            encoding="utf-8",
        )
        (root / "package.json").write_text(
            json.dumps({"scripts": {"build": "rojo build default.project.json -o game.rbxlx"}}),
            encoding="utf-8",
        )
        (root / "src" / "server").mkdir(parents=True)
        (root / "src" / "client").mkdir(parents=True)
        (root / "src" / "shared").mkdir(parents=True)

        proc = subprocess.run(
            [sys.executable, str(skill_dir / "scripts" / "bloxed_doctor.py"), str(root), "--json", "--limit", "5"],
            text=True,
            capture_output=True,
            check=False,
        )
        checks = [
            result("doctor.exit", proc.returncode == 0, f"exit code {proc.returncode}"),
        ]
        if proc.returncode != 0:
            checks.append(result("doctor.stderr", False, proc.stderr.strip() or "doctor failed"))
            return checks

        data = json.loads(proc.stdout)
        checks.extend(
            [
                result("doctor.rojo.detected", data["files"]["rojo_projects"] == ["default.project.json"], "detects Rojo project"),
                result("doctor.aftman.detected", data["files"]["aftman"] == ["aftman.toml"], "detects Aftman"),
                result("doctor.rokit.detected", data["files"]["rokit"] == ["rokit.toml"], "detects Rokit"),
                result("doctor.services", "ServerScriptService" in data["rojo"][0]["services"], "summarizes Rojo services"),
                result("doctor.rojo.settings", data["rojo"][0]["settings"].get("servePort") == 34872, "summarizes Rojo settings"),
                result("doctor.rojo.paths", any("src/server" in item for item in data["rojo"][0]["paths"]), "summarizes Rojo paths"),
                result("doctor.rojo.ignore_boundaries", "ServerScriptService" in data["rojo"][0]["ignore_boundaries"], "summarizes Rojo ignore boundaries"),
                result("doctor.scripts", data["package_scripts"].get("build", "").startswith("rojo build"), "summarizes package scripts"),
            ]
        )
        return checks


def check_playtest(skill_dir: Path) -> list[Result]:
    """Exercise the real CLI on disposable, simulated game state."""
    cli = [sys.executable, str(skill_dir / "scripts" / "playtest.py")]
    checks = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)

        def invoke(name, args, code=0, contains=""):
            proc = subprocess.run(cli + args, cwd=root, text=True, capture_output=True, timeout=20)
            ok = proc.returncode == code and contains in proc.stdout + proc.stderr
            detail = f"exit {code} {contains}" if ok else f"exit {proc.returncode}: {proc.stdout} {proc.stderr}"
            checks.append(result(f"playtest.{name}", ok, detail.strip()))
            return proc.stdout

        full = invoke("plan", ["plan", "--action", "reward", "--action", "save"])
        if not checks[-1].ok:
            return checks
        expected = {"baseline", "explore", "kid", "bored", "hacker", "speedrunner", "completionist",
                    "afk", "rage-quitter", "newcomer", "laggy", "griefer"}
        expected.update(f"quit/{action}/{phase}" for action in ("reward", "save")
                        for phase in ("before", "during", "after"))
        checks.append(result("playtest.coverage", set(json.loads(full)["cases"]) == expected,
                             "ten personas, baseline, exploration and three windows per action"))

        focused = invoke("focused", ["plan", "--persona", "speedrunner", "--action", "reward", "--seed", "17"])
        if not checks[-1].ok:
            return checks
        plan = json.loads(focused)
        suite = root / "suite.json"
        for name, case in plan["cases"].items():
            case["mode"] = "fixture"
            case["steps"] = ["claim", "retry"]
            if name.startswith("quit/"):
                phase = name.split("/")[-1]
                case["steps"].insert(0, "leave-" + phase)
                case["expect"]["server.loaded.coins"] = 10 if phase == "after" else 0
            case["expect"].update({"server.retry.coins": 10, "client.coins": 10})
        suite.write_text(json.dumps(plan), encoding="utf-8")
        # The fixture receives actions only. Simulate losing the claim marker on rejoin.
        (root / "driver.py").write_text("""
import json, sys
request = json.load(sys.stdin)
assert 'expect' not in request and request['mode'] == 'fixture'
steps = request['steps']
actual = {}
coins = 0
claimed = False
if steps[0].startswith('leave-'):
    phase = steps[0][6:]
    actual.update(phase=phase, disconnected=True, rejoined=True)
    if phase == 'after':
        coins = 10
        claimed = sys.argv[1] == 'fixed'
actual['server.loaded.coins'] = coins
for step in steps:
    if step in ('claim', 'retry') and not claimed:
        coins += 10
        claimed = True
actual.update({'server.retry.coins': coins, 'client.coins': coins})
print(json.dumps(dict(request, actual=actual, errors=[], evidence=str(steps))))
""", encoding="utf-8")

        def run(build):
            return ["run", "suite.json", build + ".jsonl", "--build", build,
                    "--driver", sys.executable, "driver.py", build]

        invoke("duplicate_grant", run("broken"), 1, "server.retry.coins expected 10, got 20")
        invoke("fixed_replay", run("fixed"), 0, "6/6 cases passed")
        if not checks[-1].ok:
            return checks
        invoke("preserve_log", run("fixed"), 2)
        invoke("crash", ["run", "suite.json", "crash.jsonl", "--build", "test",
                         "--driver", sys.executable, "-c", "raise SystemExit(1)"], 1, "BLOCKED baseline")
        check = ["check", "suite.json", "test.jsonl", "--build", "fixed"]
        rows = [json.loads(line) for line in (root / "fixed.jsonl").read_text().splitlines()]
        last = rows.pop()
        log = root / "test.jsonl"

        def verify(name, tail, code, message):
            log.write_text("".join(json.dumps(row) + "\n" for row in rows + tail), encoding="utf-8")
            invoke(name, check, code, message)

        verify("interrupted", [], 1, "UNTESTED quit/reward/after")
        verify("duplicate_row", [last, last], 2, "duplicate case")
        verify("blocked", [dict(last, blocked="no session")], 1, "BLOCKED")
        verify("error", [dict(last, errors=["runtime fault"])], 1, "FAIL")
        for key, value in (("build", "stale"), ("seed", 18), ("mode", "studio"), ("evidence", " ")):
            verify(key, [dict(last, **{key: value})], 1, "UNTESTED")
        actual = last["actual"]
        verify("wrong_window", [dict(last, actual=dict(actual, phase="before"))], 1, "UNTESTED")
        verify("rejoin", [dict(last, actual=dict(actual, rejoined=1))], 1, "FAIL")
        verify("lost_then_restored", [dict(last, actual={**actual, "server.loaded.coins": 0})], 1, "FAIL")
        del actual["client.coins"]
        verify("missing_observation", [last], 1, "UNTESTED")
        plan["cases"]["griefer"] = dict(plan["cases"]["speedrunner"], mode="multiplayer")
        suite.write_text(json.dumps(plan))
        invoke("undeclared_persona", check, 2, "include this persona")
        del plan["cases"]["griefer"]
        del plan["cases"][last["id"]]["expect"]["client.coins"]
        suite.write_text(json.dumps(plan))
        invoke("missing_assertion", check, 2, "recovery assertion")
        del plan["cases"][last["id"]]
        suite.write_text(json.dumps(plan))
        invoke("removed_case", check, 2, "missing planned cases")

        # A driver process per request, with a disposable file standing in for an editor.
        studio = {"seed": 17, "personas": ["kid"], "actions": [], "cases": {
            name: {"mode": "studio", "steps": ["spawn"], "expect": {"client.ready": True}}
            for name in ("baseline", "kid", "explore")
        }}
        suite.write_text(json.dumps(studio))
        (root / "studio.py").write_text("""
import json, sys, time
from pathlib import Path
request = json.load(sys.stdin)
run = request['run']
scenario = request['build']
editor = Path(run)
windows = {'borrowed': 'edit:lobby'}
if 'operation' in request:
    pending = []
    if request['operation'] == 'inventory':
        if scenario == 'stale':
            pending.append('prior-run')
    else:
        if scenario == 'leftover':
            windows['new'] = 'start'
        elif scenario == 'changed':
            windows['borrowed'] = 'play:lobby'
        elif scenario == 'cleanup-error':
            raise SystemExit(1)
        else:
            editor.unlink()
    print(json.dumps(dict(request, windows=windows, pending=pending)))
else:
    editor.touch()
    if scenario == 'crashed':
        raise SystemExit(1)
    if scenario == 'timeout':
        time.sleep(30)
    token = request['id'] if scenario == 'rotated' else 'new'
    print(json.dumps(dict(request, editor=token, actual={'client.ready': True}, errors=[], evidence='spawned')))
""", encoding="utf-8")

        def studio_run(scenario, code, message):
            args = ["run", "suite.json", scenario + ".jsonl", "--build", scenario]
            if scenario == "timeout":
                args.extend(["--timeout", "2"])
            invoke("studio." + scenario, args + ["--driver", sys.executable, "studio.py"], code, message)
            return [json.loads(line) for line in (root / (scenario + ".jsonl")).read_text().splitlines()]

        clean = studio_run("clean", 0, "PASS Studio inventory restored")
        if not checks[-1].ok:
            return checks
        log.write_text("".join(json.dumps(row) + "\n" for row in clean[:-1]))
        invoke("studio.missing_cleanup", check[:-1] + ["clean"], 1, "missing inventory")
        studio_run("leftover", 1, "Studio inventory changed")
        studio_run("changed", 1, "Studio inventory changed")
        studio_run("cleanup-error", 1, "BLOCKED Studio cleanup")
        stale = studio_run("stale", 1, "unresolved Studio resources")
        checks.append(result("studio.no_relaunch", len(stale) == 1, "pending resources prevent new cases"))
        for fault in ("crashed", "timeout", "rotated"):
            events = studio_run(fault, 1, "BLOCKED")
            restored = (events[-1].get("operation") == "cleanup" and not events[-1].get("blocked")
                        and not (root / events[0]["run"]).exists() and len(events) == (4 if fault == "rotated" else 3))
            checks.append(result("studio.restore." + fault, restored, "stopped replay and released test editor"))
    return checks


def check_repo_shareability(skill_dir: Path) -> list[Result]:
    repo_root = skill_dir.parent
    checks: list[Result] = []

    readme_path = repo_root / "README.md"
    manifest_path = repo_root / "skills.sh.json"
    workflow_path = repo_root / ".github" / "workflows" / "ci.yml"
    gitignore_path = repo_root / ".gitignore"

    if not readme_path.exists() and not manifest_path.exists():
        return [
            result(
                "repo.context",
                True,
                "source-repository files not present; skipping shareability checks for installed skill copy",
            )
        ]

    checks.append(result("repo.readme.exists", readme_path.exists(), "README.md exists"))
    if readme_path.exists():
        readme = read(readme_path)
        for snippet in REQUIRED_README_SNIPPETS:
            checks.append(result(f"repo.readme.snippet.{snippet}", snippet in readme, f"README contains `{snippet}`"))
        checks.append(result("repo.readme.no-todo", "TODO" not in readme, "README has no TODO placeholders"))

    checks.append(result("repo.skills_manifest.exists", manifest_path.exists(), "skills.sh.json exists"))
    if manifest_path.exists():
        try:
            manifest = json.loads(read(manifest_path))
            grouped_skills = [
                skill
                for grouping in manifest.get("groupings", [])
                for skill in grouping.get("skills", [])
            ]
            checks.extend(
                [
                    result("repo.skills_manifest.schema", "$schema" in manifest, "manifest declares a schema"),
                    result("repo.skills_manifest.includes_bloxed", "bloxed" in grouped_skills, "manifest lists bloxed"),
                ]
            )
        except json.JSONDecodeError as exc:
            checks.append(result("repo.skills_manifest.json", False, f"manifest JSON parse failed: {exc}"))

    checks.append(result("repo.ci.exists", workflow_path.exists(), "CI workflow exists"))
    if workflow_path.exists():
        workflow = read(workflow_path)
        checks.extend(
            [
                result("repo.ci.runs_eval", "eval_bloxed.py" in workflow, "CI runs eval_bloxed.py"),
                result("repo.ci.runs_skills_list", "skills add . --list" in workflow, "CI verifies skills.sh discovery"),
            ]
        )

    checks.append(result("repo.gitignore.exists", gitignore_path.exists(), ".gitignore exists"))
    if gitignore_path.exists():
        gitignore = read(gitignore_path)
        checks.extend(
            [
                result("repo.gitignore.agents", ".agents/" in gitignore, ".gitignore excludes local skills installs"),
                result("repo.gitignore.skills_lock", "skills-lock.json" in gitignore, ".gitignore excludes consumer skills locks"),
                result("repo.gitignore.pycache", "__pycache__/" in gitignore, ".gitignore excludes Python caches"),
            ]
        )

    generated = [
        path
        for path in repo_root.rglob("*")
        if "__pycache__" in path.parts
        or path.suffix == ".pyc"
        or ".agents" in path.parts
        or path.name == "skills-lock.json"
    ]
    checks.append(result("repo.generated_files.clean", not generated, "no generated install/cache files are present"))

    for script_name in ["bloxed_doctor.py", "eval_bloxed.py", "playtest.py"]:
        script_path = skill_dir / "scripts" / script_name
        executable = os.access(script_path, os.X_OK)
        checks.append(result(f"repo.script_executable.{script_name}", executable, f"{script_name} is executable"))

    return checks


def main() -> int:
    skill_dir = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    skill_md_path = skill_dir / "SKILL.md"
    if not skill_md_path.exists():
        print(f"Missing SKILL.md at {skill_md_path}", file=sys.stderr)
        return 2

    skill_md = read(skill_md_path)
    checks = []
    checks.extend(check_metadata(skill_dir, skill_md))
    checks.extend(check_router_and_refs(skill_dir, skill_md))
    checks.extend(check_current_docs(skill_dir))
    checks.extend(check_observability_guidance(skill_dir))
    checks.extend(check_rojo_guidance(skill_dir))
    checks.extend(check_icon_asset_guidance(skill_dir, skill_md))
    checks.extend(check_ui_guidance(skill_dir, skill_md))
    checks.extend(check_doctor(skill_dir))
    checks.extend(check_playtest(skill_dir))
    checks.extend(check_repo_shareability(skill_dir))

    failures = [item for item in checks if not item.ok]
    for item in checks:
        mark = "PASS" if item.ok else "FAIL"
        print(f"{mark} {item.name}: {item.detail}")

    print()
    print(f"{len(checks) - len(failures)}/{len(checks)} checks passed")
    if failures:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
