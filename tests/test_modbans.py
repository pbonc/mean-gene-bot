import unittest

from bot.commands.modbans_cog import format_leaderboard, tabulate_permanent_bans


class ModBansTests(unittest.TestCase):
    def test_counts_permanent_bans_by_moderator(self):
        bans = [
            {"user_id": "1", "moderator_name": "Alpha", "expires_at": ""},
            {"user_id": "2", "moderator_name": "alpha", "expires_at": None},
            {"user_id": "3", "moderator_name": "Bravo", "expires_at": ""},
        ]
        self.assertEqual([("Alpha", 2), ("Bravo", 1)], tabulate_permanent_bans(bans))

    def test_timeouts_are_not_counted_as_bans(self):
        bans = [
            {"moderator_name": "Alpha", "expires_at": "2026-09-20T20:00:00Z"},
            {"moderator_name": "Bravo", "expires_at": ""},
        ]
        self.assertEqual([("Bravo", 1)], tabulate_permanent_bans(bans))

    def test_ties_are_deterministic(self):
        bans = [
            {"moderator_name": "Zulu", "expires_at": ""},
            {"moderator_name": "Alpha", "expires_at": ""},
        ]
        self.assertEqual([("Alpha", 1), ("Zulu", 1)], tabulate_permanent_bans(bans))

    def test_formats_ranked_chat_message(self):
        message = format_leaderboard([("Alpha", 3), ("Bravo", 1)], 4)
        self.assertEqual(
            "Mod Bans (4 active permanent bans): 1. Alpha — 3 | 2. Bravo — 1",
            message,
        )
        self.assertLessEqual(len(message), 500)

    def test_empty_list_message(self):
        self.assertIn("no active permanent bans", format_leaderboard([], 0))


if __name__ == "__main__":
    unittest.main()
