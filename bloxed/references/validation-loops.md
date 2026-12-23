# Validation loops

Use the section that matches the risk. Run the project's own build, lint and test commands. For sync or build mapping issues check the [Rojo workflow](rojo-workflows.md).

## Bug Loop

Reproduce the failure on the affected build. Preserve a failing case with the smallest reliable steps. After the repair, replay it and a nearby variation. For gameplay use the [playtest workflow](playtest.md). When Studio is unavailable, run isolated checks and report the exact remaining runtime steps.

## First-session And Device QA

Test the affected part of spawn, onboarding, first reward, next goal and transition. Check input, safe areas, focus, text fit and recovery on supported devices. Inspect both the authoritative result and player feedback under relevant delays or interruptions. Remove temporary hooks and restore settings.

## Security Loop

Review [remote contracts](architecture.md#remote-contracts), rate limits, admin access, inventory and economy authority, receipt deduplication, session locks, teleport handoffs, server secrets and [player-written text](subsystems.md#player-written-text). Inspect [third party dependencies](asset-pipeline.md#third-party-model-intake) before execution. Report each issue with file and line, impact, repair and verification.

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

## Publish Loop

Before shipping:

- Static/build checks pass.
- Run the full applicable [playtest suite](playtest.md) on the release build, including solo and multiplayer where relevant. Keep failures and pending checks visible and withhold a verified result until they pass.
- DataStore/API behavior tested with the isolation checks above.
- Purchases tested with current Roblox test procedures.
- Required assets checked for moderation/permissions and actual load in the target experience; see `asset-pipeline.md`.
- New-player journey, supported devices, and relevant traversal/streaming checks completed or explicitly pending.
- [Player-written text](subsystems.md#player-written-text) is filtered and rate limited on the server.
- Rollback path exists.
- Feature flags or kill switches exist for risky live systems.
- Error Report, Analytics, DataStore observability, and MemoryStore observability checks are assigned for post-release monitoring.
- Release notes and known risks are documented.

Do not publish from an agent session without explicit user approval.
