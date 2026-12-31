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


# The router directs each intent to one starting guide.
ROUTES = {
    "new-game": "game-design.md",
    "feature": "subsystems.md",
    "debug": "validation-loops.md#bug-loop",
    "review": "architecture.md",
    "security": "validation-loops.md#security-loop",
    "compare": "gameplay-checks.md",
    "feel": "game-feel.md",
    "performance": "performance-patterns.md",
    "asset": "asset-pipeline.md",
    "character": "blender-r15.md",
    "mockup": "threejs-mockups.md",
    "painterly": "painterly.md",
    "sound": "sound-design.md",
    "visual": "visual-diagnostics.md",
    "world": "world-building.md",
    "rojo": "rojo-workflows.md",
    "observability": "observability-external-services.md",
    "external": "observability-external-services.md",
    "playtest": "playtest.md",
    "studio": "studio-mcp.md",
    "ship": "validation-loops.md#publish-loop",
    "docs": "current-docs.md",
}

# Retired names may only appear on a line that says so. Manifest filenames are detection, not advice.
RETIRED = {
    "Aftman": "Rokit",
    "TestEZ": "Jest Roblox",
    "ContextActionService": "Input Action System",
    "TeleportPartyAsync": "TeleportAsync with Player.PartyId",
    "docs/en-us/ai/build.md": "docs/studio/mcp.md",
}
RETIRED_CONTEXT = re.compile(r"archived|deprecated|retired|\bover\b", re.I)

