"""Tunable fishing game data. No renderer-specific values belong here."""

SPECIES_ENTRIES = [
    ("bluegill", {"name": "Bluegill", "min": .2, "max": 2.1, "tiers": (.75, 1.15, 1.55), "points": 10}),
    ("crappie", {"name": "Crappie", "min": .4, "max": 3.0, "tiers": (1.0, 1.55, 2.1), "points": 14}),
    ("trout", {"name": "Rainbow Trout", "min": .5, "max": 8.0, "tiers": (2.0, 3.5, 5.5), "points": 19}),
    ("bass", {"name": "Largemouth Bass", "min": .7, "max": 10.0, "tiers": (2.5, 4.5, 6.5), "points": 22}),
    ("catfish", {"name": "Channel Catfish", "min": 1.0, "max": 20.0, "tiers": (4.0, 8.0, 13.0), "points": 28}),
    ("walleye", {"name": "Walleye", "min": .8, "max": 14.0, "tiers": (3.0, 6.0, 9.0), "points": 30}),
    ("pike", {"name": "Northern Pike", "min": 1.5, "max": 25.0, "tiers": (5.0, 10.0, 16.0), "points": 38}),
    ("muskie", {"name": "Muskie", "min": 8.0, "max": 45.0, "tiers": (18.0, 28.0, 36.0), "points": 60}),
    ("sturgeon", {"name": "Lake Sturgeon", "min": 10.0, "max": 120.0, "tiers": (35.0, 60.0, 90.0), "points": 85}),
    ("perch", {"name": "Yellow Perch", "min": 0.2, "max": 3.5, "tiers": (0.8, 1.5, 2.3), "points": 100}),
    ("eelpout", {"name": "Eelpout", "min": 1.0, "max": 20.0, "tiers": (5.0, 9.0, 14.0), "points": 115}),
    ("carp", {"name": "Common Carp", "min": 2.0, "max": 60.0, "tiers": (12.0, 25.0, 40.0), "points": 130}),
    ("paddlefish", {"name": "Paddlefish", "min": 5.0, "max": 140.0, "tiers": (35.0, 65.0, 100.0), "points": 150}),
    ("gar", {"name": "Alligator Gar", "min": 5.0, "max": 250.0, "tiers": (50.0, 100.0, 175.0), "points": 175}),
]

SPECIES_ALIAS_ENTRIES = [
    ("bluegill", "bluegill"), ("sunny", "bluegill"), ("crappie", "crappie"),
    ("trout", "trout"), ("rainbow", "trout"), ("rainbow trout", "trout"),
    ("bass", "bass"), ("largemouth", "bass"), ("largemouth bass", "bass"),
    ("catfish", "catfish"), ("cat", "catfish"), ("channel catfish", "catfish"),
    ("walleye", "walleye"), ("eye", "walleye"), ("pike", "pike"),
    ("northern", "pike"), ("northern pike", "pike"), ("muskie", "muskie"), ("musky", "muskie"),
    ("sturgeon", "sturgeon"), ("lake sturgeon", "sturgeon"),
    ("perch", "perch"),
    ("yellow perch", "perch"),
    ("eelpout", "eelpout"),
    ("burbot", "eelpout"),
    ("carp", "carp"),
    ("common carp", "carp"),
    ("paddlefish", "paddlefish"),
    ("spoonbill", "paddlefish"),
    ("gar", "gar"),
    ("alligator gar", "gar"),
]

SPECIES = dict(SPECIES_ENTRIES)
SPECIES_ALIASES = dict(SPECIES_ALIAS_ENTRIES)

