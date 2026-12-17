#!/usr/bin/env python3
"""Plan Roblox playtests, replay a project driver, or check Studio observations."""

from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
import uuid
from pathlib import Path


PERSONAS = ("kid", "bored", "hacker", "speedrunner", "completionist",
            "afk", "rage-quitter", "newcomer", "laggy", "griefer")
SPECIAL_MODES = {"hacker": "fixture", "griefer": "multiplayer"}
BRANCHES = ("intended", "alternative", "recovery")
PHASES = ("before", "during", "after")
MODES = ("studio", "multiplayer", "fixture")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def decode(text):
    obj = json.loads(text, object_pairs_hook=unique_object)
    require(isinstance(obj, dict), "expected a JSON object")
    return obj


def template(personas, actions, interactions):
    require(isinstance(personas, list) and personas and all(p in PERSONAS for p in personas),
            "choose at least one known persona")
    require(isinstance(actions, list) and all(nonempty(a) for a in actions), "invalid actions")
    require(len(set(personas)) == len(personas) and len(set(actions)) == len(actions),
            "duplicate persona or action")
    require(isinstance(interactions, list) and all(nonempty(i) for i in interactions), "invalid interactions")
    require(len(set(interactions)) == len(interactions), "duplicate interaction")
    ids = ["baseline", *personas, "explore"]
    ids.extend(f"quit/{action}/{phase}" for action in actions for phase in PHASES)
    ids.extend(f"interaction/{item}/{branch}" for item in interactions for branch in BRANCHES)
    cases = {}
    for name in ids:
        expect = {}
        if name.startswith("quit/"):
            expect = {"phase": name.split("/")[-1], "disconnected": True, "rejoined": True}
        cases[name] = {"mode": SPECIAL_MODES.get(name, "studio"), "steps": [], "expect": expect}
    return cases


def validate(plan):
    require(type(plan.get("seed")) is int, "expected integer seed")
    cases = plan.get("cases")
    interactions = plan.get("interactions", [])
    required = template(plan.get("personas"), plan.get("actions"), interactions)
    require(isinstance(cases, dict), "missing cases")
    missing = required.keys() - cases.keys()
    require(not missing, f"missing planned cases: {sorted(missing)}")
    for name, case in cases.items():
        require(nonempty(name) and isinstance(case, dict), "invalid case")
        mode = case.get("mode")
        require(mode in MODES, f"{name}: invalid mode")
        if name in PERSONAS:
            require(name in required, f"{name}: include this persona in personas")
        if name in SPECIAL_MODES:
            require(mode == SPECIAL_MODES[name], f"{name}: wrong mode")
        steps = case.get("steps")
        require(isinstance(steps, list) and steps and all(nonempty(s) for s in steps),
                f"{name}: supply reproducible steps")
        expect = case.get("expect")
        require(isinstance(expect, dict) and expect and all(nonempty(k) for k in expect),
                f"{name}: supply expected observations")
        require(any(k.startswith(("server.", "client.")) and nonempty(k.split(".", 1)[1]) for k in expect),
                f"{name}: supply a server or client observation")
        if name.startswith("quit/"):
            require(name in required, f"{name}: undeclared interruption")
            for key, value in required[name]["expect"].items():
                require(equal(expect.get(key), value), f"{name}: invalid {key} assertion")
            for prefix in ("server.loaded.", "server.retry.", "client."):
                require(any(k.startswith(prefix) and nonempty(k[len(prefix):]) for k in expect),
                        f"{name}: add a {prefix} recovery assertion")

    for item in interactions:
        group = [cases[f"interaction/{item}/{branch}"] for branch in BRANCHES]
        require(len({case["mode"] for case in group}) == 1, f"{item}: use the same mode")
        require(len({case["steps"][0] for case in group}) == 1, f"{item}: use the same setup step")
        paths = {tuple(case["steps"][1:]) for case in group}
        require(() not in paths and len(paths) == len(group), f"{item}: supply distinct input sequences")


