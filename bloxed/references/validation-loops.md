# Validation Loops

Use this reference before finalizing any Roblox implementation, review, performance pass, security pass, or release plan.

## Baseline File Checks

Run what exists in the project before adding new commands:

- `stylua --check .` or configured formatting command.
- `selene .` or configured lint command.
- `wally install` when dependencies changed.
- `rojo sourcemap default.project.json -o sourcemap.json` when sourcemaps are used.
- `rojo build default.project.json -o build.rbxlx` when a file build is expected.
- Project-specific `npm`, `pnpm`, `bun`, `lune`, or test commands if present.

If a tool is missing, report that and continue with available checks.

## Rojo Loop

1. Run the doctor script and inspect every `default.project.json` or `*.project.json` involved.
2. Fetch the current Rojo docs page for exact project-format, sync, plugin, or workflow behavior before relying on it.
3. Run `rojo --version` and `rojo <subcommand> --help`, or use the repo's pinned toolchain/package script, before choosing exact flags.
4. Validate JSON shape, mapped paths, service mappings, and ownership/deletion boundaries against the current docs and local project intent.
5. Run sourcemap, build, format, or serve commands only after confirming the relevant local CLI help or existing script.
6. For live sync, connect with the matching Studio plugin and watch both Studio Output and server logs.
7. Do not run `rojo upload` or publish-like commands without explicit user approval.

## Feature Loop

1. State expected behavior and authority boundaries.
2. Add or update shared contracts/config.
3. Implement server behavior.
4. Implement client presentation.
5. Add tests for pure logic where the project supports tests.
6. Run static/build checks.
7. Verify gameplay in Studio using the [playtest loop](playtest.md). If blocked, run available isolated tests and report the blocker and exact pending steps.

## First-session And Device QA

Follow [playtest.md](playtest.md) for persona coverage, exploratory branches and interruption timing. For a full game or a change spanning multiple systems, exercise the first player journey: spawn, onboarding, first action/reward, upgrade or next goal, and a zone/round transition where relevant. For smaller tasks, test the affected journey.

- Check consequential state on the server and presentation/input on the client. A standalone Luau probe does not replace exercising the game's real bootstrap and interaction path.
- Check relevant interruptions: death/reset, insufficient currency, repeated input, disconnect/rejoin, and leaving during an action. Verify recovery without duplicate grants or lost progress.
- Use current device/controller simulation for the target platforms; check safe areas, text fit, control access, and input focus. Use network simulation for latency-sensitive actions and streaming when available.
- Capture server/client errors and warnings caused by the change. Separate observed passes, failures, and untested cases, with the test mode and evidence.
- Remove only scratch instances, test hooks, and debug UI created for this task. Preserve project tooling and durable audit records.

## Bug Loop

1. Reproduce or infer the failure from logs and code.
2. Identify the smallest failing contract.
3. Patch root cause, not only symptoms.
4. Preserve a failing regression case for each gameplay bug. Use a repeatable Studio case if automation is unavailable.
5. Replay the original path, a nearby edge case and affected regressions using [playtest.md](playtest.md).

## Security Loop

Review:

- Remote payload validation.
- Economy and inventory server authority.
- Purchase receipt idempotency.
- DataStore session locking and save failure behavior.
- Admin/debug remotes.
- Teleport handoff data.
- External HTTP/Open Cloud secrets.
- Secrets Store usage and domain restrictions.
- Rate limits and spam resistance.
- Third-party model scripts and dependencies, using `asset-pipeline.md` when imports are involved.

Findings should include exploit path, impact, fix, and verification.

## Performance Loop

1. State the target device/quality/workload and identify the bottleneck type: CPU, memory, network, physics, rendering, UI fill rate, DataStore/HTTP latency, or asset loading.
2. Measure with Studio Developer Console, MicroProfiler, Script Profiler, memory view, network stats, or focused logging.
3. Choose a targeted change using `performance-patterns.md`: object reuse, update cadence, spatial queries, replication volume, transparent UI/VFX, or native rendering/streaming controls.
4. Re-measure under the same conditions, including spikes, and report memory, visual, responsiveness, or correctness tradeoffs. Device emulation alone does not verify real device performance.

Avoid optimizing unmeasured code unless the issue is a known correctness risk.

## Observability Loop

1. Name the operation and expected trace context.
2. Verify stable `warn()`/`error()` messages and avoid user IDs, coordinates, timestamps, URLs, or item IDs in production messages.
3. Check that analytics events fire after successful operations, not attempted operations, unless tracking attempts is intentional.
4. Confirm DataStore, MemoryStore, HttpService, Marketplace, and Teleport failures have explicit status handling and user-safe fallback.
5. Use Studio Output, Developer Console, Script Profiler, MicroProfiler, Error Report, DataStore observability, and MemoryStore observability before adding custom telemetry.
6. For external telemetry or backends, confirm trace IDs propagate to HTTP headers and backend logs.

## Persistence Loop

Test:

- New player default data.
- Returning player load.
- Save on leave.
- Autosave.
- Failed load behavior.
- Failed save behavior.
- Schema migration.
- Duplicate server/session lock protection.

Before persistent or purchase-related tests, verify isolation:

- Places in the same experience share DataStores. A different place ID alone is not isolation; prefer a separate test experience with API access enabled only there.
- Use injected storage/purchase adapters for local logic tests. Confirm the running code receives them before executing; a mock in a separate probe may not affect game modules.
- For integration tests, verify the experience ID, store name/scope/key namespace, and test identities before any writes. Do not enable Studio API access to production stores for convenience.
- Record IDs and namespaces created by the test. Clean up only disposable records known to belong to that isolated test; preserve real player data, receipt deduplication, and audit history.
- Verify purchases through current official test procedures and the actual server grant/persistence path. Record duplicate receipt, retry/failure, and rejoin results when relevant; do not claim live billing was tested from a local mock.

See [DataStores](https://create.roblox.com/docs/cloud-services/data-stores) for Studio access behavior and [Studio testing modes](https://create.roblox.com/docs/studio/testing-modes) for current runtime contexts.

## External Service Loop

Review:

- Whether Roblox-native services or Open Cloud can satisfy the requirement without an external database.
- Server-only `HttpService` boundary and no client-side secrets.
- Secrets Store configuration for live and local testing.
- Request schema validation, idempotency keys, retry/backoff, timeout, circuit breaker, and degraded mode.
- Backend authentication, authorization, audit logging, rate limits, privacy, and deletion plan.
- Load and rate behavior under expected CCU.

Do not make an external backend authoritative for gameplay state without a rollback and reconciliation plan.

## Publish Loop

Before shipping:

- Static/build checks pass.
- Run the full applicable [playtest suite](playtest.md) on the release build, including solo and multiplayer where relevant. Keep failures and pending checks visible and withhold a verified result until they pass.
- DataStore/API behavior tested with the isolation checks above.
- Purchases tested with current Roblox test procedures.
- Required assets checked for moderation/permissions and actual load in the target experience; see `asset-pipeline.md`.
- New-player journey, supported devices, and relevant traversal/streaming checks completed or explicitly pending.
- Rollback path exists.
- Feature flags or kill switches exist for risky live systems.
- Error Report, Analytics, DataStore observability, and MemoryStore observability checks are assigned for post-release monitoring.
- Release notes and known risks are documented.

Do not publish from an agent session without explicit user approval.
