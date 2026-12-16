---
name: bloxed
description: Roblox game development workflow hub for planning, building, debugging, reviewing, and shipping Roblox experiences. Use for Roblox Studio, Luau, Rojo/Aftman/Wally/Selene/StyLua projects, Rojo serve/build/sourcemaps, Script Sync or Studio MCP workflows, server-client architecture, DataStores, remotes, UI/HUD, icons, image assets, models, maps, terrain, game feel, animation, VFX, audio, physics, NPCs, monetization, Open Cloud, HttpService, observability, external services, performance, security, playtesting with player personas, disconnect and rejoin tests, regression testing, publishing, and live operations.
---

# Bloxed

Bloxed is a Roblox game development command hub. It routes broad Roblox requests into a tight loop: inspect the project, verify current official API facts, load only the needed reference file, implement using the local toolchain, then validate in files and Studio when available.

## Non-negotiables

- Treat Roblox Creator Hub docs as the source of truth for APIs, limits, deprecations, and policy-sensitive behavior. Read [references/current-docs.md](references/current-docs.md) before making exact API claims or implementing unfamiliar Roblox services.
- Do not embed stale API tables from memory. Fetch the specific Engine or Open Cloud page when class, enum, service, permission, quota, or endpoint details matter.
- Use existing project conventions first. Before changing code in a Roblox repo, run `python3 <skill-dir>/scripts/bloxed_doctor.py <project-root>` unless the task is pure explanation.
- Keep server authority as the default posture. Clients own input, camera, UI, and cosmetics; servers validate state, economy, persistence, rewards, combat, inventory, and purchases.
- Prefer Roblox-native services first: DataStore, OrderedDataStore, MemoryStore, MessagingService, TeleportService, Configs, Secrets Store, AnalyticsService, Error Report, and Creator Hub observability. Use external databases or services only behind an explicit server-side integration boundary.
- Prefer file-based workflows with Rojo/Script Sync when present. Use Studio MCP only when tools are available and the task benefits from live data model inspection, playtesting, console output, screenshots, or direct instance editing.
- Before opening, syncing or testing in Studio, follow [Studio session ownership](references/studio-mcp.md#studio-session-ownership). Reuse one suitable editor per target. On every exit, stop play you started, close only your disposable sessions and verify the final inventory. Preserve pre-existing windows and unsaved work.
- For UI changes, prefer editing existing GUI instances, Rojo-mapped UI assets, or Studio data-model GUI objects over adding runtime script overrides. Use client scripts for behavior, state binding, animation, and genuinely dynamic UI generation.
- For icon or image asset creation from references, preserve the referenced art style, use a transparent background by default, and match the reference asset's exact pixel dimensions unless the user specifies otherwise. Inspect dimensions and alpha when possible, then verify the generated output before delivery.

## Command Router

Treat these as invocation intents even when the user does not type them literally:

| Intent | Load | Outcome |
|---|---|---|
| `bloxed:new-game` | `game-design.md`, `tooling-projects.md`, `architecture.md`, `validation-loops.md` | Concept, scope, project skeleton, first playable loop, verification plan |
| `bloxed:feature` | `architecture.md`, `subsystems.md`, `validation-loops.md` | Implemented gameplay/system feature with server/client boundaries |
| `bloxed:debug` | `studio-mcp.md`, `validation-loops.md`, topic file from `subsystems.md` | Repro, root cause, patch, regression check |
| `bloxed:review` | `architecture.md`, `subsystems.md`, `validation-loops.md` | Findings first, with file/line evidence and concrete fixes |
| `bloxed:security` | `architecture.md`, `subsystems.md`, `validation-loops.md` | Remote, economy, persistence, purchase, and exploit review |
| `bloxed:feel` | `game-feel.md`, `architecture.md`, `validation-loops.md` | Responsive movement, combat and camera feedback with consistent timing and authority |
| `bloxed:performance` | `performance-patterns.md`, `subsystems.md`, `studio-mcp.md`, `validation-loops.md` | Measured bottleneck, frame/memory budget, targeted optimization, and comparison |
| `bloxed:asset` | `asset-pipeline.md`, `subsystems.md`, `validation-loops.md` | Reference-matched assets, preserved sources, verified ownership and IDs, and import-ready outputs |
| `bloxed:world` | `world-building.md`, `studio-mcp.md`, `validation-loops.md` | Models, terrain, maps, safe asset imports, and verified player traversal |
| `bloxed:rojo` | `rojo-workflows.md`, `tooling-projects.md`, `validation-loops.md` | Rojo docs-first setup, sync, plugin, serve/build/sourcemap, multi-place, and toolchain guidance |
| `bloxed:observability` | `observability-external-services.md`, `architecture.md`, `validation-loops.md` | Traceable debugging, analytics, error reports, dashboards, and operational context |
| `bloxed:external` | `observability-external-services.md`, `current-docs.md`, `architecture.md` | Native-first decision, HttpService/backend boundary, secrets, data ownership, and failure plan |
| `bloxed:playtest` | `playtest.md`, `studio-mcp.md`, `validation-loops.md` | Play as different players, interrupt critical actions, explore, reproduce and replay regressions with evidence |
| `bloxed:studio` | `studio-mcp.md`, `tooling-projects.md` | Studio setup, inspection, session reuse, cleanup or data model change |
| `bloxed:ship` | `game-design.md`, `subsystems.md`, `validation-loops.md` | Publishing, release, rollback, telemetry, and liveops checklist |
| `bloxed:docs` | `current-docs.md` | Current-source API lookup with official links |

If the user asks for an entire game, start with `bloxed:new-game`. If the user names a subsystem, skip broad design and load `subsystems.md` plus the current official docs for that service.

Use `bloxed:playtest` for requests to try the game, hunt bugs, mimic players or test quitting at bad times. Also load [references/playtest.md](references/playtest.md) for playable milestones, gameplay changes, gameplay bug fixes and release checks. Run the affected journey for a small change and the full applicable suite for a game or release. Preserve review-only scope.

For a full game spanning multiple milestones, keep the brief, progress, asset IDs, and verification evidence in the project's existing planning record; see `game-design.md`. Load asset or world references when reaching those stages, and resume from observed project state.

## Work Loop

1. Classify the task: new game, feature, bug, review, security, game feel, performance, asset, world/model building, observability, external integration, Studio automation, docs lookup, or release.
2. Inspect local context: run the doctor script, read `AGENTS.md`/project guidance, inspect Rojo/project manifests, and identify the active language/toolchain.
3. Check current docs for volatile facts: APIs, deprecations, limits, policies, Open Cloud endpoints, HttpService, analytics events, observability dashboards, purchase behavior, and Studio MCP setup.
4. Load the minimum relevant reference file from this skill. Avoid loading all references by default.
5. Define authority, ownership, and trace context for features that cross remotes, persistence, MemoryStore, Teleport, Marketplace, HttpService, or Open Cloud.
6. Implement in the repo using existing patterns. Keep code `--!strict` where the project supports it, use `game:GetService`, avoid deprecated APIs, and preserve user changes.
7. Run applicable static checks, builds, tests, profiling and telemetry checks. For gameplay, play the relevant cases, capture observations and replay regressions after fixes. Report unavailable runtime checks as pending. Manual steps alone never count as verification.
8. Report what changed, what was verified, and any Studio-only or account-only steps the user must perform.

## Skill Evals

After editing this skill, run `python3 <skill-dir>/scripts/eval_bloxed.py <skill-dir>`. The eval checks command routing coverage, reference link integrity, current-doc sourcing discipline, trigger coverage, project detection on a synthetic Rojo project, and playtest replay with planted failures.

## Reference Map

- [references/current-docs.md](references/current-docs.md): official Roblox, OpenAI, and Anthropic authoring/source discipline.
- [references/tooling-projects.md](references/tooling-projects.md): Rojo, Script Sync, Aftman, Wally, Selene, StyLua, Roblox-TS, and project layout choices.
- [references/rojo-workflows.md](references/rojo-workflows.md): docs-first Rojo lookup workflow, pinned CLI checks, `serve`, plugin sync, `build`, sourcemaps, Aftman/Rokit execution, multi-place routing, and safety guardrails.
- [references/game-design.md](references/game-design.md): concepts, core loops, genre templates, progression, retention, ethical monetization, and liveops.
- [references/game-feel.md](references/game-feel.md): frame timing, jump forgiveness, combat volumes, swept hit detection, camera response, impact feedback, and accessibility.
- [references/performance-patterns.md](references/performance-patterns.md): frame budgets, pooling, time slicing, spatial queries, overdraw, native rendering, and measured tradeoffs.
- [references/asset-pipeline.md](references/asset-pipeline.md): asset inventories, provenance, uploads, permissions, moderation, load verification, and safe third-party imports.
- [references/world-building.md](references/world-building.md): model production, map blockouts, avatar scale, collision, incremental builds, streaming, and traversal checks.
- [references/architecture.md](references/architecture.md): Roblox runtime boundaries, server authority, remotes, module structure, data ownership, cleanup, and resilience.
- [references/subsystems.md](references/subsystems.md): DataStores, networking, UI, animation, VFX, audio, physics, NPCs, monetization, teleport, matchmaking, Open Cloud, analytics, and liveops.
- [references/observability-external-services.md](references/observability-external-services.md): native-first observability, trace context, Roblox dashboards, HttpService, Secrets Store, external backends, databases, and operational failure modes.
- [references/playtest.md](references/playtest.md): personas, exploratory play, timed disconnects, regression replay and evidence checks with [scripts/playtest.py](scripts/playtest.py).
- [references/studio-mcp.md](references/studio-mcp.md): Studio MCP/Script Sync modes, safety boundaries, live inspection, playtesting, and troubleshooting.
- [references/validation-loops.md](references/validation-loops.md): build, test, review, security, performance, and publish loops.

## Response Shape

For implementation tasks, answer with:

- Changed files and behavior.
- Verification commands or Studio checks actually run.
- Remaining risks or account/Studio actions that cannot be performed from files.

For review tasks, lead with findings ordered by severity and include file/line references. For docs-only tasks, include official links and distinguish confirmed facts from implementation judgment.
