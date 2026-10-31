# Studio, Script Sync, And MCP

Use this reference when the task needs Roblox Studio, data model inspection, live playtesting, console output, screenshots, Script Sync, or MCP integration.

## Mode Detection

Before using Studio, determine the current mode:

- File-only mode: no Studio tools are available. Work in Rojo/Script Sync files and provide Studio verification steps.
- Script Sync mode: Studio mirrors selected script containers to disk. Edit files and ask Studio/Script Sync to reflect them.
- Studio MCP mode: MCP tools are available for reading/writing instances, running Luau, starting/stopping play, reading console output, inspecting Explorer, or capturing screenshots.

Use tool discovery if available. Common tool names vary across Studio MCP providers, so inspect the active tool list instead of assuming one exact server.

Confirm the selected Studio session, place/experience, edit or play state, and server/client execution context before mutation. Do not act on whichever connected place happens to answer first. When Studio is unavailable, continue useful file work and leave runtime checks pending.

## Safety Boundaries

Ask before:

- Publishing or overwriting a place.
- Deleting large instance trees.
- Running scripts that mutate live data, purchases, inventory, or DataStores.
- Inserting third-party assets into a place.
- Changing account, group, universe, payment, or privacy settings.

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
5. Run playtest or a minimal Luau probe.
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
