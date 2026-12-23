import os
import tempfile
import unittest
from unittest.mock import patch

from bot.commands import counter_cog as module


class CounterTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        path = os.path.join(self.directory.name, "counter_state.json")
        patcher = patch.object(module, "STATE_FILE", path)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.cog = module.CounterCog(bot=None)

    def run_cmd(self, text, mod=True):
        return self.cog.handle(mod, text.split())

    def test_no_counter_message(self):
        self.assertEqual("No counter has been started.", self.run_cmd("", mod=False))

    def test_start_adjust_and_show(self):
        self.run_cmd("start Deaths")
        self.run_cmd("+")
        self.run_cmd("++")
        self.run_cmd("-")
        self.run_cmd("+10")
        self.assertEqual("Deaths: 12", self.run_cmd("", mod=False))
        self.run_cmd("--")
        self.assertEqual("Deaths: 10", self.run_cmd("", mod=False))

    def test_web_apply_matches_chat_rules(self):
        self.assertEqual("Counter started: Wins: 0", self.cog.web_apply("start", "Wins"))
        self.assertEqual("Wins: 2", self.cog.web_apply("add", 2))
        self.assertEqual("Wins: 1", self.cog.web_apply("add", -1))
        self.assertEqual("Wins: 9", self.cog.web_apply("set", 9))
        self.assertIsNone(self.cog.web_apply("set", "9"))
        self.assertIsNone(self.cog.web_apply("add", True))
        self.assertIsNone(self.cog.web_apply("add", 0))
        self.assertIsNone(self.cog.web_apply("nope"))
        self.cog.web_apply("reset")
        self.assertEqual({"title": "", "value": 0, "active": False}, self.cog.web_snapshot())

    def test_set_and_reset(self):
        self.run_cmd("start Wins")
        self.assertEqual("Wins: -5", self.run_cmd("set -5"))
        self.assertIn("Usage", self.run_cmd("set 2.5"))
        self.assertIn("Usage", self.run_cmd("set abc"))
        self.assertIn("reset", self.run_cmd("reset"))
        self.assertEqual("No counter has been started.", self.run_cmd("", mod=False))
        self.assertIn("No counter is running", self.run_cmd("+"))

    def test_non_mod_cannot_change(self):
        self.run_cmd("start Wins")
        self.assertIsNone(self.run_cmd("+", mod=False))
        self.assertIsNone(self.run_cmd("stop", mod=False))
        self.assertEqual("Wins: 0", self.run_cmd("", mod=False))

    def test_start_refused_while_active_and_stop_keeps_total(self):
        self.run_cmd("start A")
        self.run_cmd("+3")
        self.assertIn("still running", self.run_cmd("start B"))
        self.assertIn("Final: A: 3", self.run_cmd("stop"))
        self.assertEqual("A: 3 (stopped)", self.run_cmd("", mod=False))
        self.assertIn("No counter is running", self.run_cmd("+"))
        self.assertIn("started", self.run_cmd("start B"))
        self.assertEqual("B: 0", self.run_cmd("", mod=False))

    def test_state_persists(self):
        self.run_cmd("start Persist")
        self.run_cmd("+7")
        reloaded = module.CounterCog(bot=None)
        self.assertEqual("Persist: 7", reloaded.handle(False, []))


if __name__ == "__main__":
    unittest.main()
