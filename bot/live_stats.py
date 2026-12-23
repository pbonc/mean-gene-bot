"""Live Twitch channel stats (subs, sub points, followers) via EventSub + Helix.

EventSub WebSocket pushes sub/follow events within about a second; Helix
`/subscriptions` supplies authoritative totals and sub points. Values are kept
in memory and persisted to data/live_stats.json. Readers get a value only while
it is fresh, so callers can fall back to the Streamlabels label files.
"""

import asyncio
import json
import logging
import os
import time
from pathlib import Path

import aiohttp

from bot import supporter_ledger, twitch_auth

LOGGER = logging.getLogger("live_stats")

HELIX = "https://api.twitch.tv/helix"
EVENTSUB_URL = "wss://eventsub.wss.twitch.tv/ws"
STATE_FILE = Path(__file__).resolve().parents[1] / "data" / "live_stats.json"
TOTALS_DEBOUNCE_SECONDS = 5
SAFETY_REFRESH_SECONDS = 300
MAX_AGE_SECONDS = 1800
RECONNECT_MAX_BACKOFF = 120
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=12, connect=5)

SUBSCRIPTIONS = (
    ("channel.subscribe", "1", False),
    ("channel.subscription.message", "1", False),
    ("channel.subscription.gift", "1", False),
    ("channel.cheer", "1", False),
    ("channel.follow", "2", True),
)

_state = {}

# Read-only snapshot for the Control Center health page.
status = {"connected": False, "subscriptions": {}, "last_message": None, "last_error": None}


def status_snapshot():
    return {**status, "subscriptions": dict(status["subscriptions"])}


def _load_state():
    global _state
    try:
        with STATE_FILE.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        _state = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        _state = {}


def _save_state():
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temporary = STATE_FILE.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as handle:
            json.dump(_state, handle)
        os.replace(temporary, STATE_FILE)
    except OSError:
        LOGGER.warning("Could not persist live stats", exc_info=True)


def set_value(key, value):
    if value is None or value == "":
        return
    _state[key] = {"value": str(value), "at": time.time()}
    _save_state()


def get(key, max_age=MAX_AGE_SECONDS):
    """Return a live value as text, or None if missing or stale."""
    entry = _state.get(key)
    if not isinstance(entry, dict):
        return None
    try:
        if time.time() - float(entry.get("at", 0)) > max_age:
            return None
    except (TypeError, ValueError):
        return None
    return entry.get("value")


def apply_event(sub_type, event, message_id=None):
    """Update state from an EventSub notification. Returns True if totals should refresh."""
    name = str(event.get("user_name") or event.get("user_login") or "").strip()
    if sub_type == "channel.cheer":
        supporter_ledger.ledger.record_cheer(event, message_id)
        return False
    if sub_type == "channel.subscription.gift":
        supporter_ledger.ledger.record_gift(event, message_id)
        return True
    if sub_type == "channel.subscription.message":
        supporter_ledger.ledger.record_sub(event, message_id)
    if sub_type == "channel.subscribe":
        supporter_ledger.ledger.record_sub(event, message_id)
    if sub_type in ("channel.subscribe", "channel.subscription.message"):
        if name:
            set_value("latest_sub", name)
        return True
    if sub_type == "channel.follow":
        if name:
            set_value("latest_follower", name)
        current = get("follower_count", max_age=10**9)
        if current is not None and str(current).isdigit():
            set_value("follower_count", int(current) + 1)
        return False
    return False