BAITS = [
    {"id": "worms", "label": "Worms", "target": "bluegill", "unlock": 0},
    {"id": "minnow", "label": "Minnows", "target": "crappie", "unlock": 3000},
    {"id": "spinner", "label": "Inline Spinner", "target": "trout", "unlock": 7000},
    {"id": "soft_plastic", "label": "Soft Plastic", "target": "bass", "unlock": 15000},
    {"id": "stink_bait", "label": "Stink Bait", "target": "catfish", "unlock": 25000},
    {"id": "jig_minnow", "label": "Jig + Minnow", "target": "walleye", "unlock": 40000},
    {"id": "spoon", "label": "Spoon", "target": "pike", "unlock": 60000},
    {"id": "bucktail", "label": "Bucktail", "target": "muskie", "unlock": 85000},
    {"id": "sturgeon_rig", "label": "Sturgeon Rig", "target": "sturgeon", "unlock": 120000},

    {"id": "perch_grub", "label": "Perch Grub", "target": "perch", "unlock": 165000},
    {"id": "burbot_rig", "label": "Burbot Rig", "target": "eelpout", "unlock": 220000},
    {"id": "corn_rig", "label": "Sweetcorn Rig", "target": "carp", "unlock": 290000},
    {"id": "plankton_rig", "label": "Plankton Rig", "target": "paddlefish", "unlock": 375000},
    {"id": "gar_rig", "label": "Gar Cutbait Rig", "target": "gar", "unlock": 480000},
]

BOATS = [
    {"tier": 1, "name": "Wooden Raft", "unlock": 0, "catch_bonus": 0.0},
    {"tier": 2, "name": "Skiff", "unlock": 150, "catch_bonus": .03},
    {"tier": 3, "name": "Party Barge Pontoon", "unlock": 500, "catch_bonus": .06},
    {"tier": 4, "name": "Yacht", "unlock": 1250, "catch_bonus": .08, "second_line_chance": .12},
    {"tier": 5, "name": "Bass Boat", "unlock": 2000, "catch_bonus": 0.08, "weight_multiplier": 1.03},
    {"tier": 6, "name": "Cabin Cruiser", "unlock": 3250, "catch_bonus": 0.08, "weather_bonus": {"windy": 0.04, "rainy": 0.04, "night": 0.04}},
    {"tier": 7, "name": "Fishing Trawler", "unlock": 5000, "catch_bonus": 0.08, "treasure_gold_multiplier": 1.25},
    {"tier": 8, "name": "Sportfisher", "unlock": 7500, "catch_bonus": 0.08, "second_line_chance": 0.2},
    {"tier": 9, "name": "Mega Yacht", "unlock": 10000, "catch_bonus": 0.08, "second_line_chance": 0.16, "treasure_gold_multiplier": 1.1},
]

MEDAL_MULTIPLIERS = {"bronze": 1.0, "silver": 1.5, "gold": 2.5, "diamond": 5.0}
PERSONAL_BEST_BONUS = 25
LAKE_RECORD_BONUS = 100

# Preserve the original nine-species ordinary budget independently of species count.
ORDINARY_WEIGHT = 98.4
TARGET_SHARE = .97
BITE_CAP = .86

def neutral_fish_weights(target, species=None):
    species = SPECIES if species is None else species
    if not species or target not in species:
        raise ValueError("Fishing targeting requires a configured target species")
    if len(species) == 1:
        return {target: ORDINARY_WEIGHT}
    return {sid: ORDINARY_WEIGHT * (TARGET_SHARE if sid == target else
            (1 - TARGET_SHARE) / (len(species) - 1)) for sid in species}

BAIT_CATCH_WEIGHTS = {b["id"]: neutral_fish_weights(b["target"]) for b in BAITS}

TREASURE_CHANCE = 1 / 100
GUN_CACHE_CHANCE = 1 / 300
STEVE_CATCH_CHANCE = 1 / 1500
STEVE_CATCH_POINTS = 1000
STEVE_CATCH_GOLD = 100
STEVE_SAFE_SECONDS = 60 * 60
MK1220_CATCH_CHANCE = 1 / 2000
CHEST_TIERS = (
    {"id": "common", "chance": .70, "gold_min": 8, "gold_max": 18},
    {"id": "good", "chance": .23, "gold_min": 20, "gold_max": 35},
    {"id": "rare", "chance": .06, "gold_min": 40, "gold_max": 65},
    {"id": "jackpot", "chance": .01, "gold_min": 100, "gold_max": 150},
)
JUNK_CATCHES = ("Old Boot", "Shopping Cart", "1998 Ford Taurus Hubcap")

