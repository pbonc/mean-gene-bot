"""Leaderboard of moderators responsible for currently active permanent bans."""

from __future__ import annotations

import asyncio
import logging
import os
from collections import Counter

import aiohttp
from dotenv import set_key
from twitchio.ext import commands


API_BASE = "https://api.twitch.tv/helix"
POLL_SECONDS = 30
LOGGER = logging.getLogger("modbans")


def _normalize_token(value: str) -> str:
    token = str(value or "").strip()
    return token.split(":", 1)[1] if token.casefold().startswith("oauth:") else token


def tabulate_permanent_bans(bans: list[dict]) -> list[tuple[str, int]]:
    """Count only permanent bans, sorted by count then moderator name."""
    counts = Counter()
    display_names: dict[str, str] = {}
    for ban in bans:
        if str(ban.get("expires_at") or "").strip():
            continue
        name = str(
            ban.get("moderator_name")
            or ban.get("moderator_login")
            or "Unknown moderator"
        ).strip()
        key = name.casefold()
        counts[key] += 1
        display_names.setdefault(key, name)
    return sorted(
        ((display_names[key], count) for key, count in counts.items()),
        key=lambda item: (-item[1], item[0].casefold()),
    )


def format_leaderboard(rows: list[tuple[str, int]], total: int, limit: int = 10) -> str:
    if not rows:
        return "Mod Bans: Twitch currently reports no active permanent bans."
    entries = [f"{index}. {name} — {count}" for index, (name, count) in enumerate(rows[:limit], 1)]
    suffix = "ban" if total == 1 else "bans"
    return f"Mod Bans ({total} active permanent {suffix}): " + " | ".join(entries)


class ModBansCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.broadcaster_id = ""
        self.rows: list[tuple[str, int]] = []
        self.total = 0
        self.last_error = ""
        self._authorization_failed = False
        self._known_ban_ids: set[str] | None = None
        self._refresh_lock = asyncio.Lock()
        self._task = bot.loop.create_task(self._monitor())

    def cog_unload(self):
        if self._task and not self._task.done():
            self._task.cancel()

    async def _resolve_broadcaster(self, session, headers) -> bool:
        if self.broadcaster_id:
            return True
        login = (os.getenv("TWITCH_CHANNELS") or "").split(",")[0].strip().lstrip("@").lower()
        if not login:
            self.last_error = "TWITCH_CHANNELS is not configured."
            return False
        async with session.get(f"{API_BASE}/users", params={"login": login}, headers=headers) as response:
            payload = await response.json(content_type=None)
            if response.status != 200 or not payload.get("data"):
                self._authorization_failed = response.status == 401
                self.last_error = f"Could not resolve the Twitch channel (HTTP {response.status})."
                return False
        self.broadcaster_id = str(payload["data"][0]["id"])
        return True

    async def _fetch_all(self, session, headers) -> list[dict] | None:
        bans: list[dict] = []
        cursor = ""
        while True:
            params = {"broadcaster_id": self.broadcaster_id, "first": 100}
            if cursor:
                params["after"] = cursor
            async with session.get(
                f"{API_BASE}/moderation/banned", params=params, headers=headers
            ) as response:
                payload = await response.json(content_type=None)
                if response.status != 200:
                    self._authorization_failed = response.status == 401
                    message = str(payload.get("message") or "Twitch API request failed")
                    if response.status in {401, 403}:
                        self.last_error = (
                            "Broadcaster authorization needs moderation:read; reauthorize iAmDar."
                        )
                    else:
                        self.last_error = f"Twitch ban lookup failed (HTTP {response.status}: {message})."
                    return None
            bans.extend(payload.get("data") or [])
            cursor = str((payload.get("pagination") or {}).get("cursor") or "")
            if not cursor:
                return bans

    async def _refresh_broadcaster_token(self, session) -> str:
        refresh_token = (os.getenv("TWITCH_BROADCASTER_REFRESH_TOKEN") or "").strip()
        client_id = (os.getenv("TWITCH_CLIENT_ID") or "").strip()
        client_secret = (os.getenv("TWITCH_CLIENT_SECRET") or "").strip()
        if not refresh_token or not client_id or not client_secret:
            return ""
        async with session.post(
            "https://id.twitch.tv/oauth2/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
                "client_secret": client_secret,
            },
        ) as response:
            payload = await response.json(content_type=None)
            if response.status != 200:
                LOGGER.warning("Broadcaster token refresh failed with Twitch HTTP %s", response.status)
                return ""
        access_token = str(payload.get("access_token") or "")
        rotated_refresh = str(payload.get("refresh_token") or "")
        if not access_token or not rotated_refresh:
            return ""
        os.environ["TWITCH_BROADCASTER_OAUTH_TOKEN"] = access_token
        os.environ["TWITCH_BROADCASTER_REFRESH_TOKEN"] = rotated_refresh
        await asyncio.to_thread(set_key, ".env", "TWITCH_BROADCASTER_OAUTH_TOKEN", access_token)
        await asyncio.to_thread(set_key, ".env", "TWITCH_BROADCASTER_REFRESH_TOKEN", rotated_refresh)
        LOGGER.info("Refreshed Twitch broadcaster token for mod-ban statistics")
        return access_token

    async def refresh(self) -> bool:
        async with self._refresh_lock:
            client_id = (os.getenv("TWITCH_CLIENT_ID") or "").strip()
            token = _normalize_token(os.getenv("TWITCH_BROADCASTER_OAUTH_TOKEN"))
            if not client_id or not token:
                self.last_error = (
                    "Broadcaster authorization is not configured; authorize iAmDar "
                    "with moderation:read."
                )
                return False
            headers = {"Client-ID": client_id, "Authorization": f"Bearer {token}"}
            timeout = aiohttp.ClientTimeout(total=20, connect=5)
            try:
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    self._authorization_failed = False
                    if not await self._resolve_broadcaster(session, headers):
                        bans = None
                    else:
                        bans = await self._fetch_all(session, headers)
                    if bans is None and self._authorization_failed:
                        token = await self._refresh_broadcaster_token(session)
                        if token:
                            headers["Authorization"] = f"Bearer {token}"
                            self.broadcaster_id = ""
                            self._authorization_failed = False
                            if await self._resolve_broadcaster(session, headers):
                                bans = await self._fetch_all(session, headers)
            except (aiohttp.ClientError, asyncio.TimeoutError) as error:
                self.last_error = "Twitch ban lookup is temporarily unavailable."
                LOGGER.warning("Ban-list refresh failed: %s", error)
                return False
            if bans is None:
                return False

            permanent = [ban for ban in bans if not str(ban.get("expires_at") or "").strip()]
            ban_ids = {str(ban.get("user_id") or "") for ban in permanent if ban.get("user_id")}
            if self._known_ban_ids is not None:
                new_count = len(ban_ids - self._known_ban_ids)
                if new_count:
                    LOGGER.info("Detected %s new active permanent Twitch ban(s)", new_count)
            self._known_ban_ids = ban_ids
            self.rows = tabulate_permanent_bans(bans)
            self.total = len(permanent)
            self.last_error = ""
            return True

    async def _monitor(self):
        await self.bot.wait_for_ready()
        while True:
            try:
                await self.refresh()
            except asyncio.CancelledError:
                raise
            except Exception:
                LOGGER.exception("Unexpected ban-list monitor failure")
            await asyncio.sleep(POLL_SECONDS)

    @commands.command(name="modbans")
    async def modbans(self, ctx):
        # Refresh on demand as well as in the background, so the displayed list is current.
        if not await self.refresh():
            await ctx.send(f"Mod Bans unavailable: {self.last_error}"[:500])
            return
        await ctx.send(format_leaderboard(self.rows, self.total)[:500])


def prepare(bot):
    if not bot.get_cog("ModBansCog"):
        bot.add_cog(ModBansCog(bot))
