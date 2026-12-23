# Tooling And Project Layouts

Use this reference when starting a Roblox repo, adapting an existing project, or deciding where code should live.

## First Pass

Run:

```bash
python3 <skill-dir>/scripts/bloxed_doctor.py <project-root>
```

Then inspect the files it points to. Prefer the project's current stack over introducing new tools.

## Detection Heuristics

- `default.project.json` or `*.project.json`: Rojo file-to-instance mapping.
- `rokit.toml`, `aftman.toml` or `foreman.toml`: pinned Roblox toolchain.
- `wally.toml`: package dependencies.
- `selene.toml`: Luau lint rules.
- `stylua.toml`: Luau formatting.
- `.luaurc`: Luau language server settings.
- `package.json` plus `roblox-ts`: Roblox-TS workflow.
- `*.rbxl` or `*.rbxlx`: Studio place file workflow.

For Rojo-specific setup, sync, project JSON, sourcemap, and multi-place work, load `rojo-workflows.md`.

## Default File Layout

Only propose this when the repo has no stronger convention:

```text
src/
  server/
  client/
  shared/
  replicated/
  studio/
default.project.json
rokit.toml
wally.toml
selene.toml
stylua.toml
```

Common Rojo mapping:

- `src/server` -> `ServerScriptService`
- `src/client` -> `StarterPlayer/StarterPlayerScripts`
- `src/shared` -> `ReplicatedStorage/Shared`
- `src/replicated` -> `ReplicatedStorage`
- `src/studio` -> `ServerStorage` or plugin-only tooling, depending on project intent

## Tooling Defaults

Use only when absent and appropriate:

- Rokit to pin `rojo`, `wally`, `selene`, `stylua`, and optional `lune`.
- Rojo for source control and builds.
- Wally for shared packages such as cleanup utilities, signals, promises, testing frameworks, and networking helpers when the project already accepts packages.
- Selene plus StyLua for static checks and formatting.
- Jest Roblox (`roblox/jest` and `roblox/jest-globals` on Wally) for pure ModuleScript logic. Keep an existing framework where the project has one.

Aftman and TestEZ are archived. Leave them working in existing projects and suggest a move when the task touches them. Rokit reads an existing `aftman.toml`.

Do not add a package manager or new framework for a tiny one-file fix.

## Code Conventions

- Use `--!strict` when the surrounding codebase uses typed Luau or when adding new isolated modules.
- Acquire services once near the top: `local Players = game:GetService("Players")`.
- Keep server code in server-only containers; never put authoritative economy, inventory, purchase, anti-cheat, or persistence logic in client scripts.
- Put shared constants, type definitions, pure helpers, and remote definitions in shared modules.
- Avoid circular module dependencies. Use explicit initialization functions for systems that must reference each other.
- Store connection objects and clean them up on player leave, character removal, component destroy, or feature shutdown.

## New Project Sequence

1. Define game concept, core loop, target devices, and MVP scope.
2. Choose file-based or Studio-first workflow. Prefer file-based when the user wants code collaboration or version control.
3. Create the minimal Rojo tree and tool manifests.
4. Add one playable vertical slice before broad content generation.
5. Add validation commands and Studio playtest steps.

## Existing Project Sequence

1. Run the doctor script and read project guidance.
2. Identify source-of-truth files: Rojo tree, Studio-only instances, package manifests, test scripts.
3. Match naming, module pattern, signal/cleanup library, formatter, and lint style.
4. Make the smallest coherent change.
5. Run the same checks the project already exposes before inventing new ones.
