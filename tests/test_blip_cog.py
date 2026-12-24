import asyncio
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bot.commands import blip_cog as module


class FakeChannel:
    def __init__(self):
        self.sent = []

    async def send(self, text):
        self.sent.append(text)


def iso(days_ago):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")


class BlipTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.list_path = Path(self.dir.name) / "blip_users.json"
        for patcher in (
            patch.object(module, "LIST_FILE", self.list_path),
            patch.dict(os.environ, {"TWITCH_CHANNELS": "streamer", "BLIP_MESSAGE": "", "BLIP_MAX_ACCOUNT_AGE_DAYS": ""}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.cog = module.BlipCog(SimpleNamespace(nick="mgb"))
        self.channel = FakeChannel()

    def check(self, login, created=None, exempt=False):
        async def fake(_login):
            return created
        with patch.object(self.cog, "fetch_created_at", fake):
            asyncio.run(self.cog.check(self.channel, login, exempt=exempt))
        return self.channel.sent

    def test_new_account_blips_once(self):
        self.assertEqual(["blip"], self.check("newbie", iso(1)))
        self.assertEqual(["blip"], self.check("newbie", iso(1)))

    def test_old_account_no_blip(self):
        self.assertEqual([], self.check("oldtimer", iso(400)))

    def test_list_user_blips_even_if_old_or_exempt(self):
        self.list_path.write_text(json.dumps({"users": ["@Friend"]}), encoding="utf-8")
        self.assertEqual(["blip"], self.check("friend", iso(900), exempt=True))

    def test_exempt_skips_age_check(self):
        self.assertEqual([], self.check("modguy", iso(1), exempt=True))

    def test_lookup_failure_allows_retry(self):
        self.assertEqual([], self.check("flaky", None))
        self.assertEqual(["blip"], self.check("flaky", iso(1)))

    def test_ignores_bot_and_broadcaster(self):
        self.assertEqual([], self.check("streamer", iso(1)))
        self.assertEqual([], self.check("mgb", iso(1)))

    def test_list_reloads_when_file_changes(self):
        self.assertEqual([], self.check("late", iso(900)))
        self.list_path.write_text(json.dumps(["other"]), encoding="utf-8")
        self.assertEqual(["blip"], self.check("other", iso(900)))


if __name__ == "__main__":
    unittest.main()
