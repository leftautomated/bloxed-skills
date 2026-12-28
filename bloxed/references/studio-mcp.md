# Studio, Script Sync, And MCP

Use this reference when the task needs Roblox Studio, data model inspection, live playtesting, console output, screenshots, Script Sync, or MCP integration.

## Mode Detection

Before using Studio, determine the current mode:

- File-only mode: no Studio tools are available. Work in Rojo/Script Sync files and provide Studio verification steps.
- Script Sync mode: Studio mirrors selected script containers to disk. Edit files and ask Studio/Script Sync to reflect them.
- Studio MCP mode: MCP tools are available for reading/writing instances, running Luau, starting/stopping play, reading console output, inspecting Explorer, or capturing screenshots.

Use tool discovery if available. Common tool names vary across Studio MCP providers, so inspect the active tool list instead of assuming one exact server.

When Studio is connected, look for the server's own best practice and skill tools, such as `get_best_practices` and `list_roblox_skills`. Load the skills that fit the task before planning. Otherwise use the public [best practices list](https://create.roblox.com/docs/best-practices.json). The session, approval and isolation rules here still apply when a Roblox skill is silent on them.

Confirm the selected Studio session, place/experience, edit or play state, and server/client execution context before mutation. Do not act on whichever connected place happens to answer first. When Studio is unavailable, continue useful file work and leave runtime checks pending.

## Studio session ownership

Apply this to every Studio task, including one-off inspections, builds and sync work.

1. **Inventory before launching.** List connected Studios and, where available, read the local editor and test process list without taking focus. Record a stable window or process identity with start time, place or file, edit/play state and any existing clients. Distinguish editors from MCP helpers, launchers and the Roblox player. A missing connection is not proof a window is gone.
2. **Reuse one editor for the target.** Reuse the matching idle editor when safe. Leave unrelated places and existing play sessions alone. Do not open an editor per case, persona, retry or reconnect. Serialize launches. After a timeout or lost connection, re-list and wait a bounded time for the original launch before considering another. If its identity is unresolved, stop launching. Use extra server and client windows only for a specific multiplayer case and release them before moving on.
3. **Record ownership as you go.** Before launching, write the run ID and intended target to a local run log outside synced folders. Record each successful launch handle, stable identity, temporary place, play session and test client as soon as known. Recheck identity after mode or place transitions. A new inventory entry, matching title, PID alone or transient MCP ID cannot establish ownership. Never claim another agent's resources.
4. **Clean up on success, error, cancellation and timeout.** In a finally block, stop only play you started, release test clients and servers and restore simulation settings. Return a borrowed editor to its initial state. Close disposable places and then gracefully close each editor window you launched solely for the task, unless the user requested it stay open. Closing a place can leave an empty editor. Verify the actual window is gone. Never quit the whole app, kill by name, dismiss a save prompt, save or discard changes just to clean up. If work is unsaved, ownership changed or safe targeted closing is unavailable, leave the window intact and report it.
5. **Verify and recover.** Re-list windows and play state after cleanup. Compare identities and states with the original inventory and report anything still open, why and the next safe action. Treat unexpected changes as unresolved, never as permission to close them. On resume after a hard interruption, reconcile the last local run record before launching again. Only finish cleanup for an inactive run with positively matched ownership and no subsequent user work. Keep the record until verified.

## Safety Boundaries

Ask before:

- Publishing or overwriting a place.
- Uploading any image, mesh, audio or other asset to Roblox cloud (including `store_image`, `upload_image`, `generate_mesh` with `hintImage`, or Open Cloud uploads).
- Deleting large instance trees.
- Running scripts that mutate live data, purchases, inventory, or DataStores.
- Inserting third-party assets into a place.
- Changing account, group, universe, payment, or privacy settings.

Never upload reference images, concept art, character sheets or third-party study captures to Roblox. Tools such as `store_image`, `upload_image` and `generate_mesh` (`hintImage`) upload files to Roblox cloud under the signed-in account and run automated moderation—content like anime blood, weapons, gore or callout text on a reference sheet can immediately suspend the account. Keep references strictly local and build/iterate geometry locally (e.g. [Three.js mockups](threejs-mockups.md) or Blender) before uploading clean, approved game assets.

Use isolated test experiences or verified test adapters for persistent flows; see `validation-loops.md`. A test place within a production experience shares its DataStores.

## File-first Workflow

1. Inspect Rojo project files and source layout.
2. Edit source files.
3. Run formatter/linter/tests/build locally when available.
4. Sync into Studio through Rojo or Script Sync.
5. Use Studio playtest and console to verify runtime behavior.

## MCP Workflow

1. Inspect the data model or target instances.
2. Confirm whether scripts are source-controlled or Studio-only.
3. If source-controlled, edit files and let sync handle Studio.
4. If Studio-only, make narrowly scoped instance/script edits through MCP.
5. For gameplay, run [playtest.md](playtest.md) with real player inputs and observable checks. Use a standalone probe only for isolated diagnostics.
6. Read console output and capture screenshots only if needed for the task.
7. Mirror Studio-only code back to files when the repo expects source control.

## Edit And Test Context

- Serialize dependent edits and edit/play transitions for a Studio session. Check the provider's supported modes; stop play before persistent edit-mode changes when required.
- Treat playtest edits as temporary unless explicitly copied to the edit model and source files. Reinspect after stopping play before claiming the change persists.
- A Luau probe may run in a different context from the game's bootstrap. Confirm which data model and dependencies it uses; verify a test double is actually called before relying on it to isolate persistence or purchases.
- Studio execution is not automatically a persistence sandbox. Use the isolation procedure in `validation-loops.md` before requiring modules or invoking flows with external side effects.
- For large scene changes, use bounded operations with a known destination and inspect results between batches; see `world-building.md`.

## Debugging With Studio

- Reproduce first. Capture exact console output, script path, player count, device mode, and playtest mode.
- Add temporary logging only where it narrows the hypothesis.
- Prefer server output for authoritative systems and client output for UI/input/presentation.
- Remove or gate noisy logs before finalizing.
- For replication bugs, test one server plus two clients when tools support it.

## Script Sync Notes

- Script Sync is useful for editing scripts on disk while using Studio as the runtime.
- Confirm which Studio containers are mapped before adding files.
- Keep generated or temporary files out of synced source paths.
- If changes do not appear in Studio, verify path mapping, file extension, Studio plugin/settings, and whether the file is a Script, LocalScript, or ModuleScript.

## Troubleshooting Checklist

- Does the repo have a Rojo project file?
- Is Studio open to the expected place?
- Are persistent tests using an isolated test experience or verified adapters?
- Is the target script server, client, or shared?
- Is the failing code actually synced into Studio?
- Are console errors from server, client, plugin, or command bar?
- Are multiple Studio instances connected to the wrong MCP session?
