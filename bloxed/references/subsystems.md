# Subsystem Routes

Use this reference after identifying the system being designed, changed, or reviewed. For exact APIs, fetch the relevant current docs from `current-docs.md`.

For measured bottlenecks in any subsystem, load `performance-patterns.md` to choose among pooling, time slicing, spatial queries, and native rendering/streaming controls.

## Persistence And Profiles

Use for player data, settings, inventory, stats, progress, leaderboards, bans, and cross-server state.

- Choose DataStore for durable data, OrderedDataStore for sorted leaderboards, MemoryStore for short-lived cross-server coordination, and Open Cloud for external management.
- Use Configs for read-only live tuning and Secrets Store for external API credentials.
- Prefer profile/session-lock patterns for player state.
- Use `UpdateAsync` for concurrent mutation.
- Keep transforms pure and non-yielding.
- Add schema versioning, defaults, migration, and recovery.
- Verify Studio API access and use an isolated test experience before persistent tests; places within one experience share DataStores. See `validation-loops.md` for test adapters and namespaces.

## Networking And Multiplayer

Use for RemoteEvents, RemoteFunctions, BindableEvents, replication, party systems, combat, trades, and state sync.

- Server owns truth; client requests intent.
- Validate payload type, ownership, cooldown, spatial plausibility, and state transition.
- Prefer small, explicit remote contracts over generic "do action" remotes.
- Use attributes, CollectionService tags, and replicated value objects only where they fit the data's replication model.
- For high-frequency effects, replicate intent or seed data and let clients render locally.

## UI, Input, And UX

Use for HUDs, menus, onboarding, shop UI, inventory, mobile controls, controller support, accessibility, and UI animation.

- Keep UI responsive across phone, tablet, desktop, and console.
- Use scale-based layout and constraints instead of fixed pixels where possible.
- Keep the client UI as display/input; server verifies all consequential actions.
- Treat the GUI tree as the visual source of truth. Update `StarterGui`, Rojo-mapped `.rbxmx`/model assets, or existing UI components before adding LocalScripts that override layout, colors, labels, or visibility at runtime.
- Use scripts for interaction logic, data binding, animations, responsive behavior, and dynamic repeated content, not as a substitute for persistent GUI edits.
- Respect safe areas and input modality.
- For ViewportFrame previews, verify actual supported visual features before relying on particles, beams, trails, or lighting assumptions.

## Icon And Image Assets

Use for icons, thumbnails, badges, UI sprites, generated game imagery, and imported image assets.

- Match any referenced image or icon art style before changing rendering detail, palette, outline weight, lighting, or perspective.
- Use transparent backgrounds by default for icons and UI sprites.
- Preserve the referenced asset's exact pixel dimensions when a reference is provided, unless the user names a different target size.
- Verify output dimensions and alpha transparency with local image tools when possible before handing off assets.
- For inventories, uploads, permission/moderation state, and actual load checks, use `asset-pipeline.md`.

## Models, Terrain, And Maps

Use `world-building.md` for asset production choices, safe imported models, blockouts, avatar scale, collision, incremental scene construction, and traversal/streaming checks. Use `asset-pipeline.md` when external asset IDs or third-party dependencies are involved.

## Animation, VFX, And Audio

Use for character animation, emotes, marker events, TweenService, particles, beams, trails, camera shake, sound, music, voice, and accessibility feedback.

- Load and play animations through current Animator patterns.
- Use animation markers to synchronize hitboxes, sounds, VFX, and gameplay windows.
- Use TweenService for UI and property animation; avoid busy loops.
- Pool repeated VFX containers when measured churn warrants it; prefer native emitters for individual particles. See `performance-patterns.md` for capacity, reset, and lifetime handling.
- Preload supported critical content selectively; inspect per-asset results and test actual playback/rendering. See `asset-pipeline.md` for limitations and load verification.
- Verify current audio APIs before choosing between newer graph-style audio and legacy Sound/SoundGroup patterns.

