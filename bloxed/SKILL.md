---
name: bloxed
description: Build, debug, review, playtest and ship Roblox experiences. Use for Luau, Roblox Studio and MCP, Rojo, gameplay, DataStores, remotes, UI, assets, Blender R15 characters and animations, Three.js mockups, Painterly 3D Pixel Art, sound design, environments, performance and live operations.
license: MIT
---

# Bloxed

Follow the project's instructions and source mappings. Before changing Roblox code, run `python3 <skill-dir>/scripts/bloxed_doctor.py <project-root>` for project and tool detection. Before writing code that touches engine APIs, fetch Roblox's [best practices list](https://create.roblox.com/docs/best-practices.json) and follow the `guidance` of each feature that applies. It names the current systems and what they replace, and it is newer than your training. Verify limits, deprecations and policies in current Creator Hub docs.

## Choose a starting point

Match the request even without a command. Read only the relevant section. Follow other links when the task reaches that boundary.

| Intent | Start here |
|---|---|
| `bloxed:new-game` | [First playable loop and milestones](references/game-design.md) |
| `bloxed:feature` | [UI, persistence, purchases and other subsystems](references/subsystems.md) |
| `bloxed:debug` | [Reproduction and regression](references/validation-loops.md#bug-loop) |
| `bloxed:review` | [Architecture and authority](references/architecture.md) |
| `bloxed:security` | [Trust boundaries and defensive checks](references/validation-loops.md#security-loop) |
| `bloxed:compare` | [Compare game feel, replay collisions and check surfaces, detail, streaming and overdraw](references/gameplay-checks.md) |
| `bloxed:feel` | [Movement, combat and camera feedback](references/game-feel.md) |
| `bloxed:performance` | [Profiling and frame budgets](references/performance-patterns.md) |
| `bloxed:asset` | [Icons, reference matching, imports and ownership](references/asset-pipeline.md) |
| `bloxed:character` | [Blender R15 modeling, animation and FBX-to-Roblox export](references/blender-r15.md) |
| `bloxed:mockup` | [Settle a look in Three.js before building it in Roblox](references/threejs-mockups.md) |
| `bloxed:painterly` | [Painterly 3D Pixel Art on request, from clearing study to Roblox](references/painterly.md) |
| `bloxed:sound` | [Sound effects, ambience, mixing and silent or late audio](references/sound-design.md) |
| `bloxed:visual` | [Diagnose scale, lighting, contact and motion](references/visual-diagnostics.md) |
| `bloxed:world` | [Models, greyboxes and traversal](references/world-building.md) |
| `bloxed:rojo` | [Sync, builds and sourcemaps](references/rojo-workflows.md) |
| `bloxed:observability` | [Tracing, errors and analytics](references/observability-external-services.md) |
| `bloxed:external` | [Server integrations and secrets](references/observability-external-services.md) |
| `bloxed:playtest` | [Player journeys, disconnects and replay](references/playtest.md) |
| `bloxed:studio` | [Studio session ownership and MCP](references/studio-mcp.md) |
| `bloxed:ship` | [Release and rollback](references/validation-loops.md#publish-loop) |
| `bloxed:docs` | [Engine and Open Cloud sources](references/current-docs.md) |

For project setup see [tooling](references/tooling-projects.md). For interactive choices compare [intended, alternative and recovery paths](references/playtest-evidence.md).

For generated or existing Roblox interfaces, [check what players expect each action to do](references/subsystems.md#player-facing-actions) when building or reviewing the UI.

## Boundaries

- Clients express intent. Servers validate and own consequential state, rewards, inventory and purchases. Prefer Roblox services and keep secrets on the server.
- Filter text players write on the server and [limit how often they can change it](references/subsystems.md#player-written-text) before anyone else sees it.
- Before Studio work, follow [Studio session ownership](references/studio-mcp.md#studio-session-ownership). Keep Studio in the background unless the user requests focus. For a new disposable Mac test, use the bundled [background launcher](references/studio-mcp.md#disposable-studio-tests-on-mac). Preserve borrowed editors and unsaved work. Verify that every editor you launched for testing exits.
- Verify [test isolation](references/validation-loops.md#persistence-loop) before persistence or purchase tests. Never publish or overwrite a place without explicit approval.
- Never upload reference images, character sheets, concept art or third-party study captures to Roblox—including via `store_image`, `upload_image`, `generate_mesh` (`hintImage`) or Open Cloud. Keep references strictly local and ask before any Roblox cloud upload, since uploads run automated moderation against the signed-in account and can suspend it.
- For gameplay changes, play the affected journey and replay regressions. Run applicable full coverage for release. Report what passed, failed or remains untested. Keep simulated checks distinct from Studio evidence. Preserve review-only scope.

After editing this skill run `python3 <skill-dir>/scripts/eval_bloxed.py <skill-dir>`.