STEVE_JOIN_IMMUNITY_SECONDS = 15 * 60
STEVE_ATTACK_CHANCE = 0.0005
STEVE_REPAIR_MIN_SECONDS = 2 * 60
STEVE_REPAIR_MAX_SECONDS = 4 * 60
PLAYER_SINK_REPAIR_SECONDS = 2 * 60

WEATHER = {
    "sunny": {"bite": .96, "species": {"bluegill": 1.10, "crappie": .88, "trout": 1.18, "bass": 1, "catfish": .78, "walleye": .72, "pike": 1, "muskie": .78, "sturgeon": .82}},
    "cloudy": {"bite": 1.08, "species": {"bluegill": 1.05, "crappie": 1.18, "trout": 1.10, "bass": 1.12, "catfish": 1.15, "walleye": 1.28, "pike": 1.08, "muskie": 1.30, "sturgeon": 1.18}},
    "windy": {"bite": 1.10, "species": {"bluegill": .92, "crappie": 1.02, "trout": 1.16, "bass": 1.12, "catfish": .94, "walleye": 1.25, "pike": 1.18, "muskie": 1.38, "sturgeon": 1.12}},
    "rainy": {"bite": 1.08, "species": {"bluegill": .86, "crappie": 1.12, "trout": 1.24, "bass": 1.10, "catfish": 1.42, "walleye": 1.30, "pike": 1.10, "muskie": 1.42, "sturgeon": 1.30}},
    "night": {"bite": .94, "species": {"bluegill": .22, "crappie": 1.28, "trout": .62, "bass": .88, "catfish": 1.55, "walleye": 1.58, "pike": .92, "muskie": 1.20, "sturgeon": 1.38}},
}

PALETTE = ("#d46b32", "#3b82f6", "#22c55e", "#a855f7", "#ef4444", "#eab308", "#06b6d4", "#f97316", "#ec4899", "#64748b")

# Medal rarity is rolled independently from species. Weight is then generated
# inside that species' medal range. Diamond is intentionally about 1 in 500
# successful fish catches, before any future special-event modifiers.
TIER_CHANCES = (
    ("diamond", 0.002),
    ("gold", 0.028),
    ("silver", 0.170),
    ("bronze", 0.800),
)

# New species columns in sunny/cloudy/windy/rainy/night order.
NEW_WEATHER = {
    "perch": (1.10, 1.15, 1.05, .95, .55),
    "eelpout": (.65, 1.10, 1.05, 1.20, 1.50),
    "carp": (1.15, 1.10, .95, 1.20, 1.10),
    "paddlefish": (.90, 1.15, 1.10, 1.25, .95),
    "gar": (1.20, 1.05, .90, 1.10, 1.25),
}
for _sid, _values in NEW_WEATHER.items():
    for _condition, _multiplier in zip(WEATHER.values(), _values):
        _condition["species"][_sid] = _multiplier

# Cosmetic only; no verified Deputy platform ID is configured or inferred.
SHERIFF_PLATFORM_IDS = frozenset()
SHERIFF_COSMETIC_NAME = "deputydawg777"


def validate_selected_boat(selected, highest):
    if type(selected) is not int or type(highest) is not int or not 1 <= selected <= highest <= len(BOATS):
        raise ValueError("Fishing selected boat must be an unlocked tier")


def validate_config(species_entries=None, aliases=None, baits=None, boats=None, weather=None):
    """Validate current tables (or an explicit candidate) before storage is opened."""
    try:
        _validate_config(
            SPECIES_ENTRIES if species_entries is None else species_entries,
            SPECIES_ALIAS_ENTRIES if aliases is None else aliases,
            BAITS if baits is None else baits,
            BOATS if boats is None else boats,
            WEATHER if weather is None else weather,
        )
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        if isinstance(exc, ValueError) and str(exc).startswith("Fishing configuration:"):
            raise
        raise ValueError("Fishing configuration: malformed entry") from exc


