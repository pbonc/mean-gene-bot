"""Viewer profile (!me): watch streaks, first-seen date, and quarters.

Streams are detected from chat activity: a message arriving after a long
silence in the channel starts a new session. A viewer's streak is the number
of consecutive sessions in which they chatted.
"""

import json
import logging
import os
import tempfile
import time
from datetime import datetime, timezone

from twitchio.ext import commands


LOGGER = logging.getLogger("me")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
PROFILE_FILE = os.path.join(DATA_DIR, "viewer_profiles.json")
QUARTERS_FILE = os.path.join(DATA_DIR, "user_quarters.json")
SESSION_GAP_SECONDS = 4 * 60 * 60
SAVE_INTERVAL_SECONDS = 30.0
COMMAND_COOLDOWN_SECONDS = 5.0


def _normalize(name):
    return str(name or "").strip().lstrip("@").lower()


class ProfileStore:
    def __init__(self, path=None, clock=time.time):
        self.path = path or PROFILE_FILE
        self.clock = clock
        self.data = {"session": 0, "last_message_ts": 0.0, "users": {}}
        self._dirty = False
        self._last_save = 0.0
        self._load()

    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict) and isinstance(loaded.get("users"), dict):
                self.data.update(loaded)
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            LOGGER.exception("Could not read viewer profiles; starting empty")

    def save(self):
        directory = os.path.dirname(self.path)
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle)
            os.replace(tmp, self.path)
        except OSError:
            LOGGER.exception("Could not save viewer profiles")
            try:
                os.remove(tmp)
            except OSError:
                pass
            return
        self._dirty = False
        self._last_save = self.clock()

    def record_message(self, login):
        login = _normalize(login)
        if not login:
            return
        now = self.clock()
        new_session = (
            self.data["session"] == 0
            or now - float(self.data["last_message_ts"]) >= SESSION_GAP_SECONDS
        )
        if new_session:
            self.data["session"] += 1
        self.data["last_message_ts"] = now
        session = self.data["session"]

        user = self.data["users"].setdefault(
            login,
            {"first_seen": now, "messages": 0, "streak": 0, "best_streak": 0,
             "last_session": 0, "sessions": 0},
        )
        user["messages"] += 1
        if user["last_session"] != session:
            user["streak"] = user["streak"] + 1 if user["last_session"] == session - 1 else 1
            user["best_streak"] = max(user["best_streak"], user["streak"])
            user["last_session"] = session
            user["sessions"] += 1
            new_session = True
        self._dirty = True
        if new_session or now - self._last_save >= SAVE_INTERVAL_SECONDS:
            self.save()

    def flush(self):
        if self._dirty:
            self.save()

    def profile(self, login):
        user = self.data["users"].get(_normalize(login))
        if not user:
            return None
        session = self.data["session"]
        streak = user["streak"] if user["last_session"] >= session - 1 else 0
        return {**user, "streak": streak}


def read_quarters(login, path=None):
    try:
        with open(path or QUARTERS_FILE, "r", encoding="utf-8") as handle:
            balances = json.load(handle)
    except (OSError, ValueError):
        return 0
    login = _normalize(login)
    total = 0
    for key, value in balances.items():
        if _normalize(key.replace("\\", "")) == login and isinstance(value, int):
            total += value
    return total


def format_profile(display_name, profile, quarters):
    if not profile:
        return f"{display_name}: no profile yet. Chat during a stream to start a streak!"
    since = datetime.fromtimestamp(profile["first_seen"], timezone.utc).strftime("%b %Y")
    return (
        f"🙋 {display_name} • 🔥 Streak: {profile['streak']} stream(s) "
        f"(best {profile['best_streak']}) • 🕒 Since {since} • "
        f"💬 {profile['messages']:,} messages • 💰 {quarters:,} quarters"
    )


class MeCog(commands.Cog):
    def __init__(self, bot, store=None):
        self.bot = bot
        self.store = store or ProfileStore()
        self._last_use = {}

    @commands.Cog.event()
    async def event_message(self, message):
        author = getattr(message, "author", None)
        if getattr(message, "echo", False) or author is None:
            return
        try:
            self.store.record_message(getattr(author, "name", ""))
        except Exception:
            LOGGER.exception("Profile update failed")

    @commands.command(name="me")
    async def me_command(self, ctx, target: str = None):
        key = _normalize(ctx.author.name)
        now = time.monotonic()
        if now - self._last_use.get(key, -COMMAND_COOLDOWN_SECONDS) < COMMAND_COOLDOWN_SECONDS:
            return
        self._last_use[key] = now
        login = _normalize(target) if target else key
        display = f"@{target.lstrip('@')}" if target else f"@{ctx.author.name}"
        await ctx.send(format_profile(display, self.store.profile(login), read_quarters(login)))

    def cog_unload(self):
        self.store.flush()


def prepare(bot):
    if not bot.get_cog("MeCog"):
        bot.add_cog(MeCog(bot))