def equal(actual, expected):
    # JSON booleans must not pass as counts (True == 1 in Python).
    return json.dumps(actual, sort_keys=True, allow_nan=False) == json.dumps(expected, sort_keys=True, allow_nan=False)


def evaluate(name, case, row, build, seed):
    if row is None:
        return "UNTESTED", "missing result"
    if nonempty(row.get("blocked")):
        return "BLOCKED", row["blocked"]
    if row.get("build") != build or not equal(row.get("seed"), seed) or row.get("mode") != case["mode"]:
        return "UNTESTED", "build, seed or mode mismatch"
    errors = row.get("errors")
    if errors:
        return "FAIL", f"runtime errors: {errors}"
    actual = row.get("actual")
    if errors != [] or not nonempty(row.get("evidence")) or not isinstance(actual, dict):
        return "UNTESTED", "need evidence, actual observations and errors array"
    if name.startswith("quit/") and actual.get("phase") != case["expect"]["phase"]:
        return "UNTESTED", "disconnect window missed or unobserved"
    mismatches = []
    missing = []
    for key, expected in case["expect"].items():
        if key not in actual:
            missing.append(key)
        elif not equal(actual[key], expected):
            mismatches.append(f"{key} expected {expected!r}, got {actual[key]!r}")
    if mismatches:
        return "FAIL", ", ".join(mismatches)
    if missing:
        return "UNTESTED", "missing observations: " + ", ".join(missing)
    return "PASS", row["evidence"]


def uses_studio(plan):
    return any(case["mode"] != "fixture" for case in plan["cases"].values())


def driver_call(args, request):
    # Only the explicit CLI can select a driver. A plan is data, never a command.
    proc = subprocess.run(args.driver, input=json.dumps(request), text=True,
                          stdout=subprocess.PIPE, timeout=args.timeout, check=True)
    return decode(proc.stdout)


def snapshot_error(row):
    if not row:
        return "missing inventory"
    if nonempty(row.get("blocked")):
        return row["blocked"]
    windows = row.get("windows")
    if not nonempty(row.get("run")) or not isinstance(windows, dict) or not all(
        nonempty(key) and nonempty(value) for key, value in windows.items()
    ):
        return "invalid window inventory"
    if row.get("pending") != []:
        return f"unresolved Studio resources: {row.get('pending')!r}"
    return None


def check_session(before, after):
    error = snapshot_error(before) or snapshot_error(after)
    if error:
        return error
    if before["run"] != after["run"]:
        return "different Studio runs"
    initial, final = before["windows"], after["windows"]
    if initial != final:
        changed = [key for key in initial.keys() | final.keys() if initial.get(key) != final.get(key)]
        return f"Studio inventory changed, inspect {sorted(changed)}"
    return None


DRIVER_ERRORS = (subprocess.SubprocessError, OSError, ValueError)


def replay(args, plan):
    run = uuid.uuid4().hex if uses_studio(plan) else None
    with args.log.open("x", encoding="utf-8") as log:
        def snapshot(operation):
            try:
                row = driver_call(args, {"operation": operation, "run": run, "build": args.build})
                require(row.get("run") == run and row.get("operation") == operation,
                        f"wrong Studio response for {operation}")
            except DRIVER_ERRORS as exc:
                row = {"operation": operation, "run": run, "blocked": str(exc)}
            print(json.dumps(row), file=log, flush=True)
            return row

        # Inventory is read-only. Never start a second session over unresolved work.
        if run and snapshot_error(snapshot("inventory")):
            return
        editor = None
        try:
            for name, case in plan["cases"].items():
                request = dict(id=name, seed=plan["seed"], build=args.build,
                               mode=case["mode"], steps=case["steps"])
                if case["mode"] != "fixture":
                    request["run"] = run
                try:
                    row = driver_call(args, request)
                    require(row.get("id") == name and "operation" not in row, "wrong case response")
                    if "run" in request:
                        require(row.get("run") == run, "wrong Studio run")
                        if not nonempty(row.get("blocked")):
                            require(nonempty(row.get("editor")), "missing Studio editor identity")
                            require(editor is None or row["editor"] == editor, "Studio editor changed")
                            editor = row["editor"]
                except DRIVER_ERRORS as exc:
                    row = {"id": name, "blocked": str(exc)}
                    print(json.dumps(row), file=log, flush=True)
                    break
                print(json.dumps(row), file=log, flush=True)
                if "run" in request and nonempty(row.get("blocked")):
                    break
        finally:
            if run:
                snapshot("cleanup")


