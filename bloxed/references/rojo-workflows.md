# Rojo Workflows

Use this reference when a task mentions Rojo, `default.project.json`, `*.project.json`, Studio sync, `rojo serve`, `rojo build`, `rojo sourcemap`, Rojo plugin setup, pinned toolchain execution, or multi-place Roblox repos.

This file is not a Rojo manual. It is a lookup protocol and safety checklist. Fetch current Rojo docs and inspect the pinned local CLI before making exact claims about project fields, file-to-instance mapping, command flags, plugin behavior, or sync limitations.

## Current Sources

Use the relevant source at task time:

- Rojo v7 docs: https://rojo.space/docs/v7/
- Installation and plugin: https://rojo.space/docs/v7/getting-started/installation/
- Project format: https://rojo.space/docs/v7/project-format/
- Sync details: https://rojo.space/docs/v7/sync-details/
- Recommended workflows: https://rojo.space/docs/v7/workflows/
- Local CLI: `rojo --version`, `rojo --help`, and `rojo <subcommand> --help`

Prefer project-local truth over global assumptions: package scripts, `rokit.toml`, `aftman.toml`, `foreman.toml`, lockfiles, and the Rojo version available on `PATH`.

## Lookup Router

- Project JSON edits: fetch Project Format, then inspect the local `.project.json` file.
- File-to-instance mapping, model files, metadata files, or script naming: fetch Sync Details.
- Plugin install or Studio connection: fetch Installation and check local `rojo plugin --help` or `rojo serve --help`.
- Partially managed vs fully managed workflow: fetch Recommended Workflows and inspect what Studio still owns.
- Command flags or output formats: run the pinned CLI help for that command.
- Multi-place repo: inspect every relevant project file, then fetch docs for any exact behavior you depend on.

If live browsing is unavailable, say the docs were not refreshed and use the pinned CLI plus conservative assumptions.

## Execution Loop

1. Run `python3 <skill-dir>/scripts/bloxed_doctor.py <project-root>`.
2. Identify the project files, toolchain manifests, package scripts, generated artifacts, and place/model files.
3. Determine whether the task needs docs, local CLI help, Studio sync, a file build, sourcemaps, or only file edits.
4. Fetch the relevant current Rojo page before editing exact project fields or relying on sync mapping behavior.
5. Inspect scripts and hooks for sync, upload or deployment side effects before using them. Prefer reviewed local checks or pinned toolchain commands.
6. Check the [sync safeguards](#stable-guardrails) before changing mapped files or project settings. Make the smallest coherent change.
7. Validate with the repo's existing command first; otherwise use the pinned Rojo CLI after checking its help.
8. Report which docs page or CLI help was used for exact behavior.

## Stable Guardrails

- Do not run `rojo upload` or publish-like commands without explicit user approval and the correct authenticated context.
- Before editing a watched path or connecting a plugin, identify the actual sync target and compare the proposed tree with Studio. Include removals caused by moves, renames and unknown instances. The doctor's deletion warnings cover project mappings only. Check metadata, nested projects and the actual plugin diff too.
- Apply [write safeguards](studio-mcp.md#safety-boundaries) to shared or borrowed destinations and potential deletions. If the impact cannot be previewed or exceeds approval, work in an unsynced copy and build offline.
- Do not assume live sync covers every property or binary asset. If the task depends on exact Studio state, build/open a place file or verify in Studio.
- Do not commit generated build files or sourcemaps unless the repo already tracks them.
- Do not rename mapped files/folders casually; names often affect Roblox instance paths, imports, remotes, and saved references.
- If the Rojo plugin, CLI, project file, and docs disagree, stop and surface the mismatch instead of forcing a sync.

## Output Expectations

For Rojo tasks, include:

- Project file(s) inspected.
- Current docs or CLI help checked.
- Command(s) run and whether they used a pinned toolchain or existing script.
- Any Studio-only verification steps, especially plugin connection or live sync checks.
