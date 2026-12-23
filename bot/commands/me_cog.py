"""Viewer profile (!me): Twitch follow date and quarters."""

import json
import logging
import os
import tempfile
import time

import aiohttp
from twitchio.ext import commands

from bot import supporter_ledger, twitch_auth
from bot.commands.followage import _format_followed_since


LOGGER = logging.getLogger("me")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
FOLLOW_CACHE_FILE = os.path.join(DATA_DIR, "follow_dates.json")
QUARTERS_FILE = os.path.join(DATA_DIR, "user_quarters.json")
COMMAND_COOLDOWN_SECONDS = 5.0
FOLLOW_RECHECK_SECONDS = 24 * 60 * 60
HELIX = "https://api.twitch.tv/helix"
FOLLOW_TIMEOUT = aiohttp.ClientTimeout(total=8, connect=4)


def _normalize(name):
    return str(name or "").strip().lstrip("@").lower()


class FollowCache:
    """Remembers follow dates for a day so !me does not call Twitch every time."""

    def __init__(self, path=None, clock=time.time):
        self.path = path or FOLLOW_CACHE_FILE
        self.clock = clock
        self.data = {}
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                self.data = loaded
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            LOGGER.exception("Could not read follow cache; starting empty")

    def get(self, login):
        entry = self.data.get(_normalize(login))
        if not entry or self.clock() - entry.get("checked", 0) >= FOLLOW_RECHECK_SECONDS:
            return None
        return entry.get("followed_at", "")

    def set(self, login, followed_at):
        self.data[_normalize(login)] = {"followed_at": followed_at, "checked": self.clock()}
        directory = os.path.dirname(self.path)
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle)
            os.replace(tmp, self.path)
        except OSError:
            LOGGER.exception("Could not save follow cache")
            try:
                os.remove(tmp)
            except OSError:
                pass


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


def format_profile(display_name, quarters, followed_at=None, supporter=()):
    parts = [f"🙋 {display_name}"]
    formatted = _format_followed_since(followed_at) if followed_at else None
    if formatted:
        parts.append(f"💜 Followed {formatted[0]} ({formatted[1]} ago)")
    parts.extend(supporter)
    parts.append(f"💰 {quarters:,} quarters")
    return " • ".join(parts)


async def fetch_followed_at(login, user_id=None):
    """Return the ISO follow timestamp, "" if not following, or None if unknown."""
    role = twitch_auth.live_stats_role()
    headers = twitch_auth.auth_headers(role)
    channel = (os.getenv("TWITCH_CHANNELS") or "").split(",")[0].strip().lstrip("#").lower()
    if not headers or not channel:
        return None
    try:
        async with aiohttp.ClientSession(timeout=FOLLOW_TIMEOUT) as session:
            async def user_id_for(name):
                async with session.get(f"{HELIX}/users", params={"login": name}, headers=headers) as resp:
                    if resp.status != 200:
                        return None
                    rows = (await resp.json()).get("data") or []
                    return str(rows[0]["id"]) if rows else None

            broadcaster_id = await user_id_for(channel)
            user_id = user_id or await user_id_for(login)
            if not broadcaster_id or not user_id:
                return None
            moderator_id = broadcaster_id if role == twitch_auth.BROADCASTER else (os.getenv("TWITCH_BOT_ID") or "").strip()
            params = {"broadcaster_id": broadcaster_id, "moderator_id": moderator_id, "user_id": user_id, "first": 1}
            async with session.get(f"{HELIX}/channels/followers", params=params, headers=headers) as resp:
                if resp.status != 200:
                    return None
                rows = (await resp.json()).get("data") or []
                return rows[0].get("followed_at") or "" if rows else ""
    except (aiohttp.ClientError, ValueError, KeyError):
        LOGGER.warning("Follow date lookup failed for %s", login)
        return None


class MeCog(commands.Cog):
    def __init__(self, bot, cache=None, follow_lookup=fetch_followed_at):
        self.bot = bot
        self.cache = cache or FollowCache()
        self.follow_lookup = follow_lookup
        self._last_use = {}

    async def followed_at(self, login, user_id=None):
        cached = self.cache.get(login)
        if cached is not None:
            return cached
        found = await self.follow_lookup(login, user_id)
        if found is not None:
            self.cache.set(login, found)
        return found

    @commands.command(name="me")
    async def me_command(self, ctx, target: str = None):
        key = _normalize(ctx.author.name)
        now = time.monotonic()
        if now - self._last_use.get(key, -COMMAND_COOLDOWN_SECONDS) < COMMAND_COOLDOWN_SECONDS:
            return
        self._last_use[key] = now
        login = _normalize(target) if target else key
        display = f"@{target.lstrip('@')}" if target else f"@{ctx.author.name}"
        user_id = str(ctx.author.id) if not target and getattr(ctx.author, "id", None) else None
        followed = await self.followed_at(login, user_id)
        await ctx.send(format_profile(display, read_quarters(login), followed, supporter_ledger.ledger.profile(login)))


def prepare(bot):
    if not bot.get_cog("MeCog"):
        bot.add_cog(MeCog(bot))
