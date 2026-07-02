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
7. Verify in Studio or provide exact manual playtest steps.

## Bug Loop

1. Reproduce or infer the failure from logs and code.
2. Identify the smallest failing contract.
3. Patch root cause, not only symptoms.
4. Add a regression check if feasible.
5. Verify the original path and a nearby edge case.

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

Findings should include exploit path, impact, fix, and verification.

## Performance Loop

1. Identify the bottleneck type: CPU, memory, network, physics, rendering, UI fill rate, DataStore/HTTP latency, or asset loading.
2. Measure with Studio Developer Console, MicroProfiler, Script Profiler, memory view, network stats, or focused logging.
3. Reduce object count, event frequency, per-frame work, replication volume, transparent UI/VFX, or pathfinding recomputation.
4. Re-measure after the change.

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

Use a test place and non-production keys.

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
- Studio playtest covers solo and multiplayer where relevant.
- DataStore/API behavior tested on a safe place.
- Purchases tested with current Roblox test procedures.
- Rollback path exists.
- Feature flags or kill switches exist for risky live systems.
- Error Report, Analytics, DataStore observability, and MemoryStore observability checks are assigned for post-release monitoring.
- Release notes and known risks are documented.

Do not publish from an agent session without explicit user approval.
