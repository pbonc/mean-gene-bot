"""Frozen verbatim methods from af5304386b6244212a814ccb233ce4447075630a service.
Only instantiated with explicit disposable paths by reviewer tests.
"""
from bot.fishing.service import FishingService
from bot.fishing.config import (BAITS, SPECIES, TIER_CHANCES, MEDAL_MULTIPLIERS,
                                PERSONAL_BEST_BONUS, LAKE_RECORD_BONUS)
import time


class LegacyFishingService(FishingService):
    def _award_species_catch(self, db, angler, species, second_line=False, bait=None, special=None):
        bait = bait or next((b for b in BAITS if b["id"] == angler["active_bait"]), BAITS[0])
        common = {"user_id": angler["user_id"], "display_name": angler["display_name"], "second_line": second_line}
        cfg = SPECIES[species]
        tier, weight = self._roll_tier_and_weight(cfg)
        stats = db.execute("SELECT personal_best FROM species_stats WHERE user_id=? AND species=?", (angler["user_id"], species)).fetchone()
        personal_best = not stats or stats["personal_best"] is None or weight > stats["personal_best"]
        db.execute(f"""INSERT INTO species_stats(user_id,species,catches,{tier},personal_best) VALUES(?,?,1,1,?)
          ON CONFLICT(user_id,species) DO UPDATE SET catches=catches+1,{tier}={tier}+1,personal_best=max(COALESCE(personal_best,0),excluded.personal_best)""", (angler["user_id"], species, weight))
        record = db.execute("SELECT weight FROM lake_records WHERE species=?", (species,)).fetchone()
        lake_record = not record or weight > record["weight"]
        if lake_record:
            db.execute("INSERT OR REPLACE INTO lake_records VALUES(?,?,?,?,?)", (species, angler["user_id"], angler["display_name"], weight, time.time()))
        points = round(cfg["points"] * MEDAL_MULTIPLIERS[tier])
        if personal_best:
            points += PERSONAL_BEST_BONUS
        if lake_record:
            points += LAKE_RECORD_BONUS
        old_points = angler["fishing_points"]
        new_points = old_points + points
        target_bait = next(b for b in BAITS if b["target"] == species)
        accidental_locked = old_points < target_bait["unlock"]
        db.execute("UPDATE anglers SET fishing_points=?,total_catches=total_catches+1,total_weight=total_weight+? WHERE user_id=?", (new_points, weight, angler["user_id"]))
        events = [self._event("catch", **common, species=species, species_name=cfg["name"], weight=weight, tier=tier, points=points, total_points=new_points, personal_best=personal_best, lake_record=lake_record, bait=bait["id"], bait_label=bait["label"], accidental_locked=accidental_locked, special=special)]
        for unlocked in BAITS:
            if old_points < unlocked["unlock"] <= new_points:
                events.append(self._event("bait_unlocked", **common, bait=unlocked["id"], bait_label=unlocked["label"], species=unlocked["target"], species_name=SPECIES[unlocked["target"]]["name"], threshold=unlocked["unlock"]))
        return events

    def _roll_tier_and_weight(self, species):
        roll = self.rng.random()
        cumulative = 0.0
        tier = "bronze"
        for candidate, chance in TIER_CHANCES:
            cumulative += chance
            if roll < cumulative:
                tier = candidate
                break
        silver, gold, diamond = species["tiers"]
        ranges = {
            "bronze": (species["min"], silver - 0.1),
            "silver": (silver, gold - 0.1),
            "gold": (gold, diamond - 0.1),
            "diamond": (diamond, species["max"]),
        }
        low, high = ranges[tier]
        return tier, round(self.rng.uniform(low, max(low, high)), 1)
