import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from bot.commands import ask_cog as module


class FakeCtx:
    def __init__(self, mod=True):
        self.author = SimpleNamespace(name="u", is_mod=mod, is_broadcaster=False)
        self.sent = []

    async def send(self, text):
        self.sent.append(text)


class AskTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict("os.environ", {"HERMES_BASE_URL": "http://h/v1", "HERMES_COOLDOWN": "0"})
        env.start()
        self.addCleanup(env.stop)
        self.cog = module.AskCog(bot=None)

    def run_ask(self, text, mod=True, reply="ok"):
        ctx = FakeCtx(mod)
        async def fake(_):
            if isinstance(reply, Exception):
                raise reply
            return reply
        with patch.object(self.cog, "query_hermes", fake):
            asyncio.run(self.cog.handle(ctx, text))
        return ctx.sent

    def test_non_mod_ignored(self):
        self.assertEqual([], self.run_ask("who won", mod=False))

    def test_disabled_without_url(self):
        with patch.dict("os.environ", {"HERMES_BASE_URL": ""}):
            self.assertEqual([], self.run_ask("who won"))

    def test_reply_sanitized_and_truncated(self):
        sent = self.run_ask("who won", reply="**Win** see https://x.com\nnow " + "a" * 600)
        self.assertEqual(1, len(sent))
        self.assertNotIn("http", sent[0])
        self.assertNotIn("*", sent[0])
        self.assertLessEqual(len(sent[0]), module.MAX_REPLY_CHARS)

    def test_failure_message(self):
        self.assertEqual(["Can't reach my brain right now."], self.run_ask("q", reply=RuntimeError("x")))

    def test_cooldown_replies_instead_of_silence(self):
        with patch.dict("os.environ", {"HERMES_COOLDOWN": "60"}):
            self.assertEqual(["ok"], self.run_ask("q"))
            self.assertIn("cooling down", self.run_ask("q")[0])

    def test_timeout_message(self):
        self.assertEqual(["Can't reach my brain right now."], self.run_ask("q", reply=asyncio.TimeoutError()))

    def test_long_question_rejected(self):
        self.assertIn("under", self.run_ask("x" * 300)[0])


if __name__ == "__main__":
    unittest.main()
