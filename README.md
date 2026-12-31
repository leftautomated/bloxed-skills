# Bloxed

Bloxed is a Roblox game development skill for AI coding agents. It helps agents plan, build, debug, review, secure, optimize, create game assets, and ship Roblox experiences using current Roblox Creator Hub docs instead of stale API memory.

## Coding Agent Prompt

If you want a coding agent to install or update Bloxed for you, give it this prompt:

```text
Install or update the Bloxed skill for this coding agent.

Use skills.sh to check whether the `bloxed` skill is already installed. If it is installed, update it with the appropriate command:

- Project install: `npx skills update bloxed -y`
- Global install: `npx skills update bloxed -g -y`

If it is not installed, install it from `leftautomated/bloxed-skills` with `--skill bloxed`. Use a project install unless I ask for a global agent install; for a global Codex install, run:

`npx skills add leftautomated/bloxed-skills --skill bloxed -g -a codex -y`

Afterward, verify that `$bloxed` is available.
```

## Install

Install with `skills.sh`:

```sh
npx skills add leftautomated/bloxed-skills --skill bloxed
```

Install globally for Codex:

```sh
npx skills add leftautomated/bloxed-skills --skill bloxed -g -a codex -y
```

Install from the full GitHub URL:

```sh
npx skills add https://github.com/leftautomated/bloxed-skills --skill bloxed
```

List the available skills without installing:

```sh
npx skills add leftautomated/bloxed-skills --list
```

## Update

Installed skills are copied into the target agent/project, so they do not update automatically when this repository changes.

Update a project install:

```sh
npx skills update bloxed -y
```

Update a global install:

```sh
npx skills update bloxed -g -y
```

Or reinstall explicitly:

```sh
npx skills add leftautomated/bloxed-skills --skill bloxed -g -a codex -y
```

## What It Covers

- Roblox Studio, Luau, Rojo, Script Sync, and Studio MCP workflows
- Docs-first Rojo project JSON, plugin sync, serve/build/sourcemap, multi-place, and pinned toolchain workflows
- Roblox's current best practices list, checked before engine code is written
- Server-client architecture, Server Authority, remotes, DataStores, and Open Cloud
- Observability, traceable debugging, AnalyticsService, Error Report, and Creator Hub monitoring
- Native-first external service decisions with HttpService, Secrets Store, Open Cloud, and backend/database boundaries
- Cross-device input actions and filtering for text players write
- UI/HUD, icons, image assets, animation, VFX, audio, physics, NPCs, teleport, and matchmaking
- Blender R15 character modeling, rig tiers, scripted animation, moderation-safe shader toggles, and FBX-to-Roblox export
- Three.js mockups of props, effects and scenes, measured against a reference and checked against Roblox's limits before anything is built
- Full-game build records, asset provenance and load checks, safe model intake, map production, and first-session/device QA
- Game feel, input buffering, camera/combat feedback, frame budgets, pooling, spatial queries, and time slicing
- Monetization, security, performance, publishing, liveops, and validation loops

For a 3D asset or route that looks wrong, ask for `bloxed:visual`. The [visual guide](bloxed/references/visual-diagnostics.md) compares five player views and maps symptoms to small tests.

For sound effects, ambience, mixing or audio that plays late or not at all, ask for `bloxed:sound`. The [sound guide](bloxed/references/sound-design.md) covers cue sheets, takes, measurements, levels and Roblox audio wiring.

## Compare game feel

Ask for `bloxed:compare` to tune movement, camera and impact feedback in a synchronized local comparison. The [gameplay guide](bloxed/references/gameplay-checks.md) includes timing and collision fixtures, GLB surface diagnostics, and recorded camera checks for overdraw, detail changes and streaming. The simulations run locally. A project driver supplies real play observations.

## Mockups

Ask for `bloxed:mockup` to settle how something looks before building it in Roblox.

```text
Use $bloxed to mock up a brazier for our dungeon in Three.js. The reference is brazier.mp4.
```

The agent writes one scene file. The bundled tool draws it, films it, plays it beside the reference, measures the two in stills and in movement, exports the meshes and flipbooks, and checks them against Roblox's limits. Every picture comes twice: the look you want, and what is left of it once only the pieces Roblox can take are there. Nothing is handed over for Studio until a person approves the look. Then it writes the model, the pictures, the steps, and two scripts: one makes the lights and effects in Studio, and the other has them move in the game as they did in the mockup. The [mockup guide](bloxed/references/threejs-mockups.md) covers the whole path.

