"""Moderator-controlled running counter (!counter)."""

import json
import logging
import os
import re
import tempfile
import time

from twitchio.ext import commands


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STATE_FILE = os.path.join(PROJECT_ROOT, "data", "counter_state.json")
FORBIDDEN_TEXT = re.compile(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]")
MAX_TITLE_LENGTH = 80
MAX_ABS_VALUE = 1_000_000_000
READ_COOLDOWN_SECONDS = 3.0
STEP_PATTERN = re.compile(r"^([+-])(\d*)$")
INT_PATTERN = re.compile(r"^[+-]?\d+$")
USAGE = (
    "Usage: !counter start <title> | stop | reset | + | - | ++ | -- | +N | -N | set <N>"
)


def _is_mod_or_broadcaster(author) -> bool:
    return bool(
        getattr(author, "is_mod", False)
        or getattr(author, "is_broadcaster", False)
    )


def parse_delta(token):
    """Return the signed amount for +, -, ++, --, +N, -N, or None if not a step."""
    match = STEP_PATTERN.match(token)
    if not match:
        return None
    sign = 1 if match.group(1) == "+" else -1
    digits = match.group(2)
    if not digits:
        return sign
    return sign * int(digits)


class CounterCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.logger = logging.getLogger("counter")
        self.state = self._load()
        self.last_read_at = 0.0

    @staticmethod
    def _default_state():
        return {"title": "", "value": 0, "active": False}

    def _load(self):
        state = self._default_state()
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            if isinstance(payload, dict):
                if isinstance(payload.get("title"), str):
                    state["title"] = payload["title"]
                if isinstance(payload.get("value"), int) and not isinstance(payload["value"], bool):
                    state["value"] = payload["value"]
                state["active"] = bool(payload.get("active"))
        except FileNotFoundError:
            pass
        except (OSError, json.JSONDecodeError) as exc:
            self.logger.error("Could not load counter state: %s", exc)
        return state

    def _save(self):
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix="counter_state_", suffix=".json", dir=os.path.dirname(STATE_FILE)
        )
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(self.state, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
            os.replace(temporary, STATE_FILE)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _describe(self):
        state = self.state
        if not state["title"]:
            return "No counter has been started."
        suffix = "" if state["active"] else " (stopped)"
        return f"{state['title']}: {state['value']}{suffix}"

    def handle(self, is_mod, args):
        """Apply a subcommand and return the chat reply (None means stay silent)."""
        if not args:
            return self._describe()
        if not is_mod:
            return None

        state = self.state
        action = args[0].lower()

        if action == "start":
            title = " ".join(args[1:]).strip()
            if not title:
                return "Usage: !counter start <title>"
            if len(title) > MAX_TITLE_LENGTH or FORBIDDEN_TEXT.search(title):
                return f"Title must be plain text up to {MAX_TITLE_LENGTH} characters."
            if state["active"]:
                return f"'{state['title']}' is still running. Use !counter stop first."
            self.state = {"title": title, "value": 0, "active": True}
            self._save()
            return f"Counter started: {title}: 0"

        if action == "stop":
            if not state["active"]:
                return "No counter is running."
            state["active"] = False
            self._save()
            return f"Counter stopped. Final: {state['title']}: {state['value']}"

        if action == "reset":
            self.state = {"title": "", "value": 0, "active": False}
            self._save()
            return "Counter reset. Use !counter start <title> to begin a new one."

        if not state["active"]:
            return "No counter is running. Use !counter start <title>."

        if action == "set":
            if len(args) != 2 or not INT_PATTERN.match(args[1]):
                return "Usage: !counter set <whole number>"
            value = int(args[1])
            if abs(value) > MAX_ABS_VALUE:
                return f"Value must be between -{MAX_ABS_VALUE} and {MAX_ABS_VALUE}."
            state["value"] = value
            self._save()
            return f"{state['title']}: {value}"

        delta = parse_delta(action) if len(args) == 1 else None
        if delta is None and len(args) == 1 and set(action) <= {"+"} and action:
            delta = len(action)
        if delta is None and len(args) == 1 and set(action) <= {"-"} and action:
            delta = -len(action)
        if delta is None:
            return USAGE

        new_value = state["value"] + delta
        if abs(new_value) > MAX_ABS_VALUE:
            return f"Value must be between -{MAX_ABS_VALUE} and {MAX_ABS_VALUE}."
        state["value"] = new_value
        self._save()
        return f"{state['title']}: {new_value}"

    def web_snapshot(self):
        return dict(self.state)

    def web_apply(self, action, value=None):
        """Control Center actions; reuses the chat handler so rules stay identical. Returns the reply text."""
        if action in ("stop", "reset"):
            args = [action]
        elif action == "start" and isinstance(value, str):
            args = ["start", value]
        elif action == "set" and isinstance(value, int) and not isinstance(value, bool):
            args = ["set", str(value)]
        elif action == "add" and isinstance(value, int) and not isinstance(value, bool) and value:
            args = [f"+{value}" if value > 0 else str(value)]
        else:
            return None
        return self.handle(True, args)

    @commands.command(name="counter")
    async def counter_command(self, ctx):
        args = ctx.message.content.split()[1:]
        is_mod = _is_mod_or_broadcaster(ctx.author)
        if not args:
            now = time.monotonic()
            if now - self.last_read_at < READ_COOLDOWN_SECONDS:
                return
            self.last_read_at = now
        reply = self.handle(is_mod, args)
        if reply:
            await ctx.send(reply)


def prepare(bot):
    if not bot.get_cog("CounterCog"):
        bot.add_cog(CounterCog(bot))