def check(args, plan):
    rows = {}
    session = {}
    cases = plan["cases"]
    with args.log.open(encoding="utf-8") as log:
        for line in log:
            row = decode(line)
            if "operation" in row:
                op = row["operation"]
                require(uses_studio(plan) and op in ("inventory", "cleanup") and op not in session,
                        "unexpected Studio inventory")
                require((op == "inventory" and not rows and not session) or
                        (op == "cleanup" and "inventory" in session), "out of order Studio inventory")
                session[op] = row
                continue
            require("cleanup" not in session, "case after Studio cleanup")
            name = row.get("id")
            require(nonempty(name) and name in cases and name not in rows, f"unknown or duplicate case: {name}")
            rows[name] = row
    problem = None
    if uses_studio(plan):
        problem = check_session(session.get("inventory"), session.get("cleanup"))
        print(f"BLOCKED Studio cleanup: {problem}" if problem else "PASS Studio inventory restored")
    passed = 0
    editor = None
    for name, case in cases.items():
        row = rows.get(name)
        status, detail = evaluate(name, case, row, args.build, plan["seed"])
        if status == "PASS" and case["mode"] != "fixture":
            if not nonempty(row.get("run")) or row["run"] != session.get("inventory", {}).get("run"):
                status, detail = "UNTESTED", "missing or mismatched Studio run"
            elif not nonempty(row.get("editor")) or (editor is not None and row["editor"] != editor):
                status, detail = "BLOCKED", "missing or changed Studio editor"
            else:
                editor = row["editor"]
        print(f"{status} {name} [{case['mode']}]: {detail}")
        passed += status == "PASS"
    summary = f"{passed}/{len(cases)} cases passed for {args.build}, seed {plan['seed']}"
    print(summary + (" (Studio cleanup unresolved)" if problem else ""))
    return 0 if passed == len(cases) and not problem else 1


def interrupt_run(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("plan", help="print a suite to complete before playing")
    generate.add_argument("--persona", choices=PERSONAS, action="append", help="repeat to narrow coverage")
    generate.add_argument("--action", action="append", default=[], help="repeat for each critical action")
    generate.add_argument("--interaction", action="append", default=[], help="compare intended, alternative and recovery paths")
    generate.add_argument("--seed", type=int, default=1)
    for command in ("check", "run"):
        sub = commands.add_parser(command)
        sub.add_argument("plan", type=Path)
        sub.add_argument("log", type=Path)
        sub.add_argument("--build", required=True)
        if command == "run":
            sub.add_argument("--timeout", type=int, default=120, help="seconds per case")
            sub.add_argument("--driver", required=True, nargs=argparse.REMAINDER, help="executable and arguments, last")
    args = parser.parse_args()
    try:
        if args.command == "plan":
            personas = args.persona or list(PERSONAS)
            plan = dict(seed=args.seed, personas=personas, actions=args.action,
                        cases=template(personas, args.action, args.interaction))
            if args.interaction:
                plan["interactions"] = args.interaction
            print(json.dumps(plan, indent=2))
            return 0
        require(nonempty(args.build), "supply a build identifier")
        plan = decode(args.plan.read_text(encoding="utf-8"))
        validate(plan)
        if args.command == "run":
            require(args.driver and args.timeout > 0, "supply a driver and positive timeout")
            signal.signal(signal.SIGTERM, interrupt_run)
            replay(args, plan)
        return check(args, plan)
    except KeyboardInterrupt:
        print("Interrupted. Inspect the run log and verify Studio cleanup before retrying.", file=sys.stderr)
        return 130
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
