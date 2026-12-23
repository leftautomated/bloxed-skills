# Observability And External Services

Use this reference when a Roblox feature needs traceable debugging, analytics, operational dashboards, `HttpService`, Open Cloud, webhooks, third-party APIs, or an external database.

## Native-first Decision

Default to Roblox-native services for gameplay state and operations:

- Durable player/world data: `DataStoreService`.
- Permanent sorted ranking: ordered data stores.
- Short-lived queues, matchmaking, locks, and cross-server coordination: `MemoryStoreService`.
- Lightweight cross-server notifications: `MessagingService`.
- Live tuning and kill switches: experience configs.
- External API credentials: Secrets Store, accessed from server scripts.
- Product, funnel, retention, and economy insight: `AnalyticsService` plus Creator Hub analytics.
- Runtime errors and warnings: Error Report, Developer Console, Output, Script Profiler, MicroProfiler, DataStore observability, and MemoryStore observability.

Introduce an external backend or database only when the requirement cannot be met cleanly by Roblox services and Open Cloud, such as:

- Cross-universe or cross-platform account systems.
- Relational queries, reporting, BI, fraud analysis, ML, or customer support workflows.
- Admin dashboards that need data from several products or non-Roblox systems.
- Compliance automation, right-to-erasure workflows, webhook processors, or audit archives.
- Non-gameplay telemetry that needs high-cardinality context Roblox dashboards intentionally group away.

For normal player progression, inventory, currency, purchases, and match state, Roblox-native storage should usually remain the source of truth. If an external system becomes authoritative, document conflict resolution, outage behavior, recovery, and data ownership before writing code.

## Observable-by-default Contracts

Every consequential feature should define an operational contract alongside its gameplay contract:

- Operation name: stable name such as `Inventory.Save`, `Trade.Accept`, or `Match.Teleport`.
- Authority: server module that owns the decision.
- Inputs and validation result.
- Side effects: DataStore, MemoryStore, Marketplace, Teleport, HttpService, Open Cloud, analytics, or rewards.
- Failure classes: validation denied, dependency unavailable, throttled, timeout, duplicate, conflict, data corruption, or policy/account permission.
- User-visible fallback and retry rules.
- Metrics/events that prove the path works after release.

Pass a small context table through server modules for complex flows:

```lua
type TraceContext = {
	operation: string,
	traceId: string,
	playerUserId: number?,
	serverJobId: string,
	placeVersion: number?,
	attempt: number?,
	dependency: string?, -- DataStore, Marketplace, Teleport, HttpService or endpoint
}
```

Generate canonical trace IDs on the server for consequential operations. A client may provide a local interaction ID for UI correlation, but never trust it for authorization or idempotency.

## Error Report Discipline

Roblox Error Report groups by error or warning message. Keep production `error()` and `warn()` messages stable:

- Use stable codes like `[InventorySaveFailed]` instead of embedding user IDs, coordinates, timestamps, item names, or HTTP URLs.
- Put dynamic context in server-only telemetry, backend request IDs, DataStore metadata where appropriate, or local debug output gated by a flag.
- Group known noisy errors with Creator Hub Error Report rules instead of hiding real regressions in code.
- Monitor new errors before and after a release and compare by place version, platform, and OS.

Use stack traces and Studio tools for root cause:

- Developer Console and Output for live/local failures.
- Script Profiler and MicroProfiler for slow code paths.
- DataStore observability for request volume, status, quotas, and per-API patterns.
- MemoryStore observability for quota, request status, throttling, and alert emails.

## Analytics And Liveops

Use `AnalyticsService` for product questions, not generic logs:

- Economy events after successful source/sink changes, purchases, grants, and wallet changes.
- Funnel events for onboarding, progression, matchmaking, shop, and quest steps.
- Custom events for a small number of game-specific product questions.

Keep analytics cardinality controlled. Prefer stable event names and custom fields over generating one event per item, weapon, map, or class when a field can represent the dimension. Do not log analytics before the operation succeeds unless the event is explicitly tracking an attempt.

Pair analytics with configs:

- Define a metric before launching a feature.
- Add kill switches for risky systems.
- Review D1 retention, session time, payer conversion, revenue, funnel drop-off, and error spikes after releases.

## External Backend Pattern

In-experience external calls must use server-only `HttpService` code. Never call an external database directly from a client, never ship database credentials to Roblox clients, and never store external API secrets in source code or DataStores.

Use this boundary:

```text
Client UI/Input -> RemoteEvent -> Server authority module -> HttpService -> Your HTTPS API -> Database/queue/provider
```

The Roblox server module should:

- Read credentials with `HttpService:GetSecret()` and restrict secret domains.
- Use `RequestAsync` in `pcall` with explicit method, headers, body, and status handling.
- Add a server-generated trace ID or idempotency key in headers for backend correlation.
- Enforce rate limits, payload size limits, schema validation, and allowlisted endpoints.
- Treat HTTP calls as optional or recoverable unless the feature is explicitly designed around backend authority.
- Implement timeout, retry, backoff, circuit breaker, and degraded mode behavior.
- Avoid blocking player-critical remotes on slow analytics or support telemetry.

The external API should:

- Authenticate Roblox-originated requests with scoped secrets or signed requests.
- Validate universe/place/environment, request schema, idempotency key, and player identity claims.
- Store only necessary user data and avoid unnecessary PII.
- Return stable machine-readable error codes.
- Emit its own logs/metrics/traces keyed by the Roblox trace ID.

## External Database Guidance

Use an external database as a support system first, not as the default gameplay data store. Good fits include admin case history, moderation notes, CRM/support workflows, analytics warehouse exports, fraud signals, and cross-product reporting.

Before making an external database authoritative for gameplay state, require:

- A clear reason Roblox DataStores/Open Cloud cannot satisfy the requirement.
- A migration and rollback plan.
- A strategy for Roblox server outages, backend outages, partial writes, duplicate retries, and player leave during requests.
- Idempotent writes and reconciliation jobs.
- Data privacy, deletion, backup, and access-control policies.
- Load testing against expected CCU and Roblox `HttpService` limits.

If the backend is down, the game should either continue using Roblox-native state, disable only the dependent feature through configs, or show a recoverable user-facing failure. Do not let analytics, support tooling, or external dashboard sync break core gameplay.

## Verification Checklist

For observability or external-service changes, verify:

- Stable error/warning messages without high-cardinality values.
- Trace ID is created once and propagated through server modules and HTTP headers.
- Server rejects malformed remotes before external calls.
- DataStore/MemoryStore/HttpService failures have user-safe fallbacks.
- Analytics events fire after success and appear in the View Events tool when available.
- Secrets exist in Creator Hub or local Studio secret settings, not source control.
- Creator Hub Error Report, Analytics, DataStore observability, and MemoryStore observability are listed in the release check.
