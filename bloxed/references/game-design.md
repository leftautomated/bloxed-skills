# Game Design Workflow

Use this reference for new games, major mechanics, economy design, onboarding, progression, monetization planning, and release readiness.

## Concept Brief

Capture these before building:

- Genre and player promise.
- Target devices and session length.
- First 30 seconds, first 5 minutes, and first returning session.
- Core loop: action, reward, upgrade, unlock, social proof, and reason to return.
- MVP systems vs later content.
- Risks: technical complexity, moderation/policy, data loss, exploitability, content volume, or performance.

If the user gives only a genre, make a small assumption set and keep scope to a vertical slice.

Ask only about missing choices that materially change the build: player mode, target devices, scope, or a required creative direction. Reuse answers already in the project and make reversible assumptions explicit. A complete questionnaire is not a prerequisite to a first playable loop.

## Full-game Build Record

For a game build spanning multiple milestones, extend the existing design/task record, or create a concise record in the project's documentation location. Small features do not need a separate build document.

Keep enough state to resume work:

- Player promise, loop, player count, controls/devices, visual direction, and MVP boundaries.
- Systems and dependencies, saved-data schema, and server/client contracts.
- Map zones and connections, UI screens, and essential music/SFX.
- Asset inventory with logical keys and production needs; use `asset-pipeline.md` when producing or importing assets.
- Monetization decision, including none; add products only when in scope, with exact benefits and intended prices.
- Target creator, experience/universe, and place when known; distinguish local work from uploads, product creation, publishing, and public access.
- Milestone state, changed files/instances, created IDs, blockers, and verification evidence. Distinguish implemented, tested, and released.

Update at meaningful milestones. On resume, reconcile the record with files, the connected Studio place, and external IDs before repeating work. Reuse existing assets and products rather than creating duplicates from a stale checklist.

## Production Order

Use dependency order rather than a mandatory phase sequence:

1. Inspect existing work and choose the source of truth. Preserve the place's content and the user's established workflow.
2. Block out enough world and UI to implement the core loop; load `world-building.md` for map/model work.
3. Prove the first loop with local/test assets and safe persistence boundaries before broad content generation.
4. Add progression and other requested systems, then replace temporary assets through the project's registry. Missing upload or product IDs should leave the affected feature disabled and explicitly pending.
5. Verify the first-session journey, failure/recovery paths, and target devices before release preparation.

Missing Studio or account access blocks the checks or external actions that need it; continue useful file-based work and record what remains unverified. A playable build, published version, and public experience are separate outcomes.

## Core Loop Template

1. Player sees a clear goal.
2. Player performs a simple action with responsive feedback.
3. Server validates and grants reward.
4. Reward unlocks choice, upgrade, cosmetics, access, or social status.
5. UI points to the next achievable goal.
6. Session leaves a reason to return.

Design the first loop so it can be tested without purchases, rare drops, or long grinding.

## Genre Pivots

- Obby: movement clarity, checkpoint reliability, respawn speed, readable hazards, fair difficulty curve.
- Simulator: satisfying collection, upgrade math, zone unlocks, pets/companions, prestige, anti-macro assumptions.
- Tycoon: ownership, build pads, cash flow, save/restore, cooperative or competitive pressure.
- RPG/adventure: quests, inventory, combat, NPCs, progression gates, world streaming.
- Horror: pacing, audio, lighting, scripted moments, safe respawns, age suitability.
- Combat/arena: server authority, hit validation, latency strategy, matchmaking, anti-cheat.
- Social hangout: avatar expression, UGC-safe spaces, moderation, mini activities, retention events.

## Economy And Progression

- Keep all balances data-driven through config modules or tables.
- Use server-side formulas for currency, XP, purchases, drops, and unlocks.
- Build a spreadsheet-style model before adding large content tables.
- Include sinks, caps, and catch-up mechanics where needed.
- Separate permanent progression from run/session state.

## Monetization

- Design non-purchase fun first.
- Use game passes for durable perks and developer products for consumable or repeatable grants.
- Put purchase prompts after value is understood, not before onboarding.
- Server grants only after current official purchase callbacks and ownership checks succeed.
- Check current Roblox policy docs for paid random items, subscriptions, ads, region restrictions, and account eligibility.

## Accessibility And Platform Fit

- Support controller, touch, keyboard, and mouse where the genre expects it.
- Keep UI readable on phones and safe around notches/system insets.
- Avoid color-only state.
- Reduce punishment from disconnects, respawns, and brief latency spikes.
- Profile on low graphics quality and lower-end devices for VFX-heavy experiences.

## New Game Deliverables

For `bloxed:new-game`, produce:

- One-paragraph concept and target audience.
- MVP feature list and explicit non-goals.
- Rojo/Studio structure.
- Data schema draft.
- Remote contract draft.
- First playable implementation plan.
- Test plan covering local solo, two-player, persistence, exploit attempts, and performance.
