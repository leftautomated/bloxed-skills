# Current Docs Discipline

Use this reference whenever exact APIs, limits, permissions, deprecations, marketplace policy, Open Cloud endpoints, Studio MCP setup, or tool behavior matter.

## Roblox Official Sources

Start from the live agent index:

- Roblox docs index: https://create.roblox.com/docs/llms.txt
- Engine API index: https://create.roblox.com/docs/reference/engine/llms.txt
- Open Cloud API index: https://create.roblox.com/docs/cloud/llms.txt
- Deprecated Engine APIs: https://create.roblox.com/docs/reference/engine/deprecated.md
- AI coding harness / Studio MCP: https://create.roblox.com/docs/en-us/ai/build.md
- Script Sync: https://create.roblox.com/docs/en-us/scripting/sync.md
- External tools: https://create.roblox.com/docs/en-us/projects/external-tools.md

The Roblox index explicitly separates Engine APIs from Open Cloud APIs. Engine APIs are Luau objects accessed inside an experience with `game:GetService()` and other runtime objects. Open Cloud APIs are HTTP endpoints called from external servers or tools. Do not mix them.

## Lookup Procedure

1. Fetch `https://create.roblox.com/docs/llms.txt` when starting a broad or unfamiliar Roblox task.
2. For Luau scripts inside experiences, route to `https://create.roblox.com/docs/reference/engine/llms.txt`, then fetch the specific class, enum, datatype, library, or global page.
3. For external server/tool integrations, route to `https://create.roblox.com/docs/cloud/llms.txt`, then fetch the specific Open Cloud endpoint or guide.
4. Check `https://create.roblox.com/docs/reference/engine/deprecated.md` before using older APIs found in examples or legacy code.
5. For policies, purchases, subscriptions, ads, paid random items, data privacy, safety, or compliance, fetch the current official page before answering.
6. If live browsing is unavailable, say that exact API details were not refreshed and implement the most conservative pattern.

## Common Modernization Checks

Verify these against current docs before using or replacing them:

- Legacy scheduler globals: prefer `task.wait`, `task.spawn`, and `task.delay`.
- Legacy BodyMover classes: prefer constraint-based movers such as `AlignPosition`, `AlignOrientation`, `LinearVelocity`, `AngularVelocity`, and `VectorForce` where appropriate.
- Animation loading: prefer `Animator:LoadAnimation` over deprecated humanoid loading patterns.
- Chat: prefer modern `TextChatService` behavior when implementing chat-facing systems.
- Runtime vs REST: never call Open Cloud as if it were an in-experience service.

## Third-party Tool Sources

Use project-local manifests first, then official upstream docs:

- Rojo: `default.project.json`, `*.project.json`, https://rojo.space/docs
- Aftman: `aftman.toml`, https://github.com/LPGhatguy/aftman
- Wally: `wally.toml`, https://wally.run
- Selene: `selene.toml`, https://kampfkarren.github.io/selene
- StyLua: `stylua.toml`, https://github.com/JohnnyMorganz/StyLua
- Luau language: `.luaurc`, https://luau.org
- Roblox-TS: `package.json`, `tsconfig.json`, https://roblox-ts.com

## Skill Authoring Sources

Bloxed follows progressive disclosure and concise authoring:

- OpenAI Codex skills: https://developers.openai.com/codex/skills
- Anthropic skill authoring best practices: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices

Keep `SKILL.md` short, put domain detail in one-hop references, and use scripts only for repeatable deterministic checks.
