"""Offline expansion contracts; every database is disposable."""
import asyncio
import copy
import json
import math
import random
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from bot.fishing import config as c
from bot.fishing.service import FishingService
from tests.fishing_legacy_methods import LegacyFishingService


class ConfigurationTests(unittest.TestCase):
    def test_missing_required_bonus_and_malformed_pairs_fail_before_storage(self):
        boats = copy.deepcopy(c.BOATS)
        del boats[0]["catch_bonus"]
        for table, value in (("BOATS", boats), ("SPECIES_ENTRIES", [("only",)]),
                             ("SPECIES_ALIAS_ENTRIES", [("alias", "bass", "extra")])):
            with self.subTest(table=table), patch.object(c, table, value), patch.object(FishingService, "_connect") as connect:
                with self.assertRaisesRegex(ValueError, "Fishing configuration:"):
                    FishingService("unused.db")
                connect.assert_not_called()

    def test_normalized_probability_budget_with_explicit_tolerances(self):
        for count in (1, 2, 9, 14, 100):
            species = {str(i): {} for i in range(count)}
            weights = c.catch_composition("0", species=species)
            self.assertAlmostEqual(math.fsum(weights.values()), 100, delta=1e-12)
            self.assertAlmostEqual(weights["0"], 98.4 if count == 1 else 95.448, delta=1e-12)
        for bait in c.BAITS:
            for weather in c.WEATHER.values():
                weights = c.catch_composition(bait["target"], weather)
                ordinary = {sid: (95.448 if sid == bait["target"] else 2.952/13) * weather["species"][sid] for sid in c.SPECIES}
                denominator = math.fsum(ordinary.values()) + 1.6
                probabilities = {sid: weight/math.fsum(weights.values()) for sid, weight in weights.items()}
                self.assertAlmostEqual(math.fsum(probabilities.values()), 1, delta=1e-12)
                for sid, expected in ordinary.items():
                    self.assertAlmostEqual(probabilities[sid], expected/denominator, delta=1e-12)
                for sid, expected in {"__treasure__":1, "__cache__":1/3, "__steve__":1/15, "__mk1220__":.05, "__junk__":.15}.items():
                    self.assertAlmostEqual(probabilities[sid], expected/denominator, delta=1e-12)

    def test_original_values_are_exact(self):
        original = json.loads(Path("tests/fishing_original_config.json").read_text())
        canonical = lambda value: json.loads(json.dumps(value))
        self.assertEqual(canonical(dict(list(c.SPECIES.items())[:9])), original["SPECIES"])
        self.assertEqual(c.BAITS[:9], original["BAITS"])
        self.assertEqual(list(c.SPECIES_ALIASES.items())[:len(original["SPECIES_ALIASES"])], list(original["SPECIES_ALIASES"].items()))
        self.assertEqual(c.BOATS[:4], original["BOATS"])
        for weather, cfg in original["WEATHER"].items():
            self.assertEqual(c.WEATHER[weather]["bite"], cfg["bite"])
            self.assertEqual({sid:c.WEATHER[weather]["species"][sid] for sid in original["SPECIES"]}, cfg["species"])
        for key in ("TIER_CHANCES", "MEDAL_MULTIPLIERS", "PERSONAL_BEST_BONUS", "LAKE_RECORD_BONUS"):
            self.assertEqual(canonical(getattr(c,key)), original[key])

    def test_new_progression_and_aliases(self):
        self.assertEqual(list(c.SPECIES)[9:], ["perch","eelpout","carp","paddlefish","gar"])
        self.assertEqual([v["name"] for v in list(c.SPECIES.values())[9:]], ["Yellow Perch","Eelpout","Common Carp","Paddlefish","Alligator Gar"])
        self.assertEqual([b["unlock"] for b in c.BAITS[9:]], [165000,220000,290000,375000,480000])
        self.assertEqual([b["target"] for b in c.BAITS],list(c.SPECIES))
        self.assertEqual([b["id"] for b in c.BAITS[9:]], ["perch_grub","burbot_rig","corn_rig","plankton_rig","gar_rig"])
        for name,sid in c.SPECIES_ALIAS_ENTRIES:
            self.assertEqual(FishingService.species_id("  " + name.upper() + " "),sid)
        for condition in c.WEATHER.values():
            self.assertEqual(set(condition["species"]),set(c.SPECIES))
        c.validate_config()

    def test_invalid_configuration(self):
        def baseline():
            return copy.deepcopy(dict(species_entries=c.SPECIES_ENTRIES, aliases=c.SPECIES_ALIAS_ENTRIES,baits=c.BAITS,boats=c.BOATS,weather=c.WEATHER))
        mutations = [
            lambda x:x["species_entries"].append(x["species_entries"][0]),
            lambda x:x["aliases"].append((" BLUEGILL ","bass")),
            lambda x:x["aliases"].append(("new","missing")),
            lambda x:x["baits"][1].update(id="worms"),
            lambda x:x["baits"][1].update(number=1),
            lambda x:x["baits"][1].update(target="missing"),
            lambda x:x["baits"].pop(),
            lambda x:x["species_entries"][0][1].update(min=5),
            lambda x:x["species_entries"][0][1].update(tiers=(.75,1.15,5)),
            lambda x:x["species_entries"][0][1].update(tiers=(1.15,.75,1.55)),
            lambda x:x["species_entries"][0][1].update(points=1000),
            lambda x:x["weather"].pop("night"),
            lambda x:x["weather"]["sunny"]["species"].update(unknown=1),
            lambda x:x["weather"]["sunny"]["species"].pop("gar"),
            lambda x:x["baits"][1].update(unlock=0),
            lambda x:x["boats"][4].update(unlock=100),
            lambda x:x["boats"][4].update(tier=4),
            lambda x:x["species_entries"].clear(),
            lambda x:x["aliases"].pop(0),
            lambda x:x["aliases"].append((" ", "bass")),
            lambda x:x["species_entries"][0][1].update(tiers=(.75, 1.15)),
            lambda x:x["species_entries"][0][1].update(tiers=(.75, .8, 1.55)),
            lambda x:x["boats"][1].update(name=" wooden raft "),
            lambda x:x["boats"][0].update(unlock=1),
            lambda x:x["baits"][0].update(unlock=1),
            lambda x:x["weather"].update(snow=copy.deepcopy(x["weather"]["sunny"])),
            lambda x:x["boats"][5].update(weather_bonus={"snow": .04}),
            lambda x:x["boats"][5].update(weather_bonus={"night": 1.01}),
            lambda x:x["species_entries"].__setitem__(0, (" Bluegill ", x["species_entries"][0][1])),
            lambda x:x["species_entries"][0][1].update(min=0),
            lambda x:x["species_entries"][0][1].update(points=0),
            lambda x:x["species_entries"][0][1].update(tiers=(.2,1.15,1.55)),
            lambda x:x["species_entries"][0][1].update(tiers=(.75,1.15,2.1)),
            lambda x:x["species_entries"][0][1].update(tiers=(.75,float("nan"),1.55)),
            lambda x:x["weather"]["sunny"].update(bite=0),
            lambda x:x["weather"]["sunny"]["species"].update(gar=0),
            lambda x:x["boats"][4].update(weight_multiplier=.99),
            lambda x:x["boats"][4].update(treasure_gold_multiplier=.99),
            lambda x:x["baits"][1].update(unlock=3000.5),
            lambda x:x["boats"][1].update(unlock=150.5),
            lambda x:x["baits"][1].update(unlock=True),
            lambda x:x["boats"][1].update(unlock=True),
        ]
        for invalid in (-1, True, float("nan"), float("inf"), "1"):
            for field in ("min", "max", "points"):
                mutations.append(lambda x, field=field, invalid=invalid: x["species_entries"][0][1].update({field: invalid}))
            for field in ("catch_bonus", "second_line_chance", "weight_multiplier", "treasure_gold_multiplier"):
                mutations.append(lambda x, field=field, invalid=invalid: x["boats"][4].update({field: invalid}))
            mutations.append(lambda x, invalid=invalid: x["weather"]["sunny"].update(bite=invalid))
            mutations.append(lambda x, invalid=invalid: x["weather"]["sunny"]["species"].update(gar=invalid))
            mutations.append(lambda x, invalid=invalid: x["boats"][5].update(weather_bonus={"night": invalid}))
        for field in ("catch_bonus", "second_line_chance"):
            mutations.append(lambda x, field=field: x["boats"][4].update({field: 1.01}))
        for mutate in mutations:
            data=baseline(); mutate(data)
            with self.subTest(mutation=mutations.index(mutate)),self.assertRaisesRegex(ValueError,"Fishing configuration"):
                c.validate_config(**data)
        for selection in (None,0,10,"2",True,2.5):
            with self.assertRaises(ValueError):c.validate_selected_boat(selection,9)
        with self.assertRaises(ValueError):c.validate_selected_boat(3,2)

    def test_validation_precedes_database_access(self):
        with patch("bot.fishing.service.validate_config", side_effect=ValueError("invalid")), patch.object(FishingService, "_connect") as connect:
            with self.assertRaises(ValueError):FishingService("unused.db")
            connect.assert_not_called()

    def test_replaced_configuration_is_validated_before_database_access(self):
        for table, invalid in (("SPECIES_ENTRIES", []), ("SPECIES_ALIAS_ENTRIES", []),
                               ("BAITS", []), ("BOATS", []), ("WEATHER", {})):
            with self.subTest(table=table), patch.object(c, table, invalid), patch.object(FishingService, "_connect") as connect:
                with self.assertRaisesRegex(ValueError, "Fishing configuration"):
                    FishingService("unused.db")
                connect.assert_not_called()
        with patch.object(c, "SPECIES", {"fixture": {}, "other": {}}):
            weights = c.catch_composition("fixture")
            self.assertAlmostEqual(weights["fixture"], 98.4 * .97)
            self.assertAlmostEqual(weights["other"], 98.4 * .03)
            self.assertAlmostEqual(sum(weights.values()), 100)

    def test_dynamic_fifteenth_species_and_bait_validate(self):
        species = copy.deepcopy(c.SPECIES_ENTRIES)
        species.append(("fixture", dict(name="Fixture Fish", min=1, max=10, tiers=(2,4,6), points=200)))
        aliases = [*c.SPECIES_ALIAS_ENTRIES, ("fixture", "fixture"), ("fixture fish", "fixture")]
        baits = [*c.BAITS, dict(id="fixture_bait", label="Fixture Bait", target="fixture", unlock=600000)]
        weather = copy.deepcopy(c.WEATHER)
        for condition in weather.values():
            condition["species"]["fixture"] = 1
        c.validate_config(species, aliases, baits, c.BOATS, weather)
        composition = c.catch_composition("fixture", species=dict(species))
        self.assertAlmostEqual(composition["fixture"] / c.ORDINARY_WEIGHT, .97)
        self.assertAlmostEqual(sum(composition.values()), 100)

    def test_malformed_configuration_and_boolean_tier_numbers_rejected(self):
        for table, field, invalid in (
            ("baits", "number", True), ("baits", "number", 1.0),
            ("baits", "id", ""), ("baits", "label", None),
            ("boats", "tier", True), ("boats", "tier", 1.0),
            ("boats", "name", " "), ("boats", "catch_bonus", None),
        ):
            entries = copy.deepcopy(c.BAITS if table == "baits" else c.BOATS)
            entries[0][field] = invalid
            with self.subTest(table=table, field=field, value=invalid), self.assertRaisesRegex(ValueError, "Fishing configuration"):
                c.validate_config(**{table: entries})
        for entries in ([None], [{}]):
            with self.assertRaisesRegex(ValueError, "Fishing configuration"):
                c.validate_config(baits=entries)
        for highest in (True, 9.0, "9", None):
            with self.assertRaises(ValueError):
                c.validate_selected_boat(1, highest)

    def test_probability_composition_species_independence_and_weather(self):
        for count in (2,9,14,100):
            species={str(i):{} for i in range(count)}
            neutral=c.catch_composition("0",species=species)
            self.assertAlmostEqual(neutral["0"]/c.ORDINARY_WEIGHT,.97)
            self.assertAlmostEqual(sum(neutral[s] for s in species if s!="0")/c.ORDINARY_WEIGHT,.03)
            self.assertAlmostEqual(sum(neutral.values()),100)
            self.assertAlmostEqual(neutral["__junk__"],.15)
            weather={"species":{s:1.2 if s=="0" else .8 for s in species}}
            modified=c.catch_composition("0",weather,species)
            for key,value in neutral.items():
                self.assertAlmostEqual(modified[key],value*(weather["species"][key] if key in species else 1))
        self.assertEqual(c.neutral_fish_weights("only",{"only":{}}),{"only":98.4})
        for species in ({},{"other":{}}):
            with self.assertRaises(ValueError):c.neutral_fish_weights("only",species)