def _validate_config(species_entries, aliases, baits, boats, weather):
    import math
    def require(ok, message):
        if not ok:
            raise ValueError("Fishing configuration: " + message)
    def number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    ids = [sid for sid, _ in species_entries]
    require(bool(ids) and len(ids) == len(set(ids)), "duplicate or missing species IDs")
    require(all(isinstance(sid, str) and sid == sid.strip().casefold() and sid for sid in ids), "invalid species ID")
    normalized = [alias.strip().casefold() for alias, _ in aliases]
    require(all(normalized) and len(normalized) == len(set(normalized)), "duplicate species aliases")
    require(all(sid in ids for _, sid in aliases), "unknown species alias target")
    alias_map = dict(zip(normalized, (sid for _, sid in aliases)))
    for sid, cfg in species_entries:
        require(isinstance(cfg["name"], str) and bool(cfg["name"].strip()), "invalid species name")
        require(alias_map.get(sid) == sid and alias_map.get(cfg["name"].casefold()) == sid, "missing species ID/name alias")
        lo, hi, tiers = cfg["min"], cfg["max"], cfg["tiers"]
        require(number(lo) and number(hi) and 0 < lo < hi, "invalid weight range")
        require(len(tiers) == 3 and all(number(t) and lo < t < hi for t in tiers), "medal threshold outside weight range")
        require(all(b - a >= .1 - 1e-9 for a, b in zip((lo, *tiers), (*tiers, hi))), "invalid medal threshold ordering")
    points = [cfg["points"] for _, cfg in species_entries]
    require(all(number(p) and p > 0 for p in points) and all(a < b for a,b in zip(points,points[1:])), "invalid point progression ordering")
    require(len({b["id"] for b in baits}) == len(baits), "duplicate bait IDs")
    require(all(isinstance(b["id"], str) and b["id"] and b["id"] == b["id"].strip().casefold() for b in baits), "invalid bait ID")
    require(all(isinstance(b["label"], str) and bool(b["label"].strip()) for b in baits), "invalid bait label")
    numbers = [b.get("number", i) for i,b in enumerate(baits,1)]
    require(all(type(n) is int for n in numbers) and numbers == list(range(1,len(baits)+1)), "duplicate or invalid bait numbers")
    require([b["target"] for b in baits] == ids, "missing or invalid matching bait/species tier")
    for entries, label in ((baits,"bait progression"),(boats,"boat threshold")):
        values = [b["unlock"] for b in entries]
        require(bool(values) and values[0] == 0 and all(type(v) is int and v >= 0 for v in values) and all(a < b for a,b in zip(values,values[1:])), "invalid " + label + " ordering")
    require(all(type(b["tier"]) is int for b in boats) and [b["tier"] for b in boats] == list(range(1,len(boats)+1)), "invalid boat tier ordering")
    require(all(isinstance(b["name"], str) and bool(b["name"].strip()) for b in boats), "invalid boat name")
    require(len({b["name"].strip().casefold() for b in boats}) == len(boats), "duplicate boat names")
    for boat in boats:
        for key in ("catch_bonus", "second_line_chance"):
            value = boat[key] if key == "catch_bonus" else boat.get(key, 0)
            require(number(value) and 0 <= value <= 1, "invalid boat " + key)
        for key in ("weight_multiplier", "treasure_gold_multiplier"):
            value = boat.get(key, 1)
            require(number(value) and value >= 1, "invalid boat " + key)
        bonuses = boat.get("weather_bonus", {})
        require(set(bonuses) <= set(weather) and all(number(v) and 0 <= v <= 1 for v in bonuses.values()), "invalid boat weather bonus")
    require(set(weather) == {"sunny","cloudy","windy","rainy","night"}, "missing or unknown weather entries")
    for condition in weather.values():
        require(set(condition["species"]) == set(ids), "incomplete weather species map or unknown species")
        require(all(number(v) and v > 0 for v in (condition["bite"], *condition["species"].values())), "invalid weather multiplier")


def catch_composition(target, weather=None, species=None):
    weights = neutral_fish_weights(target, species)
    if weather is not None:
        weights = {sid: value * weather["species"][sid] for sid,value in weights.items()}
    specials = {"__treasure__": TREASURE_CHANCE * 100, "__cache__": GUN_CACHE_CHANCE * 100,
                "__steve__": STEVE_CATCH_CHANCE * 100, "__mk1220__": MK1220_CATCH_CHANCE * 100}
    return {**weights, **specials, "__junk__": 100 - ORDINARY_WEIGHT - sum(specials.values())}

validate_config()
