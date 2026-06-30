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
- Rate limits and spam resistance.

Findings should include exploit path, impact, fix, and verification.

## Performance Loop

1. Identify the bottleneck type: CPU, memory, network, physics, rendering, UI fill rate, DataStore/HTTP latency, or asset loading.
2. Measure with Studio Developer Console, MicroProfiler, Script Profiler, memory view, network stats, or focused logging.
3. Reduce object count, event frequency, per-frame work, replication volume, transparent UI/VFX, or pathfinding recomputation.
4. Re-measure after the change.

Avoid optimizing unmeasured code unless the issue is a known correctness risk.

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

## Publish Loop

Before shipping:

- Static/build checks pass.
- Studio playtest covers solo and multiplayer where relevant.
- DataStore/API behavior tested on a safe place.
- Purchases tested with current Roblox test procedures.
- Rollback path exists.
- Feature flags or kill switches exist for risky live systems.
- Release notes and known risks are documented.

Do not publish from an agent session without explicit user approval.
