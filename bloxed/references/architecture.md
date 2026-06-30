# Roblox Architecture

Use this reference for code organization, runtime boundaries, remotes, state, persistence, cleanup, and security posture.

## Runtime Boundaries

- Server: authoritative game state, currency, inventory, rewards, purchases, persistence, matchmaking decisions, combat validation, anti-cheat, and shared world mutation.
- Client: input, camera, local UI, prediction, local-only VFX/audio, animation presentation, and optimistic display that can be corrected by the server.
- Shared: constants, type definitions, pure helpers, remote names/contracts, client-safe config.

Do not trust any client-sent value. Treat every remote payload as attacker-controlled.

## Service Placement

- `ServerScriptService`: server systems, services, data, authority.
- `ReplicatedStorage`: shared modules, remotes, assets both sides need.
- `StarterPlayerScripts`: client controllers, input, camera, local effects.
- `StarterGui`: UI roots cloned to `PlayerGui`.
- `ServerStorage`: server-only templates, maps, tools, private assets.
- `Workspace`: live world only; avoid using it as a large config or storage tree.

## Module Pattern

For medium projects, use explicit modules with clear responsibilities:

- `DataService`: load, session-lock, autosave, release.
- `EconomyService`: grant/spend/validate currency and items.
- `InventoryService`: owns item state and equip rules.
- `RoundService` or `MatchService`: match lifecycle.
- `RemoteService` or `Net`: remote registration, validation, rate limits.
- `UIController`, `InputController`, `CameraController`: client presentation.

Avoid global mutable tables shared across unrelated systems. Prefer initialization order that is visible in one bootstrap script.

## Remote Contracts

For each RemoteEvent or RemoteFunction, define:

- Name and direction.
- Payload type.
- Server validation rules.
- Cooldown or rate limit.
- Ownership checks.
- Failure response.
- Logging or analytics event if it affects economy, purchases, or moderation.
- Trace context if the remote leads to persistence, purchase grants, teleport, external HTTP, or hard-to-reproduce state changes.

RemoteFunctions can hang the caller; prefer RemoteEvents plus server acknowledgement for long or fallible operations.

## Traceability

Complex flows should carry a small server-owned context table through modules so debugging has enough context without trusting the client:

- Stable operation name.
- Server-generated trace or correlation ID.
- `game.JobId`, place/version when available, and retry attempt.
- Player user ID only where needed and never in public error messages.
- Downstream dependency name: DataStore, MemoryStore, Marketplace, Teleport, HttpService, Open Cloud, or backend endpoint.

Keep production error and warning messages stable for Roblox Error Report grouping. Put high-cardinality details in server-only telemetry, backend logs, or gated debug output instead of embedding them in `warn()` or `error()` messages.

## Persistence

- Use `UpdateAsync` for concurrent writes and transformation-based updates.
- Wrap DataStore calls in protected calls and handle retries carefully.
- Avoid yielding inside update transforms.
- Track session ownership for player profiles.
- Autosave on an interval, save on leave, and release locks reliably.
- Design schema migrations and defaults before live launch.
- Keep DataStore keys stable and documented.

Fetch current DataStore docs for quotas, budgets, versioning, metadata, and Open Cloud data operations.

## Cleanup

Every feature that creates events, instances, tasks, tweens, path objects, promises, or per-player state needs a cleanup path. Use the project's existing Maid/Trove/Janitor pattern if present; otherwise store connections and disconnect/destroy explicitly.

Cleanup triggers:

- Player leaves.
- Character respawns.
- Round ends.
- UI unmounts.
- Tool unequips.
- NPC/model is destroyed.
- Feature flag disables a system.

## Security Posture

Protect these by default:

- Currency and inventory changes.
- Rewards, drops, quest progress, XP, and unlocks.
- Game pass and developer product grants.
- Trade, gifting, auction, or group reward flows.
- Teleport and matchmaking data.
- Admin commands and debugging remotes.

Add server-side type checks, range checks, ownership checks, cooldowns, spatial sanity checks, replay/duplicate prevention, and audit logs where risk warrants it.

## Resilience

- Treat DataStore, Marketplace, Teleport, Http, Messaging, MemoryStore, and Open Cloud calls as fallible.
- Distinguish transient failures from permanent validation failures.
- Keep user-facing failure states recoverable.
- Add idempotency for purchases and one-time rewards.
- Prefer config-driven live values for balance, but keep server validation in code.
- For external HTTP/backends, add timeouts, retries with backoff, circuit breakers, and degraded modes that do not break unrelated gameplay.
