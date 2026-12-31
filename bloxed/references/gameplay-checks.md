# Compare game feel and check a replay

Use a repeatable example to isolate the symptom. Then repeat it with the project's controls in an isolated place. The local tools run without Studio and cannot verify the origin of a trace. Keep evidence from [actual play](playtest.md) separate. Use Node 20 or newer and Python 3.9 or newer for meshes.

```sh
G="$SKILL_DIR/assets/threejs-mockup/gameplay"
node "$G/cli.mjs" preview > comparison.html
node "$G/cli.mjs" plan > course.json
node "$G/cli.mjs" sample > simulated.json
node "$G/cli.mjs" check simulated.json
node "$G/cli.mjs" scene "$G/pass.json"
node "$G/cli.mjs" surfaces draft/out/model.glb
```

Open the local HTML to scrub two synchronized views. Change one setting at a time. Try the landing and ledge separately. Use impact for hit stop, shake and particle count. Promote a revision to the original to isolate the next change. Save the settings and per frame measurements with the build. This comparison file contains two visual tracks. The checker takes a different file with six observed runs. A finding returns exit 1. Treat missing, malformed or incomplete evidence as untested.

## Replay the course

Give a reviewed project driver the six schedules from `plan`. Each is two seconds at 30, 60 or 120 fps, with or without a gap in updates from 400 to 550 ms. Preserve event times across the gap. Run the cases independently from a reset. Units are milliseconds and studs, velocities are studs per second. These are controlled fixture rules. For other movement rules, write expectations from that game's design before recording.

Return JSON with a descriptive `source` (build, driver and evidence location) and a `runs` array. Each row identifies its `fps` and boolean `hitch`. Collect the following fields independently. Use `sample` only to see the shape or test the checker.

| Observations | Inputs and checks |
|---|---|
| `landing`, `ledge` | Two counts each. Hold a single press 99 then 101 ms before touching down or after leaving a ledge at 500 ms. For this 100 ms window expect one action then zero. Count through release, including any accidental repeat. |
| `arcs.landing`, `arcs.ledge` | For the successful 99 ms press, record `peak` (maximum sampled height above platform level from takeoff), `airMs` (takeoff to first grounded sample) and `landingX` (position at that sample). Use launch times 500 and 599 ms, vertical speed 14 studs per second, gravity 36 studs per second squared and the travel ramp without hit stop. On the ledge include the preceding 99 ms of free fall. Allow 0.02 stud and 1 ms. |
| `travel` | Position at 100, 400 and 2000 ms. Start at rest, accelerate linearly to 8 over 160 ms. Freeze travel for 60 ms at 830 ms and release at 1450 ms of movement time. Tolerance is 0.02 stud. |
| `peakPx`, `driftPx` | Peak magnitude and final offset of the impact shake against the unshaken camera. Apply a 4 px shake at contact. Check the aim ray independently. |
| `hits` | One boolean per speed, in order. Fire from zero toward a stationary thin wall. Record the first server contact for each shot. |
| `damage` | Record one target id for every server damage event, retaining repeats. Sweep a stationary attack over the supplied moving points during the active interval. Include startup and recovery in the recording. |

Run `check observations.json`. Replay a dropped press, a duplicate hit and a stuck camera as negative controls. For a game without this exact fixture, use [interaction cases](playtest-evidence.md) with project specific counts, markers and deadlines. Keep human judgements about responsiveness alongside timing results.

## Inspect a camera pass

`pass.json` is a short synthetic example. Repeat a small head on movement back and forth about one intended detail or load boundary. Use increasing `ms`, vertical `fov` in degrees and viewport `aspect` as width divided by height. Combine all simultaneous particle quads in each frame as `[right, up, forward, width, height]` in camera space in studs. The checker clips each projected rectangle and sums its screen fraction. Choose the mean layer `budget` from measurements on a target device. Behind camera quads contribute zero. This estimates coverage only. Check GPU time separately.

For a landmark, record at least five frames with two direction reversals, fixed lighting, no occlusion and a tracked surface patch. Include `landmark` on every frame or omit it everywhere for coverage alone. Record distance, detail name, loaded and visible flags, whether the route requires visibility, silhouette area as a frame fraction and patch luminance from 0 to 1. Two detail changes or one reload are tolerated for this short pass. Inspect any further churn, any missing required landmark, over 30% change in distance and zoom corrected area, or a luminance reversal above 0.25 returning within 0.05. A lighting change or turn can also trigger these heuristics. Replay with the suspect layer removed.

## Inspect a model

Run `surfaces` on the local exported GLB from the [mockup](threejs-mockups.md). The report gives counts and example face ids. Check for overlapping parallel triangles within 0.0001 stud (override with `--gap`), normals opposed to winding, reversed closed shells, inconsistent adjacent edges and collapsed or severely stretched UVs. These are craft warnings. Confirm from a moving camera. Review deliberate double sided surfaces, mirrored transforms and untextured meshes before making changes. No command approves or sends an asset.

The [Game Dev Cheat Sheet](https://gamedev-cheatsheet.com/) illustrates the timing and drawing concepts behind these exercises.
