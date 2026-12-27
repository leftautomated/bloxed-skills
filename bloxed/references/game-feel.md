# Game Feel, Timing, And Feedback

Use for movement responsiveness, jump forgiveness, combat contact, camera behavior, and impact feedback. Choose mechanics that support the requested experience; extend its existing controllers instead of replacing Roblox movement or camera behavior by default.

## Frame Timing

- Express rates in units per second and apply elapsed seconds once when integrating them. Do not multiply engine-managed motion or TweenService animation by delta time again.
- For exponential smoothing with response rate `k`, use `alpha = 1 - math.exp(-k * dt)` rather than a fixed per-frame lerp factor. Use TweenService for motion with a known endpoint/duration, and CFrame operations for orientation instead of independently blending Euler angles through wraparound.
- Use the appropriate clock for each rule. Clamping a cosmetic integration step can limit visual jumps, but discarding elapsed time must not extend authoritative cooldowns, invulnerability, or reward timers. Use server-owned deadlines for those rules.
- Choose update phases from current RunService docs. Keep render callbacks small and client-only where required; use explicit render priority when composing camera effects. A custom fixed-step loop is appropriate only for simulation the project owns, with bounded catch-up and an overload policy. Do not hand-step Roblox physics or assume fixed ticks alone guarantee deterministic results.

## Jump Forgiveness And Input

- Coyote time accepts a jump briefly after leaving valid ground; input buffering remembers an early press until jumping becomes allowed. Keep these windows independent, tunable, and tied to the current controller's grounded/action state.
- Consume a buffered press and any applicable grace opportunity when a jump succeeds. Prevent stale grounded state from immediately rearming the grace window after takeoff; holding a button must not create extra jumps accidentally.
- Clear pending input on death, respawn, controller teardown, and transitions that invalidate the action. Decide explicitly which buffers survive landing, stun, recovery, or a rejected request.
- Read gameplay input through [input actions](subsystems.md#ui-input-and-ux). When `Workspace.AuthorityMode` is `Server`, keep buffers, grace windows and movement state inside the shared `BindToSimulation` callback. Store state in attributes and time it with `time()`, which rewinds during resimulation. Play effects from render callbacks so a replay does not repeat them.
- Preserve existing acceleration, braking, air control, and movement abilities unless the task calls for changing them. Validate consequential movement/state transitions on the server while keeping local input feedback responsive.

## Combat Contact And Fast Objects

- Separate attack hit volumes, damage-receiving volumes, and visible geometry. Define startup, active, and recovery states; use animation markers for presentation without treating a client marker as authoritative permission to deal damage.
- Deduplicate targets per attack instance or explicitly defined multi-hit interval. Do not reset the hit-target set every frame, and keep it separate from a defender's server-owned invulnerability deadline.
- For a fast projectile, query the swept displacement from its previous to next position using the appropriate ray or shape cast rather than relying only on endpoint overlaps or `Touched`. Filter the shooter and irrelevant geometry; handle spawning inside geometry and moving targets according to the mechanic.
- Use current WorldRoot query APIs and parameters. Bounding-volume overlaps identify candidates, not necessarily an exact combat hit. Validate the actual hit rule, ownership, range, line of sight, and target state before server damage; use surface normals for oriented impact effects or intentional reflections.

## Camera And Impact Feedback

- For a custom follow camera, choose deadzone, look-ahead, damping, and obstruction behavior to fit the genre. Compose feedback relative to a stable base pose in a known update order, and clean up bindings on controller replacement or respawn.
- Drive shake with a capped intensity that decays over time and coherent noise. Do not accumulate offsets into the base camera or unintentionally change the aim ray. Provide reduced-motion or shake-strength controls.
- Coordinate animation, [audio](sound-design.md), particles, and optional visual squash/stretch around the same event. Keep cosmetic deformation separate from authoritative collision and rig dimensions; use BillboardGui for world-space labels when appropriate.
- Distinguish cosmetic hit stop from a gameplay stun. A local animation pause must not freeze the whole simulation, alter unrelated timers, or grant invulnerability. If stopping movement affects combat, the server owns its duration and rules; input, UI, and unrelated actors should remain responsive.

## Tune one variable

Try these starting ranges only for a new prototype. Keep existing design targets for a shipped controller.

| Goal | First comparison | Reject the change if |
|---|---|---|
| Precise platforming | Compare 60 to 120 ms of ledge grace and 70 to 140 ms of buffering separately. Use the shorter end for strict timing. | A held press jumps twice or a stale press survives a reset. |
| Responsive traversal | Try 80 to 180 ms to full speed for quick turns, 200 to 400 ms for heavier movement. | The avatar overshoots its intended stopping distance or reverses more slowly at low fps. |
| Follow camera | Try response rates of 8 to 16 per second. Start higher for close aiming and lower for exploration. | Aim drifts after a shake, or the view hides a needed landing. |
| Combat | Compare no stop with 30 to 80 ms of visual hit stop. Use less on frequent light attacks. Start with shake off for precise aim. | Active damage extends, inputs disappear or the stop obscures the next warning. |

Run the [paired simulation and measured course](gameplay-checks.md) and verify the selected tuning in play.

## Verification

Compare the affected mechanic at low and high frame rates and through a long-frame interruption. Check one accepted press produces one action, repeated contacts follow the intended damage cadence, and buffering cannot bypass cooldown/stun rules. Test rejection, death/respawn, latency, and camera teardown when relevant. Verify reduced-motion settings and the actual aiming/hit path, not only the visible effect.

## Current Sources

- [RunService](https://create.roblox.com/docs/reference/engine/classes/RunService.md) and [task scheduler](https://create.roblox.com/docs/performance-optimization/microprofiler/task-scheduler): timing, update phases, and render ordering.
- [WorldRoot](https://create.roblox.com/docs/reference/engine/classes/WorldRoot.md) and [raycasting](https://create.roblox.com/docs/workspace/raycasting): spatial query semantics and filtering.
- [CFrame](https://create.roblox.com/docs/reference/engine/datatypes/CFrame.md) and [BillboardGui](https://create.roblox.com/docs/reference/engine/classes/BillboardGui): native orientation and world-space UI.
