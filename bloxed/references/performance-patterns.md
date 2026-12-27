# Performance Patterns

Use after identifying a bottleneck, or when designing a workload with a known scale requirement. These are choices to measure, not a requirement to add a pool, grid, custom scheduler, or rendering system to every feature.

## Budgets And Measurement

- State target devices, graphics quality, resolution, and representative player/NPC/effect counts. A display target of `fps` gives `1000 / fps` milliseconds per frame; that is the frame's budget, not an allowance for every script.
- Measure client rendering/frame time separately from server simulation, memory, network traffic, and join/load time. Inspect spikes as well as typical frames with MicroProfiler, Script Profiler, and the relevant counters.
- Compare before/after under the same scene and workload. Record the metric improved and any memory, visual, response-time, or correctness cost. Studio device simulation helps with layout/input but does not establish actual target-device performance.

## Reuse And Pooling

- Pool repeatedly created effect/projectile containers when measured allocation or instance churn warrants it. Use native ParticleEmitters for their particles rather than implementing a Luau object per particle by default.
- Bound capacity and define overflow behavior: omit an optional effect, recycle an eligible effect, or grow outside the critical path. Do not silently drop gameplay-required work when a cosmetic pool fills.
- On release/acquire, reset timers, targets, transforms, velocity, collision flags, trails/particles, sounds, and listeners as applicable. Cancel or invalidate old callbacks/tweens so a previous lifetime cannot mutate a reused object.
- Pooling trades allocation churn for retained memory. Measure active updates/rendering separately; reusing an instance does not make those costs disappear.

## Scheduling And Spatial Work

- Prefer events to polling. Time-slice expensive, delay-tolerant decisions such as perception or path replanning with a bounded queue/batch and a maximum acceptable response delay. Keep urgent combat/input work on the cadence its rules require.
- Spread costly jobs by workload, not only agent index. Account for elapsed time since an agent's last update, cancel work for removed agents, and reject stale path/target results. Avoid a catch-up burst that recreates the original spike.
- Use Roblox's filtered spatial queries before scanning every pair of Instances. A custom grid/tree can help virtual entities or other measured data workloads; choose cells and neighbors from the query radius and full 3D extents, and maintain membership as entities move or disappear.
- Keep yielding batch work outside atomic or non-yielding operations such as DataStore update transforms. Time slicing changes scheduling, not transaction safety.

## Rendering And World Cost

- Reuse compatible mesh/texture asset IDs and materials so Roblox can take advantage of native instancing. Do not promise one draw call merely because objects look identical, or merge a whole map in a way that defeats culling, streaming, or gameplay boundaries.
- For transparency overdraw, reduce overlapping layers and screen coverage as well as particle rate/lifetime. Profile UI, particles, shadows, and dense scenes at representative camera distances and device quality.
- Evaluate documented mesh fidelity/LOD and instance streaming controls before building custom substitutes. For image atlases, verify actual UI behavior and filtering/padding; an atlas alone does not guarantee one batch.
- Treat custom GLSL, draw submission, render targets, near-plane tuning, and physics solver options from other engines as API-dependent requests. Verify a current documented Roblox path before promising them; do not translate those recipes into invented APIs or per-frame server loops.
- Offscreen presentation can sometimes update less often, but camera visibility must not disable authoritative damage, collisions, timers, or AI rules. For world streaming and procedural generation, use `world-building.md`.

## Test the boundary

For custom detail levels, choose by projected size and try separate entry and exit thresholds. For example, enter high detail above 110 pixels and leave below 90. For custom chunk retention, unload farther out than the load radius. Start with native controls. Pace back and forth, then travel quickly and return after a respawn. Confirm gameplay and collision survive a visual transition.

[Measure a camera pass](gameplay-checks.md#inspect-a-camera-pass) from near, typical and distant views with overlapping effects. Compare peak layers, frame time and legibility with one emitter disabled. Keep the baseline and the first problematic frame.

## Current Sources

- [Identify performance issues](https://create.roblox.com/docs/performance-optimization/identify): profiling and bottleneck selection.
- [Improve performance](https://create.roblox.com/docs/performance-optimization/improve): native instancing, rendering cost, and script optimization.
- [Design for performance](https://create.roblox.com/docs/performance-optimization/design): device limits, asset reuse, streaming, and measurement constraints.
- [WorldRoot](https://create.roblox.com/docs/reference/engine/classes/WorldRoot.md): native spatial query behavior.
