# Evidence for an interactive feature

Use the [playtest workflow](playtest.md) for scope, isolation, Studio ownership and logging. For a meaningful choice, identify the player goal, the choice, the visible or audible result, how to recover and one outcome that would reject the build. Pick a small encounter with a repeatable start.

## Compare three runs

Use the existing test suite or generate cases with the helper. Repeat `--interaction` for independent choices. Use `--action` separately for consequential disconnect windows. Keep the baseline, relevant personas and exploration.

```sh
python3 "$SKILL_DIR/scripts/playtest.py" plan --persona newcomer --interaction gate --seed 17 > suite.json
```

Fill in the steps and expected observations before running. For each group, give all three cases the same first setup step and mode, then distinct input sequences. Reset the same profile, spawn, camera, world state and counters before each run. Observe the starting state to catch a failed reset. Keep movement and camera under normal player control. Define the expected differences from the actual rules.

For example, start outside a closed gate with the player in control. Count accepted openings on the server and check traversal and camera behavior on the client. Include intermediate observations when a final state could hide a bug.

| Case under `cases` | Input after setup | Example observations in `expect` |
|---|---|---|
| `interaction/gate/intended` | Activate once, cross and turn around. | `server.opens` = 1, `client.crossed` = true, `client.keptControl` = true |
| `interaction/gate/alternative` | Pass the prompt without activating. | `server.opens` = 0, `client.crossed` = false, `client.keptControl` = true |
| `interaction/gate/recovery` | Attempt to cross while closed, back up, activate and retry. | `client.blockedFirst` = true, `server.opens` = 1, `client.crossed` = true |

These keys are examples for project instrumentation. Measure them independently of the expected values. For purely local behavior use client observations. For shared changes also inspect the authoritative outcome and what another player sees where relevant.

If control passes from a scripted sequence to a player, interrupt at an awkward moment and steer away from the scripted path. Check camera ownership, input, time scale and score immediately and again after reset. When timing matters, replay with a short hitch near the decision and compare the authoritative outcome.

For movement and combat use the [six timing schedules](gameplay-checks.md#replay-the-course) to exercise presses around transitions, moving contacts and damage deduplication.

## Preserve the comparison

- Record build, seed, starting observations, actual inputs and timing. Align the first two traces at the choice. Mark the first differing state or frame, whether it was expected and the first unexpected result. If there is no difference where one was required, keep both traces.
- Include a local trace or capture location in each row's `evidence`. Label scripted input, human play, simulation and offline renders separately. A grid replay can show a reachable route. Camera clearance and control still need runtime evidence.
- Run `check` or `run` as described in [replay and check evidence](playtest.md#replay-and-check-evidence). The helper checks plan structure and recorded observations. It cannot verify that a reset actually occurred or inspect a video. Keep missing observations untested.
- Replay all three on the repaired build, including after replacing a greybox with art. Keep the failed run, the revision, the exact replay command and the remaining uncertainty. Use a fresh approach or seed to check whether a cue works beyond the original case.
