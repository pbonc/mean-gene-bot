# Homey: design doc

Status: draft v0.1. Nothing is built yet. This document fixes the shape of the project so each piece can ship as a small PR.

## 1. Pitch

Homey is a persistent, shared game for a streamer and their chat. Viewers are characters in one community that builds a base together and sends a wagon out on risky extraction runs. It mixes base building, extraction, RPG classes, crafting and gacha. It runs live and async, scales from 5 viewers to 500, and a new viewer can join with a single command.

Goals:

- Persist between streams, so there is always something to come back to.
- Give viewers different ways to help (fishing, crafting, building, dungeoneering).
- Make the streamer's decisions (plotting builds, calling expeditions) the live moments.
- Scale up and down without changing the rules.
- Join instantly: no waiting for a round or turn.

Non-goals:

- No real-money mechanics. Quarters are a fake currency with no purchase or cash-out path.
- No turn order. Play is timer- and cooldown-based.

## 2. Architecture

One headless game server owns all state and rules. Everything else is a front end.

```mermaid
flowchart TB
    subgraph Core["Game server (source of truth)"]
        W[World state & save]
        T[Tick / timers]
        E[Event log]
    end
    subgraph Systems
        P[Players & classes]
        B[Base & work orders]
        R[Resources & crafting]
        X[Wagon expeditions]
        G[Gacha shrine]
        C[Casino / trading]
    end
    subgraph Fronts["Front ends"]
        CH[Chat commands]
        WEB[Viewer web page]
        OV[Stream scene / overlay]
        ST[Streamer control panel]
    end
    Fronts --> Core
    Core --> Systems
```

Principles:

- The server is the only place rules live. Front ends send actions and render state.
- A standalone game client can be added later as another front end.
- Reuse existing pieces: the overlay server, the Control Center, quarters, the fishing game and the `!me` profile.
- Game content (recipes, blueprints, classes, loot tables, gacha pools) is config files, not code, so it can be tuned without releases.

## 3. Players and classes

- A viewer's first command creates their character with a default role.
- Each character has an inventory, quarters, skills with XP, and a collection of unlocked classes.
- Classes are unlocked mainly through the gacha shrine.
- Changing class is instant and free at the base. It is locked while the viewer is on a wagon run.
- A class biases which skills and activities the viewer is good at (builder, angler, medic, scout, and so on).
- Viewers who join while the wagon is out take a default base role until it returns.

## 4. Resources and crafting

- Raw materials come from activities (fishing, foraging, mining) and expedition loot.
- Recipes turn materials into parts, gear and building inputs. Recipes are unlocked through play and the gacha shrine.
- The shared stockpile is held by the base. Personal inventory is held by each character.
- The fishing game stays its own system and feeds food and materials into Homey through a narrow interface.

## 5. Base and work orders

The streamer plans, and the viewers do the work.

1. **Plot.** The streamer places a blueprint on the base grid (workshop, wall, farm plot, and so on). It appears as a ghost on the stream scene.
2. **Requirements.** Each blueprint lists materials and skill requirements. Plotting it creates a work order in the Needs Materials state.
3. **Stock.** Materials come from the shared stockpile when the streamer approves, or from viewer donations to that order.
4. **Build.** Viewers join an order (`!build <order>` or on the web page). Each helper adds progress per tick based on their relevant skill and class.
5. **Speed.** More helpers and higher skill mean faster completion. A blueprint can require a minimum skill or role to start.
6. **Complete.** The structure goes live and applies its effect, such as better yields, a wagon upgrade or cheaper gacha pulls. Helpers earn XP and credit.

Order states: `planned` → `needs_materials` → `ready` → `in_progress` → `complete` (or `cancelled`, refunding materials).

Open questions:

- Does partial progress keep ticking when no one is assigned, or pause?
- Is there a cap on helpers per order?
- Can a viewer work on several orders at once?

## 6. Wagon expeditions (extraction)

- The streamer calls an expedition. Viewers choose Go or Stay.
- Go: the viewer commits their class and gear and takes on risk. Chat votes, with timers, steer the wagon at decision points.
- Stay: the viewer keeps the base running. Base strength (walls, supplies, medics at home) improves the expedition's odds.
- Failure can cost gear or a character's progress on that run. Death gives a legacy bonus instead of a permanent loss.
- Loot comes back to the stockpile and feeds the base.
- Votes use timers so large crowds do not slow the run down. Crew size changes speed and ceiling, not rules.

## 7. Gacha shrine

- Pullable: recipes, classes, items.
- Pulls cost quarters, with free pulls from daily activity and live stream time.
- Pity: a guaranteed rare after N pulls, tracked per viewer.
- Duplicates convert to upgrade shards, so no pull is wasted.
- Banners: rotating featured pools tied to events or seasons.
- Odds and pity rules are published via `!odds` and on the web page.
- Pulls should broaden options more than raw power, so new viewers are not locked out.
- A communal shrine that everyone feeds is a possible way to keep small and large audiences level.

## 8. Casino and trading

- Quarters sinks: group gambling games, with odds that are published.
- Viewer-to-viewer trading of items and materials.
- No cash-out and no way to buy quarters.

## 9. Front ends

- **Chat commands:** the primary interface, built in the existing bot as cogs.
- **Viewer web page:** map, inventory, class swap, work orders, trading and the shrine.
- **Stream scene:** a 2D view of the base and wagon as an OBS browser source.
- **Streamer control panel:** plotting blueprints, calling expeditions, approving orders. This builds on the Control Center.

## 10. Scaling and join rules

- Actions are per-person and run on cooldowns and timers, never turn order.
- Aggregated results (build speed, expedition odds) scale with crowd size.
- Group decisions are votes with timers.
- A viewer's first command makes a character. Mid-event joiners get a support role.

## 11. Seasons and persistence

- State is saved to a database with an event log, so it can be replayed and audited.
- A season is a long run (4-6 weeks) toward a goal, then a reset with a hall of fame and carry-over legacy bonuses.

## 12. Build order

1. This design doc, with numbers for the economy.
2. Headless core: world state, players, resources, tick, save. A few chat commands. Tests, no art.
3. Work orders and base grid.
4. Stream scene (2D overlay) showing the base.
5. Viewer web page.
6. Expeditions.
7. Gacha shrine.
8. Casino and trading, then polish and seasons.

Each step ships as a small PR.

## 13. Open questions

- Theme and setting (journey, wasteland, fantasy, space).
- Exact economy numbers: resource yields, order costs, pull prices.
- Work-order questions in section 5.
- Which fishing outputs feed Homey, and which stay separate.
- Standalone client vs. web-only for the stream scene.
