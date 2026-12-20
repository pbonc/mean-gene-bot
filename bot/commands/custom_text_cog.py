"""Persistent, moderator-managed text-only Twitch chat commands."""

import logging
import os
import time

from twitchio.ext import commands


from bot.custom_text_commands import (
    CustomTextCommands, CommandError, NAME_PATTERN, FORBIDDEN_TEXT,
    MAX_COMMANDS, MAX_RESPONSE_LENGTH, RESERVED_NAMES, normalize_name,
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COMMAND_FILE = os.path.join(PROJECT_ROOT, "data", "custom_text_commands.json")
GLOBAL_COOLDOWN_SECONDS = 1.5
COMMAND_COOLDOWN_SECONDS = 8.0
LAZERBEAMS_RESPONSE = " ".join(["iamdarBigerave", "iamdarBigE"] * 19)


def _is_mod_or_broadcaster(author) -> bool:
    return bool(
        getattr(author, "is_mod", False)
        or getattr(author, "is_broadcaster", False)
    )


class CustomTextCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.logger = logging.getLogger("custom_text_commands")
        self.store = CustomTextCommands(COMMAND_FILE, reserved=lambda name: bool(self.bot.get_command(name)),
                                        publish=self._publish)
        self.registered = set()
        self.last_response_at = 0.0
        self.command_response_at = {}
        for name in list(self.entries):
            self._register(name)

    @property
    def entries(self):
        return self.store.entries

    def _publish(self, action, name):
        if action == "add":
            self._register(name)
        elif action == "remove":
            self._unregister(name)

    def _register(self, name):
        if name in RESERVED_NAMES or self.bot.get_command(name):
            self.logger.warning("Skipping custom command !%s because that name is reserved", name)
            return False

        async def send_custom(ctx):
            entry = self.entries.get(name)
            if not entry:
                return
            now = time.monotonic()
            if now - self.last_response_at < GLOBAL_COOLDOWN_SECONDS:
                return
            if now - self.command_response_at.get(name, 0.0) < COMMAND_COOLDOWN_SECONDS:
                return
            self.last_response_at = now
            self.command_response_at[name] = now
            await ctx.send(entry["response"])

        command = commands.Command(name=name, func=send_custom)
        command._custom_text_command = True
        self.bot.add_command(command)
        self.registered.add(name)
        return True

    def _unregister(self, name):
        command = self.bot.get_command(name)
        if command and getattr(command, "_custom_text_command", False):
            self.bot.remove_command(name)
        self.registered.discard(name)

    @commands.command(name="baron")
    async def baron_command(self, ctx):
        await ctx.send(
            "Go say hi to Baron and Caerdwyn over on Picarto: https://picarto.tv/BaronEngel"
        )

    @commands.command(name="lazerbeams")
    async def lazerbeams_command(self, ctx):
        await ctx.send(LAZERBEAMS_RESPONSE)

    @commands.command(name="cmd", aliases=("customcmd",))
    async def manage_command(self, ctx):
        if not _is_mod_or_broadcaster(ctx.author):
            await ctx.send("Only moderators or the broadcaster can manage custom commands.")
            return

        parts = ctx.message.content.split(maxsplit=3)
        action = parts[1].lower() if len(parts) > 1 else ""
        if action == "list":
            names = sorted(self.entries)
            summary = ", ".join(f"!{name}" for name in names) or "none"
            await ctx.send(f"Custom text commands ({len(names)}/{MAX_COMMANDS}): {summary}")
            return

        if action in {"remove", "delete"}:
            if len(parts) < 3:
                await ctx.send("Usage: !cmd remove <name>")
                return
            name = normalize_name(parts[2])
            try:
                self.store.mutate("remove", name)
            except CommandError as error:
                await ctx.send(str(error))
                return
            self.logger.info("!%s removed by %s", name, ctx.author.name)
            await ctx.send(f"Custom command !{name} removed.")
            return

        if action not in {"add", "edit"} or len(parts) < 4:
            await ctx.send("Usage: !cmd add <name> <text> | edit <name> <text> | remove <name> | list")
            return

        name = normalize_name(parts[2])
        response = parts[3].strip()
        exists = name in self.entries
        author = getattr(ctx.author, "name", "unknown")
        try:
            self.store.mutate(action, name, response, actor=author)
        except CommandError as error:
            await ctx.send(str(error))
            return
        self.logger.info("!%s %s by %s", name, "edited" if exists else "added", author)
        await ctx.send(f"Custom command !{name} {'updated' if exists else 'created'}.")


def prepare(bot):
    if not bot.get_cog("CustomTextCog"):
        bot.add_cog(CustomTextCog(bot))
