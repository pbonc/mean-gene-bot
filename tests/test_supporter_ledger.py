import tempfile
import unittest
from pathlib import Path

from bot.supporter_ledger import SupporterLedger, merge_top_label


class SupporterLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "supporters.json"
        self.ledger = SupporterLedger(self.path)

    def test_gifts_trust_twitch_cumulative_total_and_persist(self):
        self.ledger.record_gift({"user_login": "nate", "user_name": "Nate", "total": 5, "cumulative_total": 4005}, "m1")
        self.ledger.record_gift({"user_login": "nate", "user_name": "Nate", "total": 10, "cumulative_total": None}, "m2")
        self.assertEqual([(4015, "Nate")], SupporterLedger(self.path).top("gifted"))

    def test_redelivered_events_and_anonymous_are_ignored(self):
        cheer = {"user_login": "a", "user_name": "A", "bits": 100}
        self.assertTrue(self.ledger.record_cheer(cheer, "x"))
        self.assertFalse(self.ledger.record_cheer(cheer, "x"))
        self.assertFalse(self.ledger.record_cheer({**cheer, "is_anonymous": True}, "y"))
        self.assertEqual([(100, "A")], self.ledger.top("bits"))

    def test_leaderboard_only_raises_bits_and_profile_text(self):
        self.ledger.record_cheer({"user_login": "a", "user_name": "A", "bits": 500}, "x")
        self.ledger.seed_bits([{"user_login": "a", "user_name": "A", "score": 300},
                               {"user_login": "b", "user_name": "B", "score": 900}])
        self.assertEqual([(900, "B"), (500, "A")], self.ledger.top("bits"))
        self.ledger.record_sub({"user_login": "a", "tier": "1000", "cumulative_months": 14}, "s")
        self.assertEqual(["⭐ Sub 14 mo (Tier 1)", "💎 500 bits"], self.ledger.profile("A"))
        self.assertEqual([], self.ledger.profile("nobody"))

    def test_gift_recipient_subs_do_not_count_as_tenure(self):
        self.assertFalse(self.ledger.record_sub({"user_login": "r", "is_gift": True}, "g"))

    def test_merge_raises_stale_label_counts(self):
        merged = merge_top_label("Nate: 3990, Sam: 120", [(4003, "Nate")])
        self.assertEqual("Nate: 4003, Sam: 120", merged)


if __name__ == "__main__":
    unittest.main()
