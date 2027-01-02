# Models, Maps, And World Building

Use for terrain, structures, props, procedural construction, generated models, scene composition, and traversal. Inspect existing place content and source mappings before adding or replacing geometry.

## Blockout And Scale

- Describe spawn, zones, connections, landmarks, interaction points, hazards, and recovery/respawn paths. Block out the first playable route before decorating the full map.
- Test scale with the project's actual avatar rig, allowed avatar sizes, camera, movement/jump settings, and NPC/vehicle dimensions. Do not assume one universal avatar, doorway, or jump size.
- Use a consistent coordinate convention and meaningful zone/model names. Keep gameplay tags and interaction anchors aligned with the code's contracts.

When the brief asks for [Painterly 3D Pixel Art](painterly.md), keep the tested route and dress the same landmarks in the clearing mockup.

## Choose The Production Method

- Use parts or deterministic procedural construction for simple geometry and tunable structures. For one that comes in several sizes, such as a fence or a staircase, consider a [`ProceduralModel`](https://create.roblox.com/docs/parts/procedural-models.md), which rebuilds itself from its attributes.
- To make one cliff or path look different from the rest of its material, give it its own [terrain material slot](https://create.roblox.com/docs/parts/custom-terrain-materials.md). `SetMaterialColor()` and `SetBaseMaterialOverride()` change that material everywhere.
- Settle the look of a hero prop or a landmark in a [Three.js mockup](threejs-mockups.md) before producing it.
- Use existing mesh/DCC workflows or available generation tools for distinctive shapes and hero props. Discover actual tool capabilities; do not assume mesh or scene generation is installed.
- Reuse reviewed project assets first. For Creator Store/Toolbox intake and uploads, load `asset-pipeline.md`.
- Keep reusable templates in the project's asset containers and place only active instances in `Workspace`. Preserve source models and generation parameters so revisions remain reproducible.

Use the [five views](visual-diagnostics.md#five-views) for playable models and routes. Inspect generated/imported geometry from several angles. Check silhouette, materials, avatar scale, pivot/orientation, and moving-part structure before repeating it across a map.

## Incremental Construction

- Build in bounded zones or small subtrees. Give procedural output a deterministic seed and a clearly owned destination so reruns update that output without deleting unrelated work or duplicating the map.
- For saved procedural worlds, retain the generator version, parameters, and player edits alongside the seed. Derive independent random streams or coordinate-based samples per chunk/feature so traversal order or an extra random call does not shift unrelated content. Rebuilding from a seed alone is insufficient after generator changes; test repeatability and migration before replacing saved content.
- Keep long operations responsive with bounded batches and yields where the chosen tool/runtime supports them. Inspect each result before starting the next dependent operation.
- Set anchoring, assemblies, collision groups, and `CanCollide`/`CanTouch`/`CanQuery` deliberately. Use simple collision for decoration where appropriate and test collision on gameplay surfaces.
- Keep moving assemblies and constraints coherent; do not anchor every generated part indiscriminately. Use the project's pivot conventions without requiring `PrimaryPart` for every model.
- Apply lighting, atmosphere, audio, and VFX after the route is playable. Profile on target devices; fixed part/triangle counts are not universal performance budgets.

## Traversal And Streaming Checks

Record a [short boundary pass](gameplay-checks.md#inspect-a-camera-pass) for an important landmark. Keep the route and camera fixed across revisions.

Walk the route as a player, not only with the editor camera. Check spawn clearance, doors/stairs/jumps, camera obstruction, checkpoints, respawn, interaction reach, boundaries, and recovery from falls or stuck states. Capture representative views to review visual problems; screenshots alone do not establish playability.

Inspect the place's streaming settings and current [instance streaming documentation](https://create.roblox.com/docs/workspace/streaming) before changing them. Test travel, respawn, and distant interactions with streamed content; client scripts must tolerate world instances arriving and leaving. Use per-model persistence selectively rather than keeping the whole map resident. To keep distant scenery visible, consider [SLIM](https://create.roblox.com/docs/workspace/streaming/slim.md) (`Model.LevelOfDetail`) for static models before raising the streaming radius. It is in beta and needs a published place with Team Create on.

For multiplayer interactions, check ownership and collision from more than one client. Use the [Studio testing modes](https://create.roblox.com/docs/studio/testing-modes) supported by the installed version, including device/network simulation when relevant. Record traversal and performance checks actually run, and leave unavailable checks explicit.
