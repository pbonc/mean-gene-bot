# MeanGene Fishing Game

## Architecture

Fishing is one persistent game with two read-only browser presentations. `FishingService` is the sole authority for random rolls, weather, catches, progression, inventory, records, and cooldowns. The Twitch cog translates the `!fish` command tree into service calls. The existing overlay server sends service snapshots and events to every connected OBS browser source.

Opening or closing either page has no gameplay side effect. Both pages may be connected at once. A backend event has a UUID `event_id`; renderers deduplicate it locally and never generate catches.

## Storage

The default database is `data/fishing.db` (SQLite, WAL mode).

- `anglers`: identity, opt-in, Fishing Points, lifetime Gold, boat, colors, bait, rare inventory, aggregate totals, action schedule, and cooldown.
- `species_stats`: per-angler/species catches, medal counts, and personal best.
- `lake_records`: the durable winner and weight for each species.
- `fishing_meta`: global weather and its last-change time.

Transient renderer coordinates are deliberately absent. Each renderer derives stable positions from Twitch user IDs in its own coordinate system.

## WebSocket contract

Clients connect to `/ws` and send:

```json
{"type":"request_fishing_state"}
```

The server replies with `fishing_state` version 1 containing `server_time`, `weather`, active opted-in `anglers`, and `lake_records`. Authoritative changes are broadcast once as:

```json
{
  "type": "fishing_event",
  "version": 1,
  "event_id": "uuid",
  "occurred_at": 0,
  "kind": "catch",
  "payload": {}
}
```

Broadcast event kinds are `angler_joined`, `angler_left`, `angler_moved`, `angler_activity`, `angler_redeployed`, `appearance_changed`, `bait_changed`, `bait_unlocked`, `boat_unlocked`, `boat_selected`, `weather_changed`, `game_power_changed`, `angler_inactive`, `angler_returned`, `angler_gps`, `steve_caught`, `mk1220_caught`, `mk1220_launched`, `no_catch`, `catch`, `junk`, `treasure`, `gun_cache`, `boat_sunk`, and `steve_attack`.

## Commands

`!fish` is the only root command. Moderator/broadcaster commands `!fish on` and `!fish off` are the persistent global power switch. Power-off empties the lake and clears all active opt-ins; reopening does not automatically redeploy anyone. `!fish join` is rejected while closed. There is no timed outing expiry. Enrolled anglers remain until they stop, fishing is powered off, or Twitch reports PART; Twitch JOIN or chat activity returns an enrolled away angler. Legacy deployment timestamps do not expire outings. Viewer commands are `join`, `stop`, `move`, `bait [number/species]`, `boat [number/name]`, `GPS`, `status`, `boatcolor`, `shirt`, `sink`, `1220`, `stats`, `records`, `record`, and `diamonds`. `!fish records` shows lake records; `!fish records @user` or `!fish @user records` shows that player's biggest catch for every species they have caught. `!fish diamonds` shows the three anglers with the most Diamond catches. Species names accept aliases such as `bass`, `northern`, `eye`, `sunny`, `trout`, `catfish`, and `sturgeon`.

Every new outing has 15 minutes of persistent Steve immunity. After immunity, Steve has a configured 0.05% chance per due angler action and causes a configured 2–4 minute repair cooldown. Steve cannot strike either of his two most recent targets. After strikes on A, B, and C, the next target may be A or anybody other than B and C. This rolling target history persists across bot restarts and resets when the lake is powered off.
Using `!fish join` during a Steve or player-sink repair cannot bypass or reset the cooldown; it reports the reason and remaining automatic-redeployment time. Personal overall stats include the persistent number of Steve strikes suffered.

Steve can also be caught as an approximately 1-in-1,500 successful-catch event. It awards 1,000 Fishing Points and 100 lifetime Gold, increments the angler's Steve-catch stat, and prevents Steve attacks lake-wide for one hour. The Mk. 1220 rocket is an approximately 1-in-2,000 successful-catch inventory item. `!fish 1220` consumes one while the angler's boat is active, triggers the explosion effect, and awards five uniformly random species catches through the normal weight, medal, personal-best, lake-record, points, and bait-unlock rules.
Player-caused `!fish sink` attacks use a separate configured two-minute hull-repair cooldown.
AFK initial placement and both autonomous/manual movement use renderer-side waypoint routing around an expanded collision boundary for the central island. This changes presentation coordinates only; the backend remains authoritative for the movement event.

Chat announces Diamond catches, personal bests, lake records, bait/boat unlocks, Steve attacks, and Mk. 1220 summaries. Routine catches and treasure do not generate chat alerts from the Fishing cog. The AFK page also presents these as large banners.

## OBS and local operation

Start MeanGeneBot normally. Its overlay server defaults to port 8080.