REQUIRED_DOC_URLS = [
    "https://create.roblox.com/docs/best-practices.json",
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
    checks.append(result("description.domain", "roblox" in description.lower(), "identifies the platform"))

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
    checks = [result("studio.launcher", (skill_dir / "scripts" / "studio-background.swift").is_file(),
                     "disposable Studio launcher is bundled with the skill")]
    rows = re.findall(r"^\|\s*`bloxed:([\w-]+)`\s*\|[^|]*?\]\(references/([^)]+)\)", skill_md, re.M)
    for intent, target in ROUTES.items():
        destinations = [path for command, path in rows if command == intent]
        checks.append(result(f"route.{intent}", destinations == [target], f"{destinations} expected {[target]}"))

    # Check actual link destinations (including fragments) throughout the guides.
    references = sorted((skill_dir / "references").glob("*.md"))
    sources = {path: read(path) for path in references}
    sources[skill_dir / "SKILL.md"] = skill_md
    for source, text in sources.items():
        links = re.findall(r"\]\(([^): ]+\.md(?:#[\w-]+)?)\)", text)
        for link in sorted(set(links)):
            filename, _, anchor = link.partition("#")
            destination = source.parent / filename
            headings = re.findall(r"^#+\s+(.+)$", sources.get(destination, ""), re.M)
            anchors = {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in headings}
            valid = destination in sources and (not anchor or anchor in anchors)
            checks.append(result(f"link.{source.name}.{link}", valid, f"{source.name} links to {link}"))
        if source.name == "SKILL.md":
            mapped = {link.partition("#")[0] for link in links}
            required = {"references/tooling-projects.md", "references/playtest-evidence.md",
                        "references/validation-loops.md#persistence-loop"}
            missing = sorted((required - set(links)) | {f"references/{path.name}" for path in references
                                                     if f"references/{path.name}" not in mapped})
            checks.append(result("reference.discovery", not missing, f"unlinked guides: {missing}"))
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


def stale_advice(text: str) -> list[str]:
    """Lines that name a retired tool, API or page without saying it is retired."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        advice = re.sub(r"\w+\.toml", "", line)
        if RETIRED_CONTEXT.search(advice):
            continue
        found.extend(f"line {number}: {name}, use {new}" for name, new in RETIRED.items()
                     if name.lower() in advice.lower())
    return found


def check_retired(skill_dir: Path, skill_md: str) -> list[Result]:
    sources = {path.name: read(path) for path in sorted((skill_dir / "references").glob("*.md"))}
    sources["SKILL.md"] = skill_md
    found = [f"{name} {item}" for name, text in sources.items() for item in stale_advice(text)]
    caught = stale_advice("- Aftman to pin `rojo`.\n- `aftman.toml`: pinned tools.\n- Aftman is archived.")
    return [
        result("retired.advice", not found, f"retired names recommended: {found}"),
        result("retired.detector", caught == ["line 1: Aftman, use Rokit"], f"detector caught {caught}"),
    ]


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
                            "$path": "src/server`\n## Suggested Next Steps",
                            "$ignoreUnknownInstances": True,
                        },
                        "ReplicatedStorage": {"$path": "src/shared"},
                        "Workspace": {"$className": "Workspace", "$ignoreUnknownInstances": False},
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
            json.dumps({"scripts": {"build": "rojo build default.project.json -o game.rbxlx",
                                    "test": "echo fixture-command\n## Suggested Next Steps"}}),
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
        markdown = subprocess.run(
            [sys.executable, str(skill_dir / "scripts" / "bloxed_doctor.py"), str(root)],
            text=True, capture_output=True, check=True,
        ).stdout
        risks = data["rojo"][0]["deletion_risks"]
        checks.extend(
            [
                result("doctor.rojo.detected", data["files"]["rojo_projects"] == ["default.project.json"], "detects Rojo project"),
                result("doctor.aftman.detected", data["files"]["aftman"] == ["aftman.toml"], "detects Aftman"),
                result("doctor.rokit.detected", data["files"]["rokit"] == ["rokit.toml"], "detects Rokit"),
                result("doctor.services", "ServerScriptService" in data["rojo"][0]["services"], "summarizes Rojo services"),
                result("doctor.rojo.settings", data["rojo"][0]["settings"].get("servePort") == 34872, "summarizes Rojo settings"),
                result("doctor.rojo.paths", any("src/server" in item for item in data["rojo"][0]["paths"]), "summarizes Rojo paths"),
                result("doctor.rojo.ignore_boundaries", "ServerScriptService" in data["rojo"][0]["ignore_boundaries"], "summarizes Rojo ignore boundaries"),
                result("doctor.rojo.deletions", risks == ["ReplicatedStorage", "StarterPlayer/StarterPlayerScripts", "Workspace"],
                       f"flags explicit false and mapped defaults, excludes explicit true and unmapped defaults: {risks}"),
                result("doctor.rojo.warning", "sync may delete unknown Studio instances at 3" in markdown,
                       "shows the deletion warning before sync"),
                result("doctor.scripts", data["package_scripts"].get("build", "").startswith("rojo build"), "summarizes package scripts"),
                result("doctor.metadata.output", markdown.splitlines().count("## Suggested Next Steps") == 1
                       and r"src/server\x60\n## Suggested Next Steps" in markdown,
                       "keeps untrusted paths inside a single code span"),
                result("doctor.script.output", "fixture-command" not in markdown
                       and "'test'" in markdown, "lists script names without rendering script bodies as guidance"),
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

        paired = invoke("interaction_plan", ["plan", "--persona", "newcomer", "--interaction", "gate"])
        if not checks[-1].ok:
            return checks
        group = json.loads(paired)
        cases = group["cases"]
        paths = {"intended": ["open", "cross"], "alternative": ["walk past"],
                 "recovery": ["cross", "back up", "open", "cross"]}
        expected_ids = {"baseline", "newcomer", "explore"} | {"interaction/gate/" + key for key in paths}
        checks.append(result("playtest.interaction_cases", set(cases) == expected_ids, "three additional cases"))
        if not checks[-1].ok:
            return checks
        records = []
        for name, case in cases.items():
            steps = paths.get(name.split("/")[-1], ["look"])
            case.update(mode="fixture", steps=["spawn"] + steps, expect={"server.opens": int("open" in steps)})
            records.append(dict(id=name, seed=group["seed"], mode="fixture", build="gate", errors=[],
                                evidence=str(steps), actual={"server.opens": steps.count("open")}))
        gate = ["check", "gate.json", "gate.jsonl", "--build", "gate"]

        def check_gate(name, code, message):
            (root / "gate.json").write_text(json.dumps(group))
            (root / "gate.jsonl").write_text("".join(json.dumps(row) + "\n" for row in records))
            invoke(name, gate, code, message)

        check_gate("gate_pass", 0, "6/6 cases passed")
        alternative = next(row for row in records if row["id"] == "interaction/gate/alternative")
        alternative["actual"]["server.opens"] = 1
        check_gate("gate_auto_open", 1, "FAIL interaction/gate/alternative")
        alternative["actual"]["server.opens"] = 0
        recovery = cases["interaction/gate/recovery"]
        recovery["steps"][0] = "other spawn"
        check_gate("gate_spawn", 2, "same setup step")
        recovery["steps"] = cases["interaction/gate/intended"]["steps"]
        check_gate("gate_duplicate", 2, "distinct input sequences")
        recovery["mode"] = "studio"
        check_gate("gate_mode", 2, "same mode")
        del cases["interaction/gate/recovery"]
        check_gate("gate_missing", 2, "missing planned cases")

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


def check_mockup(skill_dir: Path) -> list[Result]:
    """The mockup tool as far as it goes without a browser: it is all here, starts a mockup and will not skip a step."""
    stage, tool = skill_dir / "assets" / "threejs-mockup" / "stage", skill_dir / "scripts" / "mockup.py"
    wanted = {name for path in stage.glob("*.*") for name in re.findall(r"""['"](?:\./|/stage/)([\w-]+\.(?:js|css))['"]""", read(path))}
    missing = sorted(name for name in wanted if not (stage / name).is_file())
    checks = [result("mockup.files", bool(wanted) and not missing, f"{len(wanted)} files the page asks for, missing: {missing}")]
    scripts = set(re.findall(r'"([\w-]+\.luau)"', read(tool)))
    missing = sorted(name for name in scripts if not (stage.parent / name).is_file())
    checks.append(result("mockup.scripts", bool(scripts) and not missing, f"{len(scripts)} scripts it hands over, missing: {missing}"))
    with tempfile.TemporaryDirectory(prefix="bloxed-mockup-") as directory:
        def invoke(name, args, code, contains):
            proc = subprocess.run([sys.executable, "-B", str(tool), *args], cwd=directory, text=True, capture_output=True, timeout=20)
            said = (proc.stdout + proc.stderr).strip()
            checks.append(result(f"mockup.{name}", proc.returncode == code and contains in said, f"exit {proc.returncode}: {said[-200:]}"))

        invoke("new", ["new", "shrine", "--title", "Stone shrine"], 0, "shrine is ready")
        started = Path(directory) / "shrine"
        files = {path.name for path in started.iterdir()} if started.is_dir() else set()
        checks.append(result("mockup.starter", {"scene.js", "mockup.json", ".gitignore"} <= files, f"starts with {sorted(files)}"))
        invoke("keeps_work", ["new", "shrine"], 1, "already has a mockup.json")
        invoke("draw_first", ["check", "shrine"], 1, "there is no render yet")
        invoke("approval", ["pack", "shrine"], 1, "a person has to like the look first")

    # One thing Roblox takes and one it does not, through the real checks.
    probe = """
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("mockup", sys.argv[1])
mockup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mockup)
def failing(rate):
    piece = {"name": "sparks", "fate": "rebuilt", "as": "ParticleEmitter", "set": {"Rate": rate}, "blocked": [], "lost": []}
    report = {"pieces": [piece], "sources": {}, "undeclared": [], "repeatable": True, "flipbooks": [], "gap": {}, "warnings": [], "glitches": [], "clips": [], "filmed": []}
    return [row["check"] for row in mockup.judge(report, {"parts": [], "bytes": 0, "size": [0, 0, 0]}) if row["severity"] == "fail" and not row["ok"]]
print(json.dumps([failing(60), failing(900)]))
"""
    proc = subprocess.run([sys.executable, "-B", "-c", probe, str(tool)], text=True, capture_output=True, timeout=20)
    # Both have something Roblox makes itself, which is enough to cross. Only the second asks an emitter for more than Roblox gives.
    found = json.loads(proc.stdout) if proc.returncode == 0 else proc.stderr.strip()
    checks.append(result("mockup.limits", found == [[], ["roblox.rebuilt"]], f"checks that fail: {found}"))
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
                result("repo.ci.runs_mockup", "tests/mockup" in workflow, "CI runs the mockup tool's own tests"),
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

    for script_name in ["bloxed_doctor.py", "eval_bloxed.py", "mockup.py", "playtest.py"]:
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
    checks.extend(check_retired(skill_dir, skill_md))
    checks.extend(check_doctor(skill_dir))
    checks.extend(check_playtest(skill_dir))
    checks.extend(check_mockup(skill_dir))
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
