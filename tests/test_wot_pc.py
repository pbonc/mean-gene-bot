import unittest

from bot.wot_pc import (
    build_pc_ticker_messages,
    pick_tank,
    summarize_pc_stats,
    WotPcConfig,
)
from bot.wot_stats import TankLookupError

STATS = {
    "trees_cut": 35280,
    "max_damage": 6000,
    "max_damage_tank_id": 1,
    "all": {
        "battles": 1000,
        "wins": 520,
        "survived_battles": 400,
        "frags": 1200,
        "damage_dealt": 1500000,
        "xp": 900000,
    },
}
NAMES = {1: "Object 907", 2: "T-54"}


class WotPcTests(unittest.TestCase):
    def test_summary_is_labelled_pc_and_has_trees(self):
        out = summarize_pc_stats("iamdar", STATS, [{"tank_id": 2, "all": {"battles": 50}}], NAMES)
        self.assertTrue(out["summary"].startswith("PC | iamdar"))
        self.assertIn("52.0% wins", out["summary"])
        self.assertIn("35,280 trees", out["summary"])
        self.assertIn("T-54", out["summary"])
        self.assertIn("Object 907", out["records"])

    def test_pick_tank_prefers_owned_and_rejects_unknown(self):
        vehicles = {
            1: {"tank_id": 1, "name": "T-54", "tier": 9},
            2: {"tank_id": 2, "name": "T-54 mod. 1", "tier": 9},
        }
        self.assertEqual(1, pick_tank("t-54", vehicles, set())["tank_id"])
        self.assertEqual(2, pick_tank("mod. 1", vehicles, set())["tank_id"])
        with self.assertRaises(TankLookupError):
            pick_tank("nothing", vehicles, set())

    def test_ticker_rotates_and_config_reads_env(self):
        first = build_pc_ticker_messages("iamdar", STATS, 120, 0)[0]
        second = build_pc_ticker_messages("iamdar", STATS, 120, 3)[0]
        self.assertIn("120", first)
        self.assertIn("35,280 trees", second)
        self.assertEqual("iamdar", WotPcConfig(application_id="x").player_name)


if __name__ == "__main__":
    unittest.main()