- Compact normal-stream source: `http://127.0.0.1:8080/fishing`, browser size 1920 x 1080. The canvas is transparent except for a 14px grounding ripple beneath the hulls. Weather is represented by a small icon rather than text.
- Full-screen AFK source: `http://127.0.0.1:8080/fishing-afk`, browser size 1920 x 1080.

Do not enable OBS's “Shutdown source when not visible” expecting it to control the game; visibility is presentation-only. Scene changes cannot reset or advance the simulation.

Run the focused tests with:

```powershell
python -m unittest tests.test_fishing_service -v
```

The tuning tables for species, bait, boats, and weather live in `bot/fishing/config.py`.

Fishing Points and lifetime Gold are separate. Fish award configured base points multiplied by medal, plus PB and lake-record bonuses. Gold is lifetime progression, never a purchase balance; rewards never deduct gold. Tables below are authoritative for this expansion. Unlocks emit a backend event on a reward threshold crossing, including the highest eligible boat when multiple thresholds are crossed. Startup reconciliation is silent and monotonic.

The AFK renderer adds presentation-only ambient life: ducks, swimming fish silhouettes, shoreline trees, docks, islands, reeds, a boathouse, clouds, wind streaks, rain, sun, moon, and stars. These visuals consume authoritative weather snapshots but never affect game state or catch rolls.
Night changes only the AFK sky palette; the lake, shoreline, boats, structures, and ambient activity retain normal brightness.

Every normal MeanGeneBot ticker pass includes one randomly selected species lake record and one randomly selected angler summary. The AFK renderer also displays the global fishing power state and shows `Type !fish join to launch your boat` while fishing is on.
The AFK weather panel is hidden while fishing is off. While active, it lists every species whose configured catch weight is improved by the current condition.

Medals use a separate data-driven rarity roll rather than uniform weight across a species' full range: Bronze 80%, Silver 17%, Gold 2.8%, and Diamond 0.2% (about 1 in 500 successful fish catches). A species-valid weight is generated inside the selected medal range afterward.


## Fish, bait and points configuration

All values live in `bot/fishing/config.py`. Bait numbers are the stable one-based list positions; original entries 1-9 are unchanged. Off-target catches may include locked species; bait unlocks control targeting, not eligibility to catch a species. Selecting bait does not spend points. Species matching trims and case-folds input and uses the aliases below.

Weights are pounds. S/G/D are inclusive Silver, Gold and Diamond thresholds. Below S is Bronze. The existing medal roll remains Bronze 80%, Silver 17%, Gold 2.8%, Diamond 0.2%, followed by the legacy one-decimal rounded weight. Fractional thresholds can round outside the rolled band (for example, 1.15 lb rounds to 1.1 lb while retaining Gold). Ordinary catches and boats 1-4 retain that rolled medal. A configured weight modifier, currently Bass Boat, modifies the resulting weight and only then reclassifies from thresholds.

| Tier | Species / ID | Aliases | Min-max lb | S / G / D lb | Base points | Bait / ID | Unlock points |
|---|---|---|---|---|---|---|---|
| 1 | Bluegill / `bluegill` | bluegill, sunny | 0.2-2.1 | 0.75 / 1.15 / 1.55 | 10 | Worms / `worms` | 0 |
| 2 | Crappie / `crappie` | crappie | 0.4-3 | 1 / 1.55 / 2.1 | 14 | Minnows / `minnow` | 3,000 |
| 3 | Rainbow Trout / `trout` | trout, rainbow, rainbow trout | 0.5-8 | 2 / 3.5 / 5.5 | 19 | Inline Spinner / `spinner` | 7,000 |
| 4 | Largemouth Bass / `bass` | bass, largemouth, largemouth bass | 0.7-10 | 2.5 / 4.5 / 6.5 | 22 | Soft Plastic / `soft_plastic` | 15,000 |
| 5 | Channel Catfish / `catfish` | catfish, cat, channel catfish | 1-20 | 4 / 8 / 13 | 28 | Stink Bait / `stink_bait` | 25,000 |
| 6 | Walleye / `walleye` | walleye, eye | 0.8-14 | 3 / 6 / 9 | 30 | Jig + Minnow / `jig_minnow` | 40,000 |
| 7 | Northern Pike / `pike` | pike, northern, northern pike | 1.5-25 | 5 / 10 / 16 | 38 | Spoon / `spoon` | 60,000 |
| 8 | Muskie / `muskie` | muskie, musky | 8-45 | 18 / 28 / 36 | 60 | Bucktail / `bucktail` | 85,000 |
| 9 | Lake Sturgeon / `sturgeon` | sturgeon, lake sturgeon | 10-120 | 35 / 60 / 90 | 85 | Sturgeon Rig / `sturgeon_rig` | 120,000 |
| 10 | Yellow Perch / `perch` | perch, yellow perch | 0.2-3.5 | 0.8 / 1.5 / 2.3 | 100 | Perch Grub / `perch_grub` | 165,000 |
| 11 | Eelpout / `eelpout` | eelpout, burbot | 1-20 | 5 / 9 / 14 | 115 | Burbot Rig / `burbot_rig` | 220,000 |
| 12 | Common Carp / `carp` | carp, common carp | 2-60 | 12 / 25 / 40 | 130 | Sweetcorn Rig / `corn_rig` | 290,000 |
| 13 | Paddlefish / `paddlefish` | paddlefish, spoonbill | 5-140 | 35 / 65 / 100 | 150 | Plankton Rig / `plankton_rig` | 375,000 |
| 14 | Alligator Gar / `gar` | gar, alligator gar | 5-250 | 50 / 100 / 175 | 175 | Gar Cutbait Rig / `gar_rig` | 480,000 |