class LiveStats:
    def __init__(self):
        self.broadcaster_id = None
        self.user_id = None
        self.role = twitch_auth.live_stats_role()
        self.subs_supported = True
        self._totals_task = None

    async def _resolve_ids(self, session):
        if self.broadcaster_id and self.user_id:
            return True
        channel = (os.getenv("TWITCH_CHANNELS") or "").split(",")[0].strip().lstrip("@").lower()
        if not channel:
            return False
        headers = twitch_auth.auth_headers(self.role)
        async with session.get(f"{HELIX}/users", params={"login": channel}, headers=headers) as response:
            if response.status != 200:
                return False
            users = (await response.json()).get("data") or []
        async with session.get(
            "https://id.twitch.tv/oauth2/validate",
            headers={"Authorization": f"OAuth {twitch_auth.current_token(self.role)}"},
        ) as response:
            if response.status != 200:
                return False
            self.user_id = str((await response.json()).get("user_id") or "")
        self.broadcaster_id = str((users[0] if users else {}).get("id") or "")
        return bool(self.broadcaster_id and self.user_id)

    async def refresh_totals(self):
        """Fetch sub total, sub points and follower total from Helix."""
        try:
            async with aiohttp.ClientSession(timeout=REQUEST_TIMEOUT) as session:
                if not await self._resolve_ids(session):
                    return
                headers = twitch_auth.auth_headers(self.role)
                if self.subs_supported:
                    params = {"broadcaster_id": self.broadcaster_id, "first": 1}
                    async with session.get(f"{HELIX}/subscriptions", params=params, headers=headers) as response:
                        if response.status == 200:
                            data = await response.json()
                            set_value("sub_total", data.get("total"))
                            set_value("sub_points", data.get("points"))
                        elif response.status in (401, 403):
                            if response.status == 401:
                                await twitch_auth.refresh_access_token(
                                    stale_token=twitch_auth.current_token(self.role), role=self.role
                                )
                            else:
                                self.subs_supported = False
                                LOGGER.warning(
                                    "Sub totals need a broadcaster token with channel:read:subscriptions; "
                                    "falling back to label files"
                                )
                params = {"broadcaster_id": self.broadcaster_id, "moderator_id": self.user_id, "first": 1}
                async with session.get(f"{HELIX}/channels/followers", params=params, headers=headers) as response:
                    if response.status == 200:
                        data = await response.json()
                        set_value("follower_count", data.get("total"))
                        rows = data.get("data") or []
                        if rows:
                            set_value("latest_follower", rows[0].get("user_name"))
        except (aiohttp.ClientError, asyncio.TimeoutError):
            LOGGER.debug("Live stats totals refresh failed", exc_info=True)

    async def refresh_bits(self):
        """Seed the ledger from Twitch's all-time bits leaderboard (needs bits:read)."""
        try:
            async with aiohttp.ClientSession(timeout=REQUEST_TIMEOUT) as session:
                if not await self._resolve_ids(session):
                    return
                headers = twitch_auth.auth_headers(self.role)
                async with session.get(
                    f"{HELIX}/bits/leaderboard", params={"count": 100, "period": "all"}, headers=headers
                ) as response:
                    if response.status == 200:
                        supporter_ledger.ledger.seed_bits((await response.json()).get("data") or [])
                    else:
                        LOGGER.debug("Bits leaderboard unavailable: HTTP %s", response.status)
        except (aiohttp.ClientError, asyncio.TimeoutError):
            LOGGER.debug("Bits leaderboard refresh failed", exc_info=True)

    def _schedule_totals(self):
        if self._totals_task and not self._totals_task.done():
            return

        async def _later():
            await asyncio.sleep(TOTALS_DEBOUNCE_SECONDS)
            await self.refresh_totals()

        self._totals_task = asyncio.ensure_future(_later())

    async def _subscribe(self, session, session_id):
        headers = dict(twitch_auth.auth_headers(self.role), **{"Content-Type": "application/json"})
        for sub_type, version, needs_moderator in SUBSCRIPTIONS:
            condition = {"broadcaster_user_id": self.broadcaster_id}
            if needs_moderator:
                condition["moderator_user_id"] = self.user_id
            body = {
                "type": sub_type,
                "version": version,
                "condition": condition,
                "transport": {"method": "websocket", "session_id": session_id},
            }
            async with session.post(f"{HELIX}/eventsub/subscriptions", json=body, headers=headers) as response:
                if response.status not in (200, 202):
                    LOGGER.warning("EventSub %s subscribe failed: HTTP %s", sub_type, response.status)
                    status["subscriptions"][sub_type] = f"HTTP {response.status}"
                else:
                    status["subscriptions"][sub_type] = "ok"

    async def _handle_message(self, session, message, state):
        meta = message.get("metadata") or {}
        payload = message.get("payload") or {}
        kind = meta.get("message_type")
        status["connected"] = True
        status["last_message"] = time.time()
        if kind == "session_welcome":
            info = payload.get("session") or {}
            state["keepalive"] = int(info.get("keepalive_timeout_seconds") or 10)
            if not state.get("subscribed"):
                await self._subscribe(session, info.get("id"))
                state["subscribed"] = True
                await self.refresh_totals()
        elif kind == "notification":
            sub_type = (payload.get("subscription") or {}).get("type")
            if apply_event(sub_type, payload.get("event") or {}, meta.get("message_id")):
                self._schedule_totals()
        elif kind == "session_reconnect":
            return (payload.get("session") or {}).get("reconnect_url")
        elif kind == "revocation":
            LOGGER.warning("EventSub subscription revoked: %s", (payload.get("subscription") or {}).get("type"))
            state["subscribed"] = False
            return EVENTSUB_URL
        return None

    async def _run_connection(self, session, url, subscribed):
        state = {"keepalive": 10, "subscribed": subscribed}
        async with session.ws_connect(url) as ws:
            while True:
                timeout = state["keepalive"] + 10
                message = await asyncio.wait_for(ws.receive(), timeout=timeout)
                if message.type != aiohttp.WSMsgType.TEXT:
                    return EVENTSUB_URL, False
                next_url = await self._handle_message(session, json.loads(message.data), state)
                if next_url:
                    return next_url, state["subscribed"] and next_url != EVENTSUB_URL

    async def run(self):
        """Run forever: connect, handle events, reconnect with backoff."""
        _load_state()
        backoff = 5
        url, subscribed = EVENTSUB_URL, False
        while True:
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=10)) as session:
                    if not await self._resolve_ids(session):
                        raise RuntimeError("could not resolve Twitch ids")
                    url, subscribed = await self._run_connection(session, url, subscribed)
                backoff = 5
            except asyncio.CancelledError:
                raise
            except Exception as error:
                LOGGER.warning("EventSub connection problem (%s); retrying in %ss", error, backoff)
                status["connected"] = False
                status["last_error"] = str(error)[:200]
                url, subscribed = EVENTSUB_URL, False
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, RECONNECT_MAX_BACKOFF)


async def periodic_refresh_loop(live):
    """Safety net in case an event is missed."""
    cycles = 0
    while True:
        await live.refresh_totals()
        if cycles % 12 == 0:
            await live.refresh_bits()
        cycles += 1
        await asyncio.sleep(SAFETY_REFRESH_SECONDS)
