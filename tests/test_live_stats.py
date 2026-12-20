import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from bot import live_stats


class LiveStatsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [
            patch.object(live_stats, "STATE_FILE", Path(self.tmp.name) / "live.json"),
            patch.object(live_stats, "_state", {}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_get_returns_none_when_stale_or_missing(self):
        self.assertIsNone(live_stats.get("sub_points"))
        live_stats.set_value("sub_points", 42)
        self.assertEqual(live_stats.get("sub_points"), "42")
        live_stats._state["sub_points"]["at"] = time.time() - 99999
        self.assertIsNone(live_stats.get("sub_points"))

    def test_apply_event_updates_latest_and_requests_totals_for_subs(self):
        self.assertTrue(live_stats.apply_event("channel.subscribe", {"user_name": "Gene"}))
        self.assertEqual(live_stats.get("latest_sub"), "Gene")

    def test_follow_event_increments_known_count(self):
        live_stats.set_value("follower_count", 10)
        self.assertFalse(live_stats.apply_event("channel.follow", {"user_name": "Newbie"}))
        self.assertEqual(live_stats.get("latest_follower"), "Newbie")
        self.assertEqual(live_stats.get("follower_count"), "11")

    async def test_notification_message_schedules_totals_and_welcome_subscribes_once(self):
        stats = live_stats.LiveStats()
        stats.broadcaster_id, stats.user_id = "1", "1"
        calls = []

        async def fake_subscribe(session, session_id):
            calls.append(session_id)

        async def fake_totals():
            calls.append("totals")

        stats._subscribe = fake_subscribe
        stats.refresh_totals = fake_totals
        state = {"keepalive": 10, "subscribed": False}
        welcome = {"metadata": {"message_type": "session_welcome"},
                   "payload": {"session": {"id": "abc", "keepalive_timeout_seconds": 10}}}
        await stats._handle_message(None, welcome, state)
        await stats._handle_message(None, welcome, state)
        self.assertEqual(calls, ["abc", "totals"])

        with patch.object(live_stats, "TOTALS_DEBOUNCE_SECONDS", 0):
            note = {"metadata": {"message_type": "notification"},
                    "payload": {"subscription": {"type": "channel.subscribe"}, "event": {"user_name": "Zed"}}}
            await stats._handle_message(None, note, state)
            await asyncio.sleep(0.05)
        self.assertEqual(live_stats.get("latest_sub"), "Zed")
        self.assertEqual(calls[-1], "totals")


if __name__ == "__main__":
    unittest.main()
