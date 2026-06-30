# Bloxed

Bloxed is a Roblox game development skill for AI coding agents. It helps agents plan, build, debug, review, secure, optimize, and ship Roblox experiences using current Roblox Creator Hub docs instead of stale API memory.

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
- Server-client architecture, remotes, DataStores, and Open Cloud
- Observability, traceable debugging, AnalyticsService, Error Report, and Creator Hub monitoring
- Native-first external service decisions with HttpService, Secrets Store, Open Cloud, and backend/database boundaries
- UI/HUD, animation, VFX, audio, physics, NPCs, teleport, and matchmaking
- Monetization, security, performance, publishing, liveops, and validation loops

## Structure

```text
bloxed/
├── SKILL.md
├── agents/openai.yaml
├── references/
│   ├── architecture.md
│   ├── current-docs.md
│   ├── game-design.md
│   ├── observability-external-services.md
│   ├── studio-mcp.md
│   ├── subsystems.md
│   ├── tooling-projects.md
│   └── validation-loops.md
└── scripts/
    ├── bloxed_doctor.py
    └── eval_bloxed.py
```

## Verify

Run the bundled evals after editing the skill:

```sh
python3 bloxed/scripts/eval_bloxed.py bloxed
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

## Usage

Invoke the skill by asking your agent to use `$bloxed`, for example:

```text
Use $bloxed to add secure DataStore-backed inventory saving to this Roblox project.
```

```text
Use $bloxed to review my RemoteEvents for exploit paths and missing validation.
```
