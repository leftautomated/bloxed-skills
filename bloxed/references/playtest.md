# Playtest a Roblox game

Use this loop for gameplay changes, bug hunts and release verification. The agent plays through the available Studio tools or a project's trusted driver. The bundled helper plans coverage, replays a driver and checks recorded observations. It cannot control Studio by itself.

## Choose scope and establish a baseline

1. Read the acceptance criteria, existing regression cases and project instructions. Confirm the target build, tools and [Studio session ownership](studio-mcp.md#studio-session-ownership). Inventory once per suite and reuse the same editor across cases. Follow the [persistence isolation checks](validation-loops.md#persistence-loop) before starting the game. Use disposable profiles, simulated purchases and private test clients. Never affect live players or real balances.
2. For a whole game, map each core loop from a fresh spawn through the first reward, next goal, progression and a returning session. Include relevant devices, solo and multiplayer. Run all applicable personas and every critical interruption below. For a small change, cover the affected journey, relevant personas, adjacent systems and prior regressions. Name exclusions and why. Missing access is a blocker, never an exclusion.
3. Define expected outcomes from the game rules **before** playing. Use a reproducible starting profile, seed where controllable, player count and device. Record the actual input sequence even when the engine cannot be seeded. Start through the real bootstrap. Use player controls to reach the goal, observe UI and server state independently, and collect new console errors. A probe can observe a playthrough. Calling a reward function alone cannot verify the player journey.
4. Run the baseline, then reset the fixture for each variation. Keep playing independent cases after a failure. If a session becomes unsafe or its state is unknown, isolate or reset it first. Never replace available play with a checklist. In file-only mode run available project tests, keep Studio cases pending and give precise reproduction steps.

For a player choice, add [paired interaction cases](playtest-evidence.md) to this suite. Keep the persona and disconnect coverage for the affected journey.

## Play by behavior

Use the IDs below. Record what happened and what the player could see. Describe observed behavior without predicting how real children will play or estimating retention.

| ID | Play this way | Check |
|---|---|---|
| newcomer | Enter with no prior knowledge. Follow visible cues only. Record the first wrong turn and time to first success. | Can the player recover and find the next goal without developer knowledge? |
| kid | Play like a little kid who skips text. Tap the brightest control repeatedly, misclick, back out, then try again. | No accidental double spend, trapped focus or lost tutorial. |
| bored | Skip dialogue, abandon a task halfway, wander off and return via a different route. | A useful goal stays visible and the task can resume. Record idle stretches separately as design feedback. |
| speedrunner | Take the shortest route, skip prompts, move during transitions and interact at the earliest opportunity. | Checkpoint order, prerequisites and reward counts hold. |
| completionist | Reach each boundary, collect the last item, revisit completed goals and try the final upgrade again. | Totals, caps, completion flags and unlocks agree after reload. |
| afk | Idle across ready checks, countdowns and round changes. Return and resume. | No stuck party, stale prompts or unearned progress. |
| rage-quitter | Leave after a loss, a spend or a win before feedback finishes. Immediately return and retry. | Correct checkpoint, balances and ownership. Also run the timed cases below. |
| laggy | Use supported network simulation or a delayed test adapter. Repeat input while feedback is pending. | Pending actions resolve once, UI recovers, late results cannot undo newer state. |
| griefer | In a private multiplayer test have a second test player contest a shared objective, cancel ready or leave a pairing. Swap roles. | Other players can continue, ownership stays correct and locks expire. |
| hacker | In local defensive fixtures only, exercise existing server validation tests for invalid, unauthorized and duplicate actions. | Rejections leave balances, inventory and other profiles unchanged. No live probing or exploit tools. |

**Explore beyond the script.** Start from a real decision point. Pick an unvisited branch, combine two behaviors, then vary order, timing or another player's action based on what you observe. Examples include skipping onboarding then resetting, or going idle while a teammate leaves. Track visited states, newly reached transitions and suspicious outcomes. Reduce surprises to exact steps. Add a case for each new risk and continue until the scoped branches are exercised and a follow-up variation finds no new failure, or the agreed budget or a concrete blocker intervenes. Save the next untried branch if interrupted.

## Quit at the worst moment

Inventory consequential actions from code and play. Include **each** relevant grant, spend, inventory change, checkpoint, onboarding step, save or retry, trade, party dependency, round change, zone load and teleport handoff. Treat a debit and its fulfillment as separate boundaries if they can diverge.

For each action make three separate disconnect cases. Use observable events or an isolated test barrier to hit the window. Record event order. A timed wait alone cannot establish which window was hit.

- **before** the change is accepted, with the prior state recorded.
- **during** the in-flight operation, for example after acceptance while a test save is pending.
- **after** the authoritative change, before the client sees confirmation.

Disconnect the test player, release any barrier, then rejoin as the same test identity in a fresh session. Verify loaded state before and after retry. Repeat risky cases after a delayed return, a failed save, or with a partner still playing. Check that unfinished work cancels or resumes per contract, committed work survives exactly once, locks clear, no item or currency is lost or duplicated, and UI, controls and other clients converge. Test death/reset separately. A reset, ending the entire server or a simulated fixture cannot stand in for a real client disconnect. If the window was missed, record it as untested and retry with better instrumentation.

For example, start with 100 coins and no boots. A 30 coin upgrade interrupted before acceptance should reload at 100 and zero boots. A completed grant should reload at 70 and one pair. Define the pending outcome from the actual recovery contract. After a single successful purchase and retry of that same operation, check 70 and one pair on both sides.

## Replay and check evidence

Use the project's existing suite when it enforces equivalent coverage and evidence. Otherwise set `SKILL_DIR` to the directory containing this skill’s `SKILL.md` and use `scripts/playtest.py`. Store plans with the project's tests, outside synced runtime paths. Keep per-run logs local. Use a temporary workspace for read-only reviews.

```sh
python3 "$SKILL_DIR/scripts/playtest.py" plan --action reward --action save --seed 17 > suite.json
# Fill in steps and expect before playing. Use a new log for each build or attempt.
python3 "$SKILL_DIR/scripts/playtest.py" check suite.json run.jsonl --build build42
# Alternative when the project provides a reviewed, isolated driver
python3 "$SKILL_DIR/scripts/playtest.py" run suite.json fresh.jsonl --build build42 --driver python3 tests/driver.py
```

- Repeat `--persona ID` for focused coverage. Keep the baseline and exploration. Add named regression cases to `cases` using the same format. Preserve prior cases when expanding a suite. Each case needs ordered `steps`, a `mode` (`studio`, `multiplayer` or `fixture`) and a flat `expect` map of measurable observations. Use at least one `server.*` or `client.*` observation per case. For each quit case retain the timing checks and assert `server.loaded.*` on rejoin, `server.retry.*` after retry and `client.*` for the visible outcome.
- For simulated runs, create a separate plan and set the simulated cases to `fixture` before running them. Leave the real Studio cases pending. The hacker case always uses local fixtures and the griefer case requires private multiplayer. To expand a focused plan, add the persona ID to both `personas` and `cases`.
- For Studio tools, play the cases and append one JSON object per case to the log. Use the observed build identifier, seed, mode, raw values, new errors and a concrete trace excerpt or artifact location. Capture exact input order, device and player count in the trace. Redact secrets and player data. A blocked case needs `id` and `blocked` with a reason.
- For automated replay, supply a trusted driver command last. It receives one JSON object on stdin with `id`, `build`, `seed`, `mode`, `steps` and writes one observation to stdout. Independently verify the loaded build and mode. Reset between cases and clean up on exit. Keep diagnostics on stderr. A driver crash or timeout stops replay for session inspection. The default timeout is 120 seconds per case, adjustable with `--timeout`.
- The checker compares observations to the plan. Exit 0 means all planned assertions matched, 1 means failed, blocked or untested cases, 2 means invalid input. Inspect the cited evidence yourself. A matching log cannot prove its origin or coverage outside the plan.

### Studio inventory and cleanup

For suites with Studio or multiplayer cases, use one run ID per suite and one editor per target. Use separate suites for different targets. Fixture-only suites skip this protocol.

- With Studio tools, write an `inventory` line before play and a `cleanup` line after following [Studio session ownership](studio-mcp.md#studio-session-ownership). Include the same `run` on Studio observations. Use a stable `editor` identity on successful cases. Record the actual final inventory even if cleanup failed.
- With `run`, the helper first calls the same driver with `operation` set to `inventory`, a fresh `run` ID and the requested `build`. This call is read-only. Return the inventory line below with that ID. Each Studio case receives and echoes `run`. Persist ownership by run across driver invocations so a fresh process can reuse the editor and recover after a crash. If a case cannot safely continue, return `blocked` with the run ID and reason.
- On exit, including a case crash or timeout, the helper calls the driver with `operation` set to `cleanup`, the same `run` and `build`. The driver must perform targeted cleanup, re-list and return the observed cleanup line. Make cleanup safe to repeat. A hard kill can prevent this call. Check unfinished runs on the next inventory.
- Both lines use `windows` to map stable window identities to place and play state, including start pages and multiplayer windows. Use `pending` for unresolved resources. If inventory is unavailable, return `blocked` with a reason instead of guessing. An incomplete or changed inventory blocks a clean result even if all gameplay checks pass.

```jsonl
{"operation":"inventory","run":"r7","windows":{"user-editor":"edit:lobby"},"pending":[]}
{"operation":"cleanup","run":"r7","windows":{"user-editor":"edit:lobby"},"pending":[]}
```

Here is one example case under `cases` and its corresponding log line.

```json
{"quit/reward/after":{"mode":"studio","steps":["Load 0 coins","Claim 10 coins","Leave after commit before UI update","Rejoin and check loaded balance","Retry claim"],"expect":{"phase":"after","disconnected":true,"rejoined":true,"server.loaded.coins":10,"server.retry.coins":10,"client.coins":10}}}
```

```json
{"id":"quit/reward/after","run":"r7","editor":"test-editor","build":"build42","seed":17,"mode":"studio","evidence":"trace 8: commit, leave, rejoin, retry rejected","errors":[],"actual":{"phase":"after","disconnected":true,"rejoined":true,"server.loaded.coins":10,"server.retry.coins":10,"client.coins":10}}
```

## Fix, replay and finish

1. For each failure, save the trace immediately. Minimize the reproduction against a clean fixture, record impact, frequency, expected and actual state, and preserve the failing build and seed. Keep intermittent failures open even if a retry passes.
2. In implementation work, add a durable regression to the game's test suite and demonstrate it fails before repair. Where automation is unavailable, save a replayable Studio case with explicit assertions. Fix the root cause within scope, then replay the same case, a nearby variation and affected prior regressions on the changed build. Repeat for new failures. In review-only work report the finding and case without editing the game.
3. Rerun the affected suite on the final build. Never delete a failure, weaken an assertion or count earlier results as a pass on changed code. Remove temporary probes, restore simulation settings and release only test sessions you created.
4. Report build and mode, cases passed out of planned, failures by severity, untested or blocked cases and exclusions, evidence paths, regressions added and remaining risks. Distinguish fixture coverage from Studio play. If interrupted, save the next case, setup and blocker so the next run can resume. Never claim the game is bug free.
