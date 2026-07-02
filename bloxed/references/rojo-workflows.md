# Rojo Workflows

Use this reference when a task mentions Rojo, `default.project.json`, `*.project.json`, Studio sync, `rojo serve`, `rojo build`, `rojo sourcemap`, Rojo plugin setup, Aftman/Rokit tool execution, or multi-place Roblox repos.

## Current Sources

For exact Rojo behavior, check current upstream docs before making brittle claims:

- Rojo v7 docs: https://rojo.space/docs/v7/
- Installation and plugin: https://rojo.space/docs/v7/getting-started/installation/
- Project format: https://rojo.space/docs/v7/project-format/
- Sync details: https://rojo.space/docs/v7/sync-details/
- Recommended workflows: https://rojo.space/docs/v7/workflows/

Prefer the repo-pinned Rojo version over global memory. If the project uses Aftman, Rokit, Foreman, npm scripts, or another wrapper, run commands through that existing path when possible.

## First Pass

1. Run `python3 <skill-dir>/scripts/bloxed_doctor.py <project-root>`.
2. Identify project files: `default.project.json`, `*.project.json`, nested project files, place files, and package scripts.
3. Inspect toolchain manifests: `aftman.toml`, `rokit.toml`, `foreman.toml`, `package.json`, `wally.toml`, `selene.toml`, `stylua.toml`, and `.luaurc`.
4. Determine workflow type:
   - Partially managed Rojo: scripts or selected folders live in files; Studio/Team Create still owns most instances.
   - Fully managed Rojo: the place can be reproduced from files and model assets.
5. Check whether the task needs Studio sync, a file build, sourcemaps, or only project JSON edits.

## Project File Model

Rojo project files are `.project.json` files. Key fields to notice:

- `name`: build output name.
- `tree`: root instance description.
- `servePort`: default port for `rojo serve`; `--port` overrides it.
- `serveAddress`: default listen address; `--address` overrides it.
- `servePlaceIds`: allowlist of place IDs the project may sync to.
- `placeId` and `gameId`: current place/universe IDs when Studio connects.
- `globIgnorePaths`: source globs to ignore.
- `emitLegacyScripts`: whether to emit `Script` and `LocalScript` instances instead of newer run-context behavior.

Instance descriptions commonly use:

- `$className`: Roblox class to create.
- `$path`: filesystem path relative to the project file.
- `$properties`: properties applied to the instance.
- `$ignoreUnknownInstances`: whether Rojo deletes unknown children under that node during sync.

Treat `$ignoreUnknownInstances` as a data-loss boundary. In partially managed places, keep it conservative unless the user explicitly wants Rojo to own that subtree.

## File-to-instance Rules

Use Rojo sync details for current rules. Common rules:

- `*.server.lua` -> `Script`.
- `*.client.lua` -> `LocalScript`.
- `*.lua` -> `ModuleScript`.
- `init.server.lua`, `init.client.lua`, and `init.lua` turn the parent directory into the script instance.
- Only one `init` script should exist in a folder.
- `.model.json` can define hand-authored instance trees such as `RemoteEvent` folders.
- `.meta.json` can set class, properties, disabled scripts, or ignore behavior for filesystem-backed instances.
- `.rbxm` and `.rbxmx` model files can represent Studio-authored assets, but not every property can live-sync.

Avoid renaming files or folders casually. Names define Roblox instance names and can break requires, remotes, assets, and saved references.

## Command Patterns

Prefer existing scripts such as `npm run build`, `pnpm rojo:serve`, or `just rojo` when present. Otherwise use the pinned toolchain:

```sh
aftman install
rojo build default.project.json -o build.rbxlx
rojo sourcemap default.project.json -o sourcemap.json
rojo serve default.project.json
```

If the project uses Rokit:

```sh
rokit install
rojo build default.project.json -o build.rbxlx
rojo sourcemap default.project.json -o sourcemap.json
rojo serve default.project.json
```

Direct Rojo commands:

```sh
rojo fmt-project default.project.json
rojo plugin install
rojo serve default.project.json --port 34872
rojo build default.project.json -o build.rbxlx
rojo build default.project.json --watch -o build.rbxlx
rojo sourcemap default.project.json -o sourcemap.json
rojo sourcemap default.project.json --include-non-scripts -o sourcemap.json
```

Do not run `rojo upload` or publish-like commands without explicit user approval and the correct authenticated context.

## Studio Sync

For live sync:

1. Install the matching major-version Rojo plugin with `rojo plugin install` or the official plugin source.
2. Start `rojo serve <project>`.
3. Connect from the Studio plugin to the server address/port.
4. Verify the target place is allowed by `servePlaceIds` when the project uses it.
5. Watch Studio Output and the Rojo server logs for sync errors.

Rojo live sync is not a full Studio replacement. Some properties and binary data are better verified by building/opening a place file. If `rojo serve` fails, inspect JSON validity, `$path` existence, duplicate names, unsupported properties, plugin version mismatch, port conflicts, and `servePlaceIds`.

## Build And Sourcemap

Use `rojo build` when a file artifact is needed for CI, inspection, Studio opening, or publish preparation:

- `.rbxlx` or `.rbxl` for places.
- `.rbxmx` or `.rbxm` for models/plugins.
- Use `--watch` only during local development.

Use `rojo sourcemap` when tests, Luau tooling, stack traces, or generated code need file-to-instance mapping. Include non-scripts only when the consumer needs them, because sourcemaps can get noisy.

Generated artifacts such as `build.rbxlx` and `sourcemap.json` are usually not committed unless the repo already tracks them.

## Multi-place Projects

For multi-place games:

- Look for separate `*.project.json` files per place.
- Keep shared code in `ReplicatedStorage` or package modules that every place maps consistently.
- Keep server-only systems in each place's `ServerScriptService` tree unless deliberately packaged.
- Use `servePlaceIds` to prevent accidental sync into the wrong place.
- Name build outputs by place, such as `lobby.rbxlx`, `arena.rbxlx`, or `trade-hub.rbxlx`.
- Avoid changing shared paths without checking every project file and Roblox-TS/Luau import path.

If one root includes nested project files, inspect both the parent and included project before moving files.

## Troubleshooting Checklist

- Invalid JSON, comments/trailing commas unsupported by the pinned Rojo version, or wrong file extension.
- `$path` points outside the project unexpectedly or to a missing file.
- Two filesystem entries map to the same instance name.
- A folder has more than one `init` script.
- A LocalScript is mapped into a container where it will not run.
- Server authority code accidentally maps to `ReplicatedStorage`, `StarterPlayerScripts`, or `StarterGui`.
- `$ignoreUnknownInstances` deletes Studio-authored children in a partially managed place.
- The Rojo plugin major version does not match the CLI major version.
- `rojo serve` port is already in use, or Studio is connected to the wrong address.
- Sourcemap is stale after moving files.

When fixing Rojo structure, preserve the user's intended Studio ownership boundary. The safest change is usually to update one `$path`, one module placement, or one validation script, then run `rojo build` or `rojo sourcemap` before broader rearrangement.