New weight ranges are gameplay ranges for freshwater catches, not biological maxima. Plankton Rig is a game abstraction for filter-feeding Paddlefish. The five added point values and widening unlock intervals continue progression above Sturgeon's 120,000 points without changing prior tiers.

Medal point multipliers remain Bronze 1, Silver 1.5, Gold 2.5, Diamond 5, rounded with Python `round`. PB adds 25 points and a lake record adds 100; both can apply. Existing records and aggregate statistics are retained.

## Weather and probability composition

Every 90 seconds the simulation chooses uniformly from the five weather conditions (the same condition can repeat). Weather multiplies bite probability and the species selection weights, not fish weight. The complete species-weight multipliers are:

| Species | Sunny | Cloudy | Windy | Rainy | Night |
|---|---|---|---|---|---|
| Bluegill | 1.1 | 1.05 | 0.92 | 0.86 | 0.22 |
| Crappie | 0.88 | 1.18 | 1.02 | 1.12 | 1.28 |
| Rainbow Trout | 1.18 | 1.1 | 1.16 | 1.24 | 0.62 |
| Largemouth Bass | 1 | 1.12 | 1.12 | 1.1 | 0.88 |
| Channel Catfish | 0.78 | 1.15 | 0.94 | 1.42 | 1.55 |
| Walleye | 0.72 | 1.28 | 1.25 | 1.3 | 1.58 |
| Northern Pike | 1 | 1.08 | 1.18 | 1.1 | 0.92 |
| Muskie | 0.78 | 1.3 | 1.38 | 1.42 | 1.2 |
| Lake Sturgeon | 0.82 | 1.18 | 1.12 | 1.3 | 1.38 |
| Yellow Perch | 1.1 | 1.15 | 1.05 | 0.95 | 0.55 |
| Eelpout | 0.65 | 1.1 | 1.05 | 1.2 | 1.5 |
| Common Carp | 1.15 | 1.1 | 0.95 | 1.2 | 1.1 |
| Paddlefish | 0.9 | 1.15 | 1.1 | 1.25 | 0.95 |
| Alligator Gar | 1.2 | 1.05 | 0.9 | 1.1 | 1.25 |

Weather bite multipliers: sunny 0.96, cloudy 1.08, windy 1.1, rainy 1.08, night 0.94.

Before weather, ordinary fish retain the original total weight of **98.4** out of 100. Target species gets 97% of that budget (95.448); all other ordinary species equally share 3% (2.952 combined). This composition is independent of species count. A one-species configuration assigns the entire ordinary budget to that species; empty/missing targets raise ValueError.

After this neutral split, each species weight is multiplied by its weather entry. The existing weighted-choice normalization remains: weather may change the ordinary/special proportion, but adding species does not subtract from junk or increase special weights. Fixed special weights are treasure 1, gun cache 1/3, Steve 1/15, Mk. 1220 .05, and junk .15. All sum with neutral ordinary fish to 100. These are weights; after weather they are not unconditional percentages. Boat treasure abilities multiply chest gold only, never chest probability or Steve gold. Junk items and cache/rocket/Steve behavior remain unchanged.

## Boats and selection

| Tier | Boat | Lifetime gold | Bite bonus | Ability |
|---|---|---|---|---|
| 1 | Wooden Raft | 0 | +0 | None |
| 2 | Skiff | 150 | +0.03 | None |
| 3 | Party Barge Pontoon | 500 | +0.06 | None |
| 4 | Yacht | 1,250 | +0.08 | 12% chance of one bonus successful-catch roll |
| 5 | Bass Boat | 2,000 | +0.08 | Resulting ordinary fish weight x1.03, capped at species maximum; medal recomputed |
| 6 | Cabin Cruiser | 3,250 | +0.08 | Additional +.04 bite probability in windy, rainy or night weather |
| 7 | Fishing Trawler | 5,000 | +0.08 | Chest gold x1.25, rounded |
| 8 | Sportfisher | 7,500 | +0.08 | 20% chance of one bonus successful-catch roll |
| 9 | Mega Yacht | 10,000 | +0.08 | 16% chance of one bonus successful-catch roll; chest gold x1.10, rounded |