## Movement, Combat, And Cameras

Use `game-feel.md` for frame timing, coyote time, input buffering, acceleration/braking choices, attack hit/hurt volumes, fast projectile sweeps, invulnerability, camera damping/shake, and impact feedback. Keep server-owned combat/movement rules separate from local presentation.

## Physics, Vehicles, And World Interaction

Use for constraints, movers, vehicles, platforms, doors, ragdolls, projectiles, collisions, and network ownership.

- Prefer constraints and current mover APIs over deprecated BodyMover classes.
- Understand assembly roots and anchoring before changing physics behavior.
- Use collision groups or constraints for filtering; keep `CanCollide`, `CanTouch`, and `CanQuery` semantics separate.
- Set or inspect network ownership for responsive but secure movement.
- Profile physics-heavy features with Studio tools.

## NPCs And AI

Use for pathfinding, enemies, companions, pets, merchants, quest givers, crowds, and combat behavior.

- Use PathfindingService with current agent parameters and blocked-path handling.
- Keep AI state machines explicit and debuggable.
- Avoid per-frame path recomputation for many NPCs.
- Consider streaming: clients may not have all world geometry loaded.
- Server owns gameplay-relevant NPC decisions; clients can render local flourishes.

## Monetization And Purchases

Use for game passes, developer products, subscriptions, premium benefits, ads, shop UI, boosts, bundles, and reward grants.

- Prompt purchases on the client only after the player understands the value.
- Grant on the server only through the current official callbacks and ownership/receipt checks.
- Make product grants idempotent.
- Persist durable benefits and verify on join.
- Check current policy for paid random items, subscriptions, region/account restrictions, ads, and trade limits.

## Teleport, Matchmaking, And Cross-server

Use for lobbies, parties, reserved servers, ranked matchmaking, server browsers, private instances, and multi-place experiences.

- Use current TeleportService patterns and fetch docs for exact options and limits.
- Treat teleport data as client-visible/spoofable unless verified through server-side state.
- Use MemoryStore for short-lived queues and server listings.
- Use MessagingService for lightweight cross-server notifications, not durable state.
- Preserve party and match state through server-verified handoff.

## Open Cloud And External Services

Use for CI/CD, asset upload, experience configuration, external moderation tools, dashboards, data recovery, group/user operations, and webhooks.

- Open Cloud is external HTTP, not an in-experience service.
- Keep API keys and OAuth secrets outside Roblox clients and source control.
- Use least-privilege keys and rotate compromised credentials.
- For in-experience calls to your own backend, use HttpService and server-only code.
- Prefer Roblox-native services for gameplay state. Add external databases only when the requirement needs cross-product data, relational/reporting queries, compliance workflows, support tooling, or integrations Roblox services cannot provide.
- For backend/database work, load `observability-external-services.md` and define source of truth, idempotency, outage behavior, and data privacy before implementation.

## Observability And Debuggability

Use for errors, warnings, traces, analytics, dashboards, release monitoring, and debugging context.

- Keep `warn()` and `error()` messages stable so Error Report groups them usefully.
- Generate server-side trace IDs for consequential flows that cross remotes, persistence, purchases, teleport, MemoryStore, HttpService, or Open Cloud.
- Use AnalyticsService for economy, funnel, and custom product events after successful operations.
- Use Developer Console, Output, Script Profiler, MicroProfiler, DataStore observability, MemoryStore observability, and Error Report before adding custom telemetry.
- Add external telemetry only when Roblox-native dashboards cannot answer the operational question.

## Analytics And Liveops

Use for funnels, retention, economy health, events, feature flags, A/B tests, operational dashboards, and rollback planning.

- Define metrics before implementation.
- Log economy sources/sinks and purchase outcomes server-side.
- Track onboarding completion and failure points.
- Use config flags to disable risky systems quickly.
- Plan rollback for data migrations, monetization changes, and live events.
- Avoid high-cardinality event names; use stable names and limited custom fields.
