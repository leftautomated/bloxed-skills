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
