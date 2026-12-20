import json
import os
import tempfile
import unittest

from bot.commands import me_cog as module

HOUR = 3600


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.clock = Clock()
        self.store = module.ProfileStore(os.path.join(self.directory.name, "p.json"), self.clock)

    def stream(self, *users):
        self.clock.now += 24 * HOUR
        for user in users:
            self.store.record_message(user)
            self.clock.now += 60

    def test_streak_counts_consecutive_streams_and_resets(self):
        self.stream("Nate")
        self.stream("nate")
        self.stream("NATE", "other")
        self.assertEqual(3, self.store.profile("nate")["streak"])
        self.stream("other")
        self.stream("nate")
        profile = self.store.profile("nate")
        self.assertEqual(1, profile["streak"])
        self.assertEqual(3, profile["best_streak"])

    def test_same_session_messages_do_not_extend_streak(self):
        self.stream("nate")
        self.clock.now += HOUR
        self.store.record_message("nate")
        self.assertEqual(1, self.store.profile("nate")["streak"])
        self.assertEqual(2, self.store.profile("nate")["messages"])

    def test_missed_stream_shows_zero_current_streak(self):
        self.stream("nate")
        self.stream("other")
        self.stream("other")
        self.assertEqual(0, self.store.profile("nate")["streak"])

    def test_persists_across_reload(self):
        self.stream("nate")
        self.store.flush()
        again = module.ProfileStore(self.store.path, self.clock)
        self.assertEqual(1, again.profile("nate")["messages"])

    def test_follow_date_is_cached_and_shown(self):
        import asyncio

        calls = []

        async def lookup(login, user_id=None):
            calls.append(login)
            return "2024-03-05T10:00:00Z"

        self.stream("nate")
        cog = module.MeCog(bot=None, store=self.store, follow_lookup=lookup)
        first = asyncio.run(cog.followed_at("nate"))
        asyncio.run(cog.followed_at("nate"))
        self.assertEqual(1, len(calls))
        text = module.format_profile("@nate", self.store.profile("nate"), 0, first)
        self.assertIn("Followed March 05, 2024", text)
        self.assertNotIn("Followed", module.format_profile("@n", self.store.profile("nate"), 0, ""))

    def test_unknown_user_and_quarters_parsing(self):
        self.assertIsNone(self.store.profile("ghost"))
        path = os.path.join(self.directory.name, "q.json")
        with open(path, "w") as handle:
            json.dump({"@karnave": 1, "karnave": 44, "other": 5}, handle)
        self.assertEqual(45, module.read_quarters("Karnave", path))
        self.assertIn("no profile", module.format_profile("@x", None, 0))


if __name__ == "__main__":
    unittest.main()
