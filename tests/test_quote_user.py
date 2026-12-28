import asyncio
import unittest
from types import SimpleNamespace

from bot.commands.quote import QuoteCommand, quote_handle, resolve_quote_handles

QUOTES = {
    "1": {"text": "a", "user": "@iamdar", "date": "01/01/2020"},
    "2": {"text": "b", "user": "@DerpDawg82", "date": "01/01/2020"},
    "3": {"text": "c", "user": "@SerDerpDawg", "date": "01/01/2020"},
    "4": {"text": "leaked", "user": '@justacone "hi" @derpdawg813', "date": "01/01/2020"},
    "5": {"text": "MISSING QUOTE", "user": "@karnave", "date": "01/01/2020"},
}


def run(content):
    cog = QuoteCommand.__new__(QuoteCommand)
    cog.quotes = dict(QUOTES)
    sent = []

    async def send(msg):
        sent.append(msg)

    ctx = SimpleNamespace(message=SimpleNamespace(content=content), send=send,
                          author=SimpleNamespace(is_mod=False))
    asyncio.run(QuoteCommand.quote._callback(cog, ctx))
    return sent[0]


class QuoteByUserTests(unittest.TestCase):
    def test_exact_user_returns_their_quote(self):
        self.assertIn('"a"', run("!quote @IAmDar"))
        self.assertIn('"a"', run("!quote iamdar"))

    def test_unknown_or_misspelled_user(self):
        self.assertEqual(run("!quote @iamdarr"), "User not found")
        self.assertEqual(run("!quote @karnave"), "User not found")

    def test_derp_alias_covers_all_handles(self):
        seen = {run("!quote derp") for _ in range(60)}
        texts = {s.split('"')[1] for s in seen}
        self.assertEqual(texts, {"b", "c", "leaked"})

    def test_leaked_text_uses_last_handle(self):
        self.assertEqual(quote_handle(QUOTES["4"]), "derpdawg813")
        self.assertEqual(resolve_quote_handles("@Derp") & {"derpdawg82"}, {"derpdawg82"})


if __name__ == "__main__":
    unittest.main()