class BoatTests(unittest.TestCase):
    def test_every_selected_boat_bite_boundary_and_sheriff_equivalence(self):
        for tier, bonus in enumerate((0, .03, .06, .08, .08, .08, .08, .08, .08), 1):
            for weather, condition in c.WEATHER.items():
                expected = min(.86, .62*condition["bite"] + bonus + (.04 if tier == 6 and weather in ("windy", "rainy", "night") else 0))
                self.assertAlmostEqual(self.service.bite_probability(c.BOATS[tier-1], condition["bite"], weather), expected, delta=1e-12)
                for sheriff in (False, True):
                    self.update(boat_tier=9, selected_boat_tier=tier, display_name="DeputyDawg777" if sheriff else "Viewer")
                    for roll, catches in ((expected, 1), (math.nextafter(expected, 1), 0)):
                        with closing(self.service._connect()) as db, patch.object(self.service.rng, "random", side_effect=[roll, 1]), patch.object(self.service, "_roll_successful_catch", return_value=[]) as success:
                            self.service._roll_catch(db, self.row(), weather)
                            self.assertEqual(success.call_count, catches)

    def test_historical_grants_preserve_high_boats_points_and_selection(self):
        for name, grant in (("Viewer", 150), ("IAMDar", 1250)):
            self.update(display_name=name, gold=100, fishing_points=99999, boat_tier=9, selected_boat_tier=5)
            with closing(self.service._connect()) as db:
                db.execute("DELETE FROM fishing_meta WHERE key IN ('currency_split_v1','gold_grant_2026_v1')")
                db.commit()
            for _ in range(2):
                FishingService(self.service.db_path)
                row = self.row()
                self.assertEqual((row["gold"], row["fishing_points"], row["boat_tier"], row["selected_boat_tier"]), (grant, 99999, 9, 5))

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.service=FishingService(str(Path(self.temp.name)/"isolated.db"))
        asyncio.run(self.service.set_enabled("42","Viewer",True))

    def tearDown(self):self.temp.cleanup()

    def update(self, **values):
        with closing(self.service._connect()) as db:
            db.execute("UPDATE anglers SET "+",".join(key+"=?" for key in values)+" WHERE user_id='42'",tuple(values.values()))
            db.commit()

    def row(self):return asyncio.run(self.service.angler("42"))

    def test_all_thresholds_and_monotonicity(self):
        self.assertEqual([b["unlock"] for b in c.BOATS],[0,150,500,1250,2000,3250,5000,7500,10000])
        for boat in c.BOATS:
            self.assertEqual(self.service.highest_boat(boat["unlock"]),boat["tier"])
            self.assertEqual(self.service.highest_boat(0,boat["tier"]),boat["tier"])
        self.update(gold=0,boat_tier=9,selected_boat_tier=9)
        FishingService(self.service.db_path)
        self.assertEqual(self.row()["boat_tier"],9)

    def test_selection_persistence_commands_and_bounded_status(self):
        self.update(gold=10000,boat_tier=9)
        messages=[]
        async def publish(message):messages.append(message)
        self.service.set_broadcaster(publish)
        for boat in c.BOATS:
            asyncio.run(self.service.set_boat("42","Viewer",str(boat["tier"])))
            self.assertEqual(self.row()["selected_boat_tier"],boat["tier"])
            asyncio.run(self.service.set_boat("42","Viewer",boat["name"].upper()))
            self.assertLess(len(self.service.boat_status_text(self.row())),350)
        asyncio.run(self.service.set_boat("42","Viewer","pontoon"))
        restarted=FishingService(self.service.db_path)
        self.assertEqual(asyncio.run(restarted.angler("42"))["selected_boat_tier"],3)
        self.assertEqual(self.row()["gold"],10000)
        event=messages[-2];state=messages[-1]
        self.assertEqual(event["kind"],"boat_selected")
        self.assertEqual(event["payload"]["selected_boat_tier"],3)
        self.assertEqual(state["anglers"][0]["selected_boat_tier"],3)
        self.assertEqual(state["anglers"][0]["boat_tier"],9)
        for value in ("boat","cruiser yacht","0","10","", "fish"):
            with self.assertRaises(ValueError):asyncio.run(self.service.set_boat("42","Viewer",value))
        with patch("bot.fishing.service.BOATS", [{"tier":1,"name":"Small Cruiser"},{"tier":2,"name":"Large Cruiser"}]):
            with self.assertRaisesRegex(ValueError,"ambiguous"):self.service.boat_id("cruiser")
        self.update(boat_tier=1,gold=0,selected_boat_tier=1)
        with self.assertRaisesRegex(ValueError,"locked"):asyncio.run(self.service.set_boat("42","Viewer","skiff"))

    def test_cog_boat_command_routes_selection_and_status(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from bot.commands.fishing_cog import FishingCog
        cog = object.__new__(FishingCog)
        cog.service = self.service
        ctx = SimpleNamespace(author=SimpleNamespace(id="42",display_name="Viewer"),send=AsyncMock())
        command = FishingCog.fish_command
        callback = command._callback
        self.update(boat_tier=9,gold=10000)
        asyncio.run(callback(cog,ctx,"boat","Cabin","Cruiser"))
        self.assertEqual(self.row()["selected_boat_tier"],6)
        self.assertIn("Cabin Cruiser",ctx.send.call_args.args[0])
        asyncio.run(callback(cog,ctx,"boat"))
        status=ctx.send.call_args.args[0]
        self.assertIn("Selected: 6 Cabin Cruiser",status)
        self.assertIn("Highest: 9 Mega Yacht",status)
        self.assertIn("10,000",status)
        self.assertLess(len(status),350)
        asyncio.run(callback(cog,ctx))
        self.assertIn("boat [number/name]",ctx.send.call_args.args[0])

    def test_existing_schema_migration_defaults_and_preserves_statistics(self):
        self.update(gold=7500,boat_tier=4,fishing_points=54321,boat_color="#123456",active_bait="spinner",total_catches=10)
        with closing(self.service._connect()) as db:
            db.execute("ALTER TABLE anglers DROP COLUMN selected_boat_tier")
            db.commit()
        FishingService(self.service.db_path)
        row=self.row()
        self.assertEqual((row["boat_tier"],row["selected_boat_tier"]),(8,8))
        self.assertEqual((row["gold"],row["fishing_points"],row["boat_color"],row["active_bait"],row["total_catches"]),(7500,54321,"#123456","spinner",10))
        for invalid in (None,0,99,"oops"):
            self.update(selected_boat_tier=invalid)
            FishingService(self.service.db_path)
            self.assertEqual(self.row()["selected_boat_tier"],8)
        self.update(boat_tier=9,gold=0)
        with closing(self.service._connect()) as db:
            db.execute("DELETE FROM fishing_meta WHERE key IN ('currency_split_v1','gold_grant_2026_v1')")
            db.commit()
        FishingService(self.service.db_path)
        self.assertEqual(self.row()["boat_tier"],9)

    def test_reward_crosses_multiple_thresholds_and_never_downgrades(self):
        class ChestRng:
            def choices(self, choices, weights=None,k=1):return ["__treasure__"] if isinstance(choices[0],str) else [c.CHEST_TIERS[-1]]
            def randint(self,lo,hi):return 150
        self.service.rng=ChestRng()
        for gold,previous,expected in ((9950,1,9),(0,9,9)):
            self.update(gold=gold,boat_tier=previous,selected_boat_tier=1)
            with closing(self.service._connect()) as db:
                row=db.execute("SELECT * FROM anglers WHERE user_id='42'").fetchone()
                events=self.service._roll_successful_catch(db,row,"sunny");db.commit()
            self.assertEqual(self.row()["gold"],gold+150)
            self.assertEqual(self.row()["boat_tier"],expected)
            self.assertEqual(sum(e["kind"]=="boat_unlocked" for e in events),int(expected>previous))

    def test_abilities_cap_and_non_recursive_lines(self):
        self.assertEqual(c.BOATS[4]["weight_multiplier"],1.03)
        for weather in c.WEATHER:
            baseline=self.service.bite_probability(c.BOATS[3],c.WEATHER[weather]["bite"],weather)
            cabin=self.service.bite_probability(c.BOATS[5],c.WEATHER[weather]["bite"],weather)
            self.assertAlmostEqual(cabin-baseline,.04 if weather in ("windy","rainy","night") else 0)
        for boat in c.BOATS:
            self.assertEqual(self.service.bite_probability(boat,100,"rainy"),.86)
        for tier,chance in ((4,.12),(8,.20),(9,.16)):
            self.update(boat_tier=9,selected_boat_tier=tier)
            for roll,expected in ((chance-.001,2),(chance,1)):
                with closing(self.service._connect()) as db, patch.object(self.service,"_roll_successful_catch",return_value=[]) as success, patch.object(self.service.rng,"random",side_effect=[0,roll]):
                    self.service._roll_catch(db,self.row(),"sunny")
                    self.assertEqual(success.call_count,expected)
                    self.assertFalse(success.call_args_list[0].kwargs["second_line"])
                    if expected==2:self.assertTrue(success.call_args_list[1].kwargs["second_line"])

    def test_weight_and_treasure_abilities_and_sheriff_equivalence(self):
        for tier in range(1,10):
            results=[]
            for name in ("Viewer","DeputyDawg777"):
                self.update(boat_tier=9,selected_boat_tier=tier,display_name=name,gold=0,fishing_points=0,total_catches=0,total_weight=0)
                with closing(self.service._connect()) as db:
                    db.execute("DELETE FROM species_stats");db.execute("DELETE FROM lake_records");db.commit()
                    row=db.execute("SELECT * FROM anglers WHERE user_id='42'").fetchone()
                    self.service.rng=random.Random(20)
                    with patch.object(self.service,"_roll_tier_and_weight",return_value=("silver",4.4)):
                        events=self.service._award_species_catch(db,row,"bass")
                    fish=events[0]["payload"]
                    self.assertEqual(fish["weight"],4.5 if tier==5 else 4.4)
                    self.assertEqual(fish["tier"],"gold" if tier==5 else "silver")
                    db.rollback()
                    with patch.object(self.service.rng,"choices",return_value=["__treasure__"]),patch.object(self.service,"_weighted_choice",return_value=c.CHEST_TIERS[0]),patch.object(self.service.rng,"randint",return_value=16):
                        treasure=self.service._roll_successful_catch(db,row,"sunny")[0]["payload"]
                    self.assertEqual(treasure["gold"],20 if tier==7 else 18 if tier==9 else 16)
                    results.append((fish["weight"],fish["tier"],fish["points"],treasure["gold"]))
                    self.assertEqual(self.service.sheriff_cosmetic(row),name=="DeputyDawg777")
            self.assertEqual(*results)

    def test_cap_enforced_and_bass_weight_bounded(self):
        self.update(boat_tier=9,selected_boat_tier=6)
        with closing(self.service._connect()) as db, patch.object(self.service.rng,"random",return_value=.861), patch.object(self.service,"_roll_successful_catch") as success:
            events=self.service._roll_catch(db,self.row(),"windy")
            self.assertEqual(events[0]["kind"],"no_catch")
            success.assert_not_called()
        self.update(selected_boat_tier=5)
        with closing(self.service._connect()) as db, patch.object(self.service,"_roll_tier_and_weight",return_value=("diamond",10.0)):
            fish=self.service._award_species_catch(db,self.row(),"bass")[0]["payload"]
            self.assertEqual((fish["weight"],fish["tier"]),(10.0,"diamond"))

    def test_configured_identity_precedes_cosmetic_name_fallback(self):
        # Synthetic fixture ID, not an asserted Deputy platform identity.
        with patch("bot.fishing.service.SHERIFF_PLATFORM_IDS",frozenset({"fixture-platform-id"})):
            self.assertTrue(self.service.sheriff_cosmetic({"user_id":"fixture-platform-id","display_name":"Renamed"}))
            self.assertFalse(self.service.sheriff_cosmetic({"user_id":"someone-else","display_name":"DeputyDawg777"}))

    def test_unmodified_medals_preserve_legacy_roll(self):
        for species in c.SPECIES.values():
            for roll in (0,.002,.03,.20,.999):
                with patch.object(self.service.rng,"random",return_value=roll),patch.object(self.service.rng,"uniform",side_effect=lambda lo,hi:lo):
                    tier,weight=self.service._roll_tier_and_weight(species)
                    expected = LegacyFishingService._roll_tier_and_weight(self.service, species)
                self.assertEqual((tier, weight), expected)
                self.assertTrue(species["min"]<=weight<=species["max"])

    def test_exact_medal_boundaries_preserve_original_probabilities_and_points(self):
        # Check both sides of every probability boundary and both weight endpoints.
        boundaries = [(0, "diamond"), (math.nextafter(.002, 0), "diamond"),
                      (.002, "gold"), (math.nextafter(.03, 0), "gold"),
                      (.03, "silver"), (math.nextafter(.2, 0), "silver"),
                      (.2, "bronze"), (math.nextafter(1, 0), "bronze")]
        for sid, species in list(c.SPECIES.items())[:9]:
            for roll, expected in boundaries:
                for fraction in (0, .5, 1):
                    with self.subTest(species=sid, roll=roll, fraction=fraction), closing(self.service._connect()) as db:
                        with patch.object(self.service.rng, "random", return_value=roll), patch.object(self.service.rng, "uniform", side_effect=lambda lo, hi: lo + (hi-lo)*fraction):
                            tier, weight = self.service._roll_tier_and_weight(species)
                            self.assertEqual(tier, expected)
                            fish = self.service._award_species_catch(db, self.row(), sid)[0]["payload"]
                        self.assertEqual(fish["points"], round(species["points"]*c.MEDAL_MULTIPLIERS[expected])+125)
                        db.rollback()

    def test_service_passes_weather_composition_and_fixed_special_weights(self):
        fixed = {"__treasure__": 1, "__cache__": 1/3, "__steve__": 1/15, "__mk1220__": .05, "__junk__": .15}
        for bait in c.BAITS:
            for weather, condition in c.WEATHER.items():
                row = dict(self.row(), active_bait=bait["id"])
                with closing(self.service._connect()) as db, patch.object(self.service.rng, "choices", return_value=["__junk__"]) as choices:
                    self.service._roll_successful_catch(db, row, weather)
                population = choices.call_args.args[0]
                weights = dict(zip(population, choices.call_args.kwargs["weights"]))
                for sid in c.SPECIES:
                    expected = 98.4 * (.97 if sid == bait["target"] else .03/13) * condition["species"][sid]
                    self.assertAlmostEqual(weights[sid], expected)
                for key, expected in fixed.items():self.assertAlmostEqual(weights[key], expected)

    def test_historical_schema_and_records_survive_idempotent_migration(self):
        self.update(gold=54321, boat_tier=4, total_catches=7)
        with closing(self.service._connect()) as db:
            db.execute("INSERT INTO species_stats(user_id,species,catches,diamond,personal_best) VALUES('42','bass',7,2,8.5)")
            db.execute("INSERT INTO lake_records VALUES('bass','42','Viewer',8.5,123)")
            for column in ("selected_boat_tier", "fishing_points", "deployment_until", "steve_immune_until", "steve_strikes", "last_chat_at", "away_since", "steve_catches", "mk1220"):
                db.execute("ALTER TABLE anglers DROP COLUMN " + column)
            db.execute("DELETE FROM fishing_meta WHERE key IN ('currency_split_v1','gold_grant_2026_v1')")
            db.commit()
        for _ in range(2):
            FishingService(self.service.db_path)
            row = self.row()
            self.assertEqual((row["gold"], row["fishing_points"], row["boat_tier"], row["selected_boat_tier"]), (150,54321,4,4))
            self.assertEqual((row["total_catches"],row["species"][0]["diamond"],row["species"][0]["personal_best"]),(7,2,8.5))
            self.assertEqual(asyncio.run(self.service.records())[0]["weight"],8.5)
            for field in ("steve_strikes", "steve_catches", "mk1220"):self.assertEqual(row[field],0)

    def test_cosmetic_identity_is_not_command_authorization(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from bot.commands.fishing_cog import FishingCog
        cog = object.__new__(FishingCog)
        cog.service = self.service
        for configured in (frozenset(), frozenset({"42"})):
            with patch("bot.fishing.service.SHERIFF_PLATFORM_IDS", configured):
                ctx = SimpleNamespace(author=SimpleNamespace(id="42",display_name="DeputyDawg777"),send=AsyncMock())
                self.assertEqual(FishingCog._identity(ctx), ("42", "DeputyDawg777"))
                for command in ("on", "off"):
                    with patch.object(self.service, "set_power", new_callable=AsyncMock) as power:
                        asyncio.run(FishingCog.fish_command._callback(cog,ctx,command))
                        power.assert_not_awaited()
                        self.assertIn("Only moderators", ctx.send.call_args.args[0])

    def test_all_bait_commands_and_expanded_output_are_bounded(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from bot.commands.fishing_cog import FishingCog
        cog = object.__new__(FishingCog)
        cog.service = self.service
        ctx = SimpleNamespace(author=SimpleNamespace(id="42",display_name="Viewer"),send=AsyncMock())
        callback = FishingCog.fish_command._callback
        for number, bait in enumerate(c.BAITS, 1):
            self.update(fishing_points=bait["unlock"])
            asyncio.run(callback(cog, ctx, "bait", str(number)))
            self.assertEqual(self.row()["active_bait"], bait["id"])
            asyncio.run(callback(cog, ctx, "bait"))
            self.assertLessEqual(len(ctx.send.call_args.args[0].encode("utf-8")), 500)
            if number > 1:
                self.update(fishing_points=bait["unlock"]-1)
                with self.assertRaisesRegex(ValueError, "unlocks"):
                    asyncio.run(self.service.set_bait("42", "Viewer", str(number)))
        with closing(self.service._connect()) as db:
            for sid, species in c.SPECIES.items():
                db.execute("INSERT INTO species_stats(user_id,species,catches,diamond,personal_best) VALUES('42',?,1,1,?)", (sid,species["max"]))
                db.execute("INSERT INTO lake_records VALUES(?,'42','Viewer',?,123)", (sid,species["max"]))
            db.commit()
        for highest in range(1,10):
            self.update(boat_tier=highest,selected_boat_tier=highest,gold=c.BOATS[highest-1]["unlock"])
            for args in ((), ("boat",), ("stats",), ("records",), ("records","@Viewer"), ("@Viewer","records"), ("diamonds",)):
                asyncio.run(callback(cog,ctx,*args))
                self.assertLessEqual(len(ctx.send.call_args.args[0].encode("utf-8")),500, args)

    def test_selected_state_in_snapshot_return_and_unlock_events(self):
        self.assertEqual((self.row()["boat_tier"],self.row()["selected_boat_tier"]),(1,1))
        self.update(boat_tier=8,selected_boat_tier=3,gold=9950)
        with patch("bot.fishing.service.SHERIFF_PLATFORM_IDS", frozenset({"42"})):
            snapshot = asyncio.run(self.service.snapshot())
            self.assertEqual((snapshot["type"],snapshot["version"]),("fishing_state",1))
            state = snapshot["anglers"][0]
            self.assertEqual((state["boat_tier"],state["selected_boat_tier"],state["sheriff_cosmetic"]),(8,3,True))
            asyncio.run(self.service.note_viewer_part("Viewer"))
            returned = asyncio.run(self.service.note_viewer_join("Viewer"))
            self.assertEqual(returned["kind"], "angler_returned")
            self.assertEqual(asyncio.run(self.service.snapshot())["anglers"][0]["selected_boat_tier"],3)
            asyncio.run(self.service.note_viewer_part("Viewer"))
            returned = asyncio.run(self.service.note_chat_activity("42", "Viewer"))
            self.assertEqual(returned["payload"]["angler"]["selected_boat_tier"],3)
            self.assertTrue(returned["payload"]["angler"]["sheriff_cosmetic"])
            for outcome in ("__treasure__", "__steve__"):
                with closing(self.service._connect()) as db, patch.object(self.service.rng,"choices",return_value=[outcome]), patch.object(self.service,"_weighted_choice",return_value=c.CHEST_TIERS[0]), patch.object(self.service.rng,"randint",return_value=100):
                    events = self.service._roll_successful_catch(db,self.row(),"sunny")
                    unlock = next(e for e in events if e["kind"] == "boat_unlocked")
                    self.assertEqual((unlock["type"],unlock["version"]),("fishing_event",1))
                    self.assertEqual((unlock["payload"]["boat_tier"],unlock["payload"]["selected_boat_tier"],unlock["payload"]["sheriff_cosmetic"]),(9,3,True))
                    db.rollback()

    def test_overlay_websocket_snapshot_preserves_selected_state(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from bot import overlay_server as overlay
        self.update(boat_tier=9, selected_boat_tier=2)
        class Socket:
            prepare = AsyncMock()
            send_json = AsyncMock()
            def __aiter__(self):
                async def messages():
                    yield SimpleNamespace(type=overlay.web.WSMsgType.TEXT, data=json.dumps({"type":"request_fishing_state"}))
                return messages()
        socket = Socket()
        with patch.object(overlay.web,"WebSocketResponse",return_value=socket), patch("bot.fishing.service.get_fishing_service",return_value=self.service):
            asyncio.run(overlay.websocket_handler(None))
        payload = socket.send_json.call_args.args[0]
        self.assertEqual((payload["type"],payload["version"]),("fishing_state",1))
        self.assertEqual((payload["anglers"][0]["boat_tier"],payload["anglers"][0]["selected_boat_tier"]),(9,2))
        self.assertNotIn(socket, overlay.overlay_clients)


if __name__ == "__main__":unittest.main()