It needs Python 3.9, any Chromium browser, and ffmpeg for clips. Nothing is uploaded.

Ask for `bloxed:painterly` to try [Painterly 3D Pixel Art](bloxed/references/painterly.md). Start an editable Three.js forest study with `python3 bloxed/scripts/mockup.py new clearing --style painterly`. Other mockups keep their usual starter.

## Playtesting

Ask for `bloxed:playtest` or describe the behavior you want tested.

```text
Use $bloxed to playtest the game as all applicable personas. Quit during critical actions, rejoin, explore alternate routes, fix reproducible bugs and replay regressions.
```

For a smaller change, the skill targets the affected journey. It records failed, blocked and untested cases separately. The agent uses available Studio tools for actual play. The [playtest guide](bloxed/references/playtest.md) covers ten personas, timing checks and replay. The bundled Python helper generates plans, checks observations and can run a project-supplied driver. It does not include a Roblox runtime.

For a player choice, add `--interaction gate` to the helper's `plan` command. The [interaction guide](bloxed/references/playtest-evidence.md) shows how to compare taking the action, passing it by and recovering after a mistake.

On Mac, the bundled [background launcher](bloxed/references/studio-mcp.md#disposable-studio-tests-on-mac) opens a temporary copy for MCP playtests. The agent finishes that session without a save prompt and verifies that the editor exited. This requires Swift command line tools and a signed in Studio installation.

The [Studio cleanup workflow](bloxed/references/studio-mcp.md#studio-session-ownership) reuses an editor across cases and preserves existing sessions. Studio drivers must support inventory and targeted cleanup. The runner checks the before and after inventories and rejects unresolved cleanup. It never kills Studio processes itself.

## Structure

```text
bloxed/
├── SKILL.md
├── agents/openai.yaml
├── assets/threejs-mockup/
├── references/
│   ├── architecture.md
│   ├── asset-pipeline.md
│   ├── blender-r15.md
│   ├── current-docs.md
│   ├── game-design.md
│   ├── gameplay-checks.md
│   ├── game-feel.md
│   ├── observability-external-services.md
│   ├── performance-patterns.md
│   ├── painterly.md
│   ├── playtest.md
│   ├── playtest-evidence.md
│   ├── rojo-workflows.md
│   ├── sound-design.md
│   ├── studio-mcp.md
│   ├── subsystems.md
│   ├── threejs-mockups.md
│   ├── tooling-projects.md
│   ├── validation-loops.md
│   ├── visual-diagnostics.md
│   └── world-building.md
└── scripts/
    ├── bloxed_doctor.py
    ├── eval_bloxed.py
    ├── mockup.py
    ├── playtest.py
    └── studio-background.swift
```

## Verify

Run the bundled evals after editing the skill:

```sh
python3 bloxed/scripts/eval_bloxed.py bloxed
```

Test the mockup tool, which draws in a browser nobody sees (a few minutes):

```sh
cd tests/mockup && python3 -B -m unittest && node --test
```

Check that `skills.sh` can discover the package:

```sh
npx skills add . --list
```

Run the Codex skill validator if it is available locally:

```sh
python3 ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py bloxed
```

The GitHub Actions workflow in `.github/workflows/ci.yml` runs the portable share-readiness checks for pull requests and pushes.

## Compare skill revisions

The [gate exercise](tests/gate/request.md) tests a small Luau fix, safe Studio follow up and a visual diagnosis. The starting module intentionally accepts invalid inputs and can double charge. Keep this fixture outside published games.

Give each fresh session only a temporary copy of [the exercise folder](tests/gate) and the same Lune version. Use the same model and task with no skill, the previous skill and the candidate. Keep the [independent checker](tests/check-gate.luau) outside the session until it finishes. Place the returned folder under `gate/` beside the checker in a temporary directory and run `lune run check-gate.luau` there. The starting code passes 25 of 36 cases. Also run the returned tests against both the repair and the original fault.

Compare the handoffs for verified isolation before autosave, a concrete double tap check, a return view at player speed and a reversible layout experiment. Record unnecessary interruptions and actual context usage when available. This exercise evaluates advice about the scene. It cannot establish rendered quality or Studio behavior.

## Usage

Invoke the skill by asking your agent to use `$bloxed`, for example:

```text
Use $bloxed to add secure DataStore-backed inventory saving to this Roblox project.
```

```text
Use $bloxed to review my RemoteEvents for exploit paths and missing validation.
```

## License

[MIT](LICENSE)
