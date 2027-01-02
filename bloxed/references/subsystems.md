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
- For new competitive movement, combat, racing or physics, evaluate Roblox's [Server Authority](https://create.roblox.com/docs/projects/server-authority.md) before building speed or teleport checks. The server simulates, clients predict and roll back. It changes how gameplay code is written: shared modules bound with `RunService:BindToSimulation`, state in attributes, input through `InputAction`. Decide before writing the controller. The user sets `Workspace.AuthorityMode` in Studio.
- Server Authority covers simulated movement and physics. Remotes for purchases, inventory and trades still need the validation above.
- For high-frequency effects, replicate intent or seed data and let clients render locally.

## UI, Input, And UX

Use for HUDs, menus, onboarding, shop UI, inventory, mobile controls, controller support, accessibility, and UI animation.

- Keep UI responsive across phone, tablet, desktop, and console.
- Use scale-based layout and constraints instead of fixed pixels where possible.
- Keep the client UI as display/input; server verifies all consequential actions.
- Treat the GUI tree as the visual source of truth. Update `StarterGui`, Rojo-mapped `.rbxmx`/model assets, or existing UI components before adding LocalScripts that override layout, colors, labels, or visibility at runtime.
- Use scripts for interaction logic, data binding, animations, responsive behavior, and dynamic repeated content, not as a substitute for persistent GUI edits.
- For gameplay input use the [Input Action System](https://create.roblox.com/docs/input/input-action-system.md). Put `InputContext` instances in `ReplicatedStorage`, give each `InputAction` one `InputBinding` per device and link the touch binding to its `UIButton`. Use a higher `Priority` context with `Sink` to block gameplay keys while a menu is open.
- Choose prompts and touch controls from `UserInputService.PreferredInput` and update them when it changes. `TouchEnabled` is also true on touchscreen laptops.
- Respect safe areas.
- Draw gradients, shadows and rounded corners with [native effects](#interface-effects) before exporting a picture of them. Pictures blur at other sizes and cannot be recolored or animated.
- For ViewportFrame previews, verify actual supported visual features before relying on particles, beams, trails, or lighting assumptions.

### Interface effects

These work in published games. Check the linked page for current properties. The measurements are from Studio 0.751, so repeat one before a layout depends on it.

| Effect | Use | Watch for |
| --- | --- | --- |
| Gradient | [`UIGradient`](https://create.roblox.com/docs/reference/engine/classes/UIGradient.md): `Type` is Linear, Radial, Elliptical or Conical, with `Scale`, `Offset` and `TileMode` | It multiplies what is under it, so make the frame white. At most 20 keypoints. A linear one ends at the edges, so a diagonal needs `Scale` to reach the corners. A conical one starts at the right. Blends come out lighter than in CSS: add stops between colors that are far apart |
| Shadow or glow | [`UIShadow`](https://create.roblox.com/docs/reference/engine/classes/UIShadow.md), also on text and, with `Inset`, inside | `Spread` is both sides together, twice the CSS value. `BlurRadius` is the CSS blur. Several shadows stack by `ZIndex`. `UIScale` leaves the blur as it is |
| Corners | [`UICorner`](https://create.roblox.com/docs/reference/engine/classes/UICorner.md): `CornerRadius`, or `TopLeftRadius` and the others for each corner | |
| Particles | [`ParticleEmitter2D`](https://create.roblox.com/docs/ui/2D-particle-emitters.md) in any GuiObject. `Blend` 0 covers and 1 adds light | It draws over its parent whatever its `ZIndex`. For a glow behind a button, use a clear Frame beside the button with a lower `ZIndex`. Nothing clips it on a SurfaceGui or BillboardGui. Added light vanishes on a light button, so stay near 0.3 there |

- Interfaces have no `mix-blend-mode` and no backdrop blur. Redraw those, or export a picture. A property tagged `NotBrowsable` in the API dump, such as those of `UIBlur` and the emitter's warp settings, is not released.
- Leave particles out when `GuiService.ReducedMotionEnabled` is true. Send a reward burst with `:Emit(count)` and keep `Enabled` false.
- Studio MCP's `screen_capture` leaves 2D particles out, and they only run in play. Capture the [Studio window in the background](studio-mcp.md#studio-session-ownership) to judge them.
- The Bloxed app's MCP server writes these for you when it is connected: `bloxed_paper_codegen` from a design and `bloxed_ui_particles` for a sparkle, a burst or a glow.

### Player-facing actions

Trace the control through its client handler and the server decision. Check the actual price and currency, affected items, saved progress, recipient and recovery options where relevant. If you only have a mockup, flag unknown consequences in the review. Keep authored strings and localization keys intact during a design import unless copy changes are in scope.

Write the action and its target first. Hide the description and ask what a player could still misunderstand. Show the missing consequence before they commit. Keep localized values, plural forms, input hints and accessible names in sync.

| When the game does this | What the player should see |
| --- | --- |
| Opens a purchase prompt or spends coins immediately | Use “Review purchase” for the prompt or “Buy for 250 coins” for a direct purchase at that price. Read the current price from the offer. |
| Waits for a grant | Show “Confirming purchase” while pending. Show the item as owned only after the server confirms the grant. |
| Removes an item from a slot | Use “Unequip” if the player keeps it. For permanent deletion, name the item and explain the loss. |
| Sends a trade offer | Use “Send offer” and name the recipient. At final acceptance, show both sides and whether the trade can be reversed. |
| Enters a queue | Use “Find a match” and show the search state until a match is assigned. |
| Leaves a round or respawns | Warn about the specific unbanked rewards, checkpoint progress or items the player will lose. Omit the warning when those survive. |
| Finds no inventory results | Distinguish an empty inventory from a filter with no matches, a pending load and a failed request. Offer only recovery actions the game supports. |

Test paired cases with a fixture or isolated test adapter. Change one fact, such as whether leaving forfeits the round reward. Check the visible choice, trigger it and compare the resulting balance or inventory with the promise. Exercise a delayed or rejected reply too. On a small screen, check that a long item name or localized price cannot hide the consequence. Report any mismatch with the observed state and the handler that establishes it.

## Player-written Text

Use for pet names, signs, titles, boards and any other text players type that others can see. Roblox can limit or remove a game that skips this.

- Filter on the server when the player submits. Call `TextService:FilterStringAsync(text, player.UserId)` in `pcall`, then `GetNonChatStringForBroadcastAsync()` for text everyone sees or `GetNonChatStringForUserAsync(viewer.UserId)` for one viewer. If either call fails, show nothing and do not retry.
- Accept one submission per player per 60 seconds, enforced on the server. Check length and UTF-8 validity first.
- Filter saved text again when its author joins. The call fails if the author is not in the server.
- Send anything players could use to hold a conversation through `TextChatService`.

See [text filtering](https://create.roblox.com/docs/ui/text-filtering.md) and [chat guidelines](https://create.roblox.com/docs/chat/guidelines.md).

## Icon And Image Assets

See [icons and reference matching](asset-pipeline.md#icons-and-reference-matching) for dimensions, transparency, style and export checks.

## Models, Terrain, And Maps

Use `world-building.md` for asset production choices, safe imported models, blockouts, avatar scale, collision, incremental scene construction, and traversal/streaming checks. Use `asset-pipeline.md` when external asset IDs or third-party dependencies are involved.

## Animation, VFX, And Audio

Use for character animation, emotes, marker events, TweenService, particles, beams, trails, camera shake, sound, music, voice, and accessibility feedback.

- Load and play animations through current Animator patterns.
- For locomotion and layered states, drive an [animation graph](https://create.roblox.com/docs/animation/graph-editor.md) with `AnimationTrack:SetParameter()` instead of blending tracks with `AdjustWeight`. Somebody builds the graph in the Graph Editor, so give them your parameter names.
- For signs, screens and runes that glow, use a [`Decal`](https://create.roblox.com/docs/reference/engine/classes/Decal.md) with `EmissiveMaskContent`, `EmissiveStrength` and `EmissiveTint`. It also shows on a part with `Transparency` 1. The glow is multiplied by the color map, so paint that light where it glows. The mask has to be an uploaded image or an EditableImage: with an `rbxasset://` file the whole decal disappears. Meshes glow the same way through `SurfaceAppearance`.
- R15 characters use [`AnimationConstraint`](https://create.roblox.com/docs/reference/engine/classes/AnimationConstraint.md) joints when the Avatar Joint Upgrade is on. That is the default in new experiences and applies to every R15 game from February 18, 2027. `IsA("Motor6D")` checks miss them and writing `C0` or `C1` errors. Find the joint by class with a `Motor6D` fallback for R6 and saved rigs.
- For procedural poses, multiply into `joint.Transform` on the client in `RunService.PreSimulation`. Prefer `IKControl` for look-at.
- Use animation markers to synchronize hitboxes, sounds, VFX, and gameplay windows.
- Use TweenService for UI and property animation; avoid busy loops.
- Pool repeated VFX containers when measured churn warrants it; prefer native emitters for individual particles. See `performance-patterns.md` for capacity, reset, and lifetime handling.
- Preload supported critical content selectively; inspect per-asset results and test actual playback/rendering. See `asset-pipeline.md` for limitations and load verification.
- For cue design, mixing, current audio objects and silent or late sounds, use [sound design](sound-design.md).

## Movement, Combat, And Cameras

Use `game-feel.md` for frame timing, coyote time, input buffering, acceleration/braking choices, attack hit/hurt volumes, fast projectile sweeps, invulnerability, camera damping/shake, and impact feedback. Keep server-owned combat/movement rules separate from local presentation.

## Physics, Vehicles, And World Interaction

Use for constraints, movers, vehicles, platforms, doors, ragdolls, projectiles, collisions, and network ownership.

- Prefer constraints and current mover APIs over deprecated BodyMover classes.
- Understand assembly roots and anchoring before changing physics behavior.
- Use collision groups or constraints for filtering; keep `CanCollide`, `CanTouch`, and `CanQuery` semantics separate.
- Set or inspect network ownership for responsive movement. A client that owns a part can move it anywhere, so ownership is not a defense against cheating.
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
- Preserve party and match state through server-verified handoff. Read `Player.PartyId` on the server and teleport the whole party in one `TeleportAsync` call.

## Open Cloud And External Services

Use for CI/CD, asset upload, experience configuration, external moderation tools, dashboards, data recovery, group/user operations, and webhooks.

- Use Open Cloud from an external server with least-privilege credentials. Keep keys out of clients, logs and source control. Report suspected exposure without printing the key.
- Default to read-only inspection. Apply [write safeguards](studio-mcp.md#safety-boundaries) before any cloud write, including credential rotation. Verify the account, universe, resource and affected keys. Use an isolated fixture for tests.
- Before adding a backend or database, follow [observability and external services](observability-external-services.md#native-first-decision) for when it is justified, the server boundary, idempotency, outage behavior and privacy.

## Observability, Analytics And Liveops

Use for errors, traces, dashboards, funnels, economy health, feature flags, A/B tests, release monitoring, and rollback planning. Follow [observable-by-default contracts](observability-external-services.md#observable-by-default-contracts), the [error message rules](observability-external-services.md#error-report-discipline) and [analytics and liveops](observability-external-services.md#analytics-and-liveops).

- Log economy sources/sinks and purchase outcomes server-side.
- Track onboarding completion and failure points.
- Plan rollback for data migrations, monetization changes, and live events.
