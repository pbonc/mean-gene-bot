"""Blip: say a short word in chat when a brand-new account or a listed user shows up.

Triggers on chat JOIN (early, but Twitch delivers these unreliably) and on the
user's first message, once per bot run. The list lives in data/blip_users.json
and is edited by hand: {"users": ["name1", "name2"]}. There is no chat command.
"""
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
from twitchio.ext import commands

from bot import twitch_auth

API_BASE = "https://api.twitch.tv/helix"
LIST_FILE = Path(__file__).resolve().parents[2] / "data" / "blip_users.json"
DEFAULT_MESSAGE = "blip"
DEFAULT_MAX_AGE_DAYS = 7.0
LOOKUP_TIMEOUT = aiohttp.ClientTimeout(total=8, connect=3)


def _float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


def load_blip_list(path: Path | None = None) -> set[str]:
    try:
        with open(path or LIST_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return set()
    users = data.get("users") if isinstance(data, dict) else data
    if not isinstance(users, list):
        return set()
    return {str(user).strip().lstrip("@").lower() for user in users if str(user).strip()}


def account_age_days(created_at: str, now: datetime | None = None) -> float | None:
    try:
        created = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return ((now or datetime.now(timezone.utc)) - created).total_seconds() / 86400


class BlipCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._seen: set[str] = set()
        self._list: set[str] = set()
        self._list_mtime = None

    def _current_list(self) -> set[str]:
        try:
            mtime = LIST_FILE.stat().st_mtime
        except OSError:
            mtime = None
        if mtime != self._list_mtime:
            self._list = load_blip_list()
            self._list_mtime = mtime
        return self._list

    async def fetch_created_at(self, login: str) -> str | None:
        headers = twitch_auth.auth_headers()
        if not headers.get("Client-ID") or not twitch_auth.current_token():
            return None
        async with aiohttp.ClientSession(timeout=LOOKUP_TIMEOUT) as session:
            async with session.get(f"{API_BASE}/users", params={"login": login}, headers=headers) as resp:
                if resp.status != 200:
                    return None
                data = (await resp.json()).get("data") or []
        return str(data[0].get("created_at") or "") if data else None

    async def check(self, channel, login: str, exempt: bool = False) -> None:
        login = (login or "").strip().lstrip("@").lower()
        if not login or login in self._seen:
            return
        own = {
            str(getattr(self.bot, "nick", "") or "").lower(),
            (os.getenv("TWITCH_CHANNELS") or "").split(",")[0].strip().lstrip("@").lower(),
        }
        if login in own:
            return

        reason = None
        if login in self._current_list():
            reason = "list"
        elif not exempt:
            max_age = _float_env("BLIP_MAX_ACCOUNT_AGE_DAYS", DEFAULT_MAX_AGE_DAYS)
            self._seen.add(login)
            try:
                age = account_age_days(await self.fetch_created_at(login) or "")
            except Exception as exc:
                logging.warning("[BLIP] Account lookup failed for %s: %s: %s", login, type(exc).__name__, exc)
                age = None
            if age is None:
                self._seen.discard(login)
                return
            if age < max_age:
                reason = f"new account ({age:.1f}d old)"
        if reason is None:
            self._seen.add(login)
            return

        self._seen.add(login)
        logging.info("[BLIP] %s: %s", login, reason)
        await channel.send((os.getenv("BLIP_MESSAGE") or DEFAULT_MESSAGE).strip() or DEFAULT_MESSAGE)

    @commands.Cog.event()
    async def event_join(self, channel, user):
        try:
            await self.check(channel, getattr(user, "name", ""))
        except Exception:
            logging.warning("[BLIP] Join handling failed", exc_info=True)

    @commands.Cog.event()
    async def event_message(self, message):
        try:
            author = getattr(message, "author", None)
            if getattr(message, "echo", False) or not author:
                return
            exempt = any(getattr(author, flag, False) for flag in ("is_mod", "is_vip", "is_broadcaster"))
            await self.check(message.channel, getattr(author, "name", ""), exempt=exempt)
        except Exception:
            logging.warning("[BLIP] Message handling failed", exc_info=True)


def prepare(bot: commands.Bot):
    if not bot.get_cog("BlipCog"):
        bot.add_cog(BlipCog(bot))
