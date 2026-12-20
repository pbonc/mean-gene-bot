import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

from bot.commands import custom_text_cog as module


class FakeBot:
    def __init__(self):
        self.commands = {}

    def get_command(self, name):
        return self.commands.get(name)

    def add_command(self, command):
        self.commands[command.name] = command

    def remove_command(self, name):
        return self.commands.pop(name, None)


class CustomTextCogTests(unittest.TestCase):
    def test_barons_exact_response_is_present(self):
        self.assertIn(
            "Go say hi to Baron and Caerdwyn over on Picarto: https://picarto.tv/BaronEngel",
            module.CustomTextCog.baron_command._callback.__code__.co_consts,
        )

    def test_loads_and_registers_persisted_command(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "commands.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"hello2": {"response": "Hello!"}}, handle)
            with patch.object(module, "COMMAND_FILE", path):
                bot = FakeBot()
                cog = module.CustomTextCog(bot)
            self.assertIn("hello2", cog.entries)
            self.assertIn("hello2", bot.commands)

    def test_mod_or_broadcaster_permission(self):
        self.assertTrue(module._is_mod_or_broadcaster(SimpleNamespace(is_mod=True)))
        self.assertTrue(module._is_mod_or_broadcaster(SimpleNamespace(is_broadcaster=True)))
        self.assertFalse(module._is_mod_or_broadcaster(SimpleNamespace()))

    def test_rejects_control_and_bidi_characters(self):
        self.assertIsNotNone(module.FORBIDDEN_TEXT.search("bad\ntext"))
        self.assertIsNotNone(module.FORBIDDEN_TEXT.search("bad\u202etext"))
        self.assertIsNone(module.FORBIDDEN_TEXT.search("safe https://example.com text"))

    def test_management_and_baron_names_are_reserved(self):
        self.assertEqual({"baron", "cmd", "customcmd", "lazerbeams"}, module.RESERVED_NAMES)

    def test_prepare_does_not_construct_duplicate_cog_or_store(self):
        bot = FakeBot()
        bot.cog = None
        bot.get_cog = lambda name: bot.cog
        bot.add_cog = lambda cog: setattr(bot, 'cog', cog)
        with patch.object(module, 'CustomTextCog') as factory:
            module.prepare(bot)
            module.prepare(bot)
            factory.assert_called_once_with(bot)


class TwitchMutationTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_operation_and_failure_semantics(self):
        with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.dirname(__file__))) as directory:
            path = os.path.join(directory, "commands.json")
            with open(path, "w") as handle:
                json.dump({"hello": {"response": "Before"}}, handle)
            with patch.object(module, "COMMAND_FILE", path):
                cog = module.CustomTextCog(FakeBot())
            ctx = SimpleNamespace(author=SimpleNamespace(is_mod=True, name="tester"),
                                  message=SimpleNamespace(content="!cmd edit hello After"), send=AsyncMock())
            with patch.object(cog.store, "mutate", wraps=cog.store.mutate) as mutate:
                await module.CustomTextCog.manage_command._callback(cog, ctx)
                mutate.assert_called_once_with("edit", "hello", "After", actor="tester")
            self.assertEqual(ctx.send.call_args.args[0], "Custom command !hello updated.")
            for action in ("edit hello Changed", "add newone New", "remove hello", "delete hello"):
                before = cog.entries
                with open(path, "rb") as handle: disk = handle.read()
                ctx.message.content = "!cmd " + action
                ctx.send.reset_mock()
                with patch("bot.custom_text_commands.os.replace", side_effect=OSError("private")):
                    await module.CustomTextCog.manage_command._callback(cog, ctx)
                self.assertIn("Could not save", ctx.send.call_args.args[0])
                self.assertEqual(cog.entries, before)
                self.assertIn("hello", cog.bot.commands)
                self.assertNotIn("newone", cog.bot.commands)
                with open(path, "rb") as handle: self.assertEqual(handle.read(), disk)
            with patch.object(cog.store, "_save") as save:
                for response in ("x" * 401, "bad\u202etext"):
                    ctx.message.content = "!cmd edit hello " + response
                    await module.CustomTextCog.manage_command._callback(cog, ctx)
                    self.assertNotIn("updated.", ctx.send.call_args.args[0])
                save.assert_not_called()

    async def test_add_remove_registration_and_authorization(self):
        with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.dirname(__file__))) as directory:
            with patch.object(module, "COMMAND_FILE", os.path.join(directory, "commands.json")):
                cog = module.CustomTextCog(FakeBot())
            ctx = SimpleNamespace(author=SimpleNamespace(is_mod=False, name="tester"),
                                  message=SimpleNamespace(content="!cmd add hello Response"), send=AsyncMock())
            with patch.object(cog.store, "mutate", wraps=cog.store.mutate) as mutate:
                await module.CustomTextCog.manage_command._callback(cog, ctx)
                mutate.assert_not_called()
                ctx.author.is_mod = True
                await module.CustomTextCog.manage_command._callback(cog, ctx)
                self.assertIn("hello", cog.bot.commands)
                ctx.message.content = "!cmd remove hello"
                await module.CustomTextCog.manage_command._callback(cog, ctx)
                self.assertNotIn("hello", cog.bot.commands)
                self.assertEqual(cog.entries, {})


if __name__ == "__main__":
    unittest.main()
