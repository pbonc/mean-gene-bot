import asyncio
import json
import os
import tempfile
import unittest

from bot.commands import me_cog as module


class MeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.now = 1_000_000.0

    def cache(self):
        return module.FollowCache(os.path.join(self.directory.name, "f.json"), lambda: self.now)

    def test_follow_lookup_is_cached_for_a_day_and_persisted(self):
        calls = []

        async def lookup(login, user_id=None):
            calls.append(login)
            return "2024-03-05T10:00:00Z"

        cog = module.MeCog(bot=None, cache=self.cache(), follow_lookup=lookup)
        asyncio.run(cog.followed_at("Nate"))
        asyncio.run(cog.followed_at("nate"))
        self.assertEqual(1, len(calls))
        reloaded = module.MeCog(bot=None, cache=self.cache(), follow_lookup=lookup)
        asyncio.run(reloaded.followed_at("nate"))
        self.assertEqual(1, len(calls))
        self.now += module.FOLLOW_RECHECK_SECONDS + 1
        asyncio.run(reloaded.followed_at("nate"))
        self.assertEqual(2, len(calls))

    def test_unknown_lookup_is_not_cached(self):
        async def lookup(login, user_id=None):
            return None

        cog = module.MeCog(bot=None, cache=self.cache(), follow_lookup=lookup)
        self.assertIsNone(asyncio.run(cog.followed_at("nate")))
        self.assertIsNone(cog.cache.get("nate"))

    def test_format_and_quarters(self):
        path = os.path.join(self.directory.name, "q.json")
        with open(path, "w") as handle:
            json.dump({"@karnave": 1, "karnave": 44, "other": 5}, handle)
        self.assertEqual(45, module.read_quarters("Karnave", path))
        text = module.format_profile("@nate", 1240, "2024-03-05T10:00:00Z")
        self.assertIn("Followed March 05, 2024", text)
        self.assertIn("1,240 quarters", text)
        self.assertNotIn("Followed", module.format_profile("@nate", 0, ""))


if __name__ == "__main__":
    unittest.main()