Bite probability remains `min(.86, .62 * weather_bite + selected_boat.catch_bonus + selected_boat.weather_bonus)`. The .86 cap is never raised. New hulls retain Yacht's .08 baseline; their roles are alternatives, not cumulative flat upgrades. Bass has no extra line; Cabin has no weight bonus; Trawler has no extra line. Sportfisher favors volume, while Mega Yacht uses a smaller line chance plus a modest chest benefit. Each bonus line is a single successful-catch roll after the primary bite succeeds, can produce ordinary/special/junk outcomes, and cannot trigger another line. Yacht's 12% mechanic is preserved. Mk. 1220 still awards exactly five ordinary fish through the shared award path (including selected Bass weight), without bonus lines.

`boat_tier` remains the highest unlocked tier. Players retain all contiguous tiers 1 through that value. `selected_boat_tier` controls mechanics and appearance. `!fish boat 3`, `!fish boat Party Barge Pontoon`, and `!fish boat pontoon` select an unlocked hull. Matching is case-insensitive, exact full names first, then contiguous whole-word name phrases; empty, ambiguous, generic `boat`, invalid numbers and locked selections are rejected. Exact `Yacht` selects tier 4, not Mega Yacht. No selection spends gold.

`!fish boat` reports selected boat, highest boat, lifetime gold, the available numeric range, selection syntax and next threshold, without listing nine long names. Unlocks keep an existing valid selection: choose the newly unlocked boat explicitly. Snapshot/event version 1 and the hybrid transport remain intact. Snapshots add `selected_boat_tier` and `sheriff_cosmetic`; `boat_selected` carries the same state and is followed by a snapshot. Unlock events retain `boat_tier` and add selected state. Old snapshots without selection render their `boat_tier`.

## Migration, validation and Sheriff cosmetic

The additive SQLite migration adds nullable `selected_boat_tier` to existing anglers. After existing one-time migrations, startup reconciles the highest eligible boat with the saved high-water mark using max; no previously unlocked tier is reduced. Missing, non-integer, below-1 or locked selections default to the highest configured available tier. Historical integer high-water marks above the configured table remain stored; table lookups clamp to available hulls and valid earlier selections persist. New anglers default to Raft through the same reconciliation. Valid earlier selections persist across restart, unlocks and reconciliation. Species records, bait, colors, stats and points remain intact. The historical currency-split migration still moves legacy fish currency to points and clears legacy gold only when its existing marker is absent; it now preserves both the existing point maximum and unlocked boat. The historical one-time gold grant likewise cannot reduce boat tiers. This expansion does not repeat either marked migration.

Configuration validation runs before opening the database and at configuration import. Source species/alias pairs retain duplicate keys for validation rather than silently losing them in dictionaries. Default validation and probability helpers resolve the current tables when called. Validation covers unique IDs and normalized aliases, nonblank names/labels, integer bait numbers and boat tiers (including rejection of booleans), matching tier relationships, positive weight ranges, ordered valid medal thresholds, increasing point/bait/boat progression and complete positive weather maps. Malformed entries raise a configuration ValueError before database access. The validator accepts further complete species/bait tiers without a hardcoded count. Selected-state validation is explicit; invalid persisted selections safely default.

The renderer uses dynamic selected-tier classes and DOM/CSS hull art for all nine boats. DeputyDawg777's Sheriff label and flashing lightbar work on every selected hull; the original Sheriff Yacht CSS is preserved. Mechanics never inspect Sheriff status.

The cog already sends server-derived Twitch author ID when available, with a username fallback. No verified Deputy Twitch ID is available in repository configuration. `SHERIFF_PLATFORM_IDS` is therefore empty: server-side cosmetic detection preserves the existing case-insensitive display-name fallback. If a verified ID set is configured later, it takes precedence and disables name fallback. The renderer honors the server cosmetic flag, with name compatibility only for older snapshots missing the flag. Neither the flag nor name fallback grants authorization or privileges. Future stable ID enrollment and any privileged impound authorization need separately verified identity and Dar's approval; no impound, tournament or tow behavior is added here.

Offline expansion verification: `python -m unittest tests.test_fishing_service tests.test_fishing_expansion -v` and `node tests/fishing_renderer.cjs`. Tests use disposable databases only.
