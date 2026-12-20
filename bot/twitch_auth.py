"""Shared, non-blocking Twitch token handling.

Tokens expire mid-session, so callers get the live token from here instead of
caching it at import time, and can ask for a refresh when Twitch answers 401.
"""

import asyncio
import logging
import os
import time

import aiohttp
from dotenv import find_dotenv, load_dotenv, set_key

LOGGER = logging.getLogger("twitch_auth")

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
VALIDATE_URL = "https://id.twitch.tv/oauth2/validate"
REFRESH_MARGIN_SECONDS = 900
MIN_REFRESH_INTERVAL_SECONDS = 30
CHECK_INTERVAL_SECONDS = 600
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=12, connect=5)

BOT = "bot"
BROADCASTER = "broadcaster"
_ENV_KEYS = {
    BOT: ("TWITCH_OAUTH_TOKEN", "TWITCH_REFRESH_TOKEN"),
    BROADCASTER: ("TWITCH_BROADCASTER_OAUTH_TOKEN", "TWITCH_BROADCASTER_REFRESH_TOKEN"),
}

_refresh_locks = {}
_last_refresh_attempts = {}
_listeners = []


def normalize_token(token):
    token = str(token or "").strip()
    return token.split(":", 1)[1] if token.casefold().startswith("oauth:") else token


def current_token(role=BOT):
    return normalize_token(os.getenv(_ENV_KEYS[role][0]))


def live_stats_role():
    """Sub totals only work with the broadcaster's own token, so prefer it when configured."""
    return BROADCASTER if current_token(BROADCASTER) else BOT


def auth_headers(role=BOT):
    """Helix headers built from the live token, never a cached import-time copy."""
    return {
        "Client-ID": (os.getenv("TWITCH_CLIENT_ID") or "").strip(),
        "Authorization": f"Bearer {current_token(role)}",
    }


def add_token_listener(callback):
    """Register a callable(new_token) run after each successful refresh."""
    _listeners.append(callback)


async def validate_token(token=None, role=BOT):
    """Return the Twitch validate payload for a token, or None if invalid/unreachable."""
    token = normalize_token(token) or current_token(role)
    if not token:
        return None
    try:
        async with aiohttp.ClientSession(timeout=REQUEST_TIMEOUT) as session:
            async with session.get(VALIDATE_URL, headers={"Authorization": f"OAuth {token}"}) as response:
                if response.status == 200:
                    return await response.json()
                return None
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return None


def _persist(access_token, refresh_token, role=BOT):
    access_key, refresh_key = _ENV_KEYS[role]
    os.environ[access_key] = access_token
    if refresh_token:
        os.environ[refresh_key] = refresh_token
    env_path = find_dotenv(usecwd=True) or ".env"
    try:
        if os.path.exists(env_path):
            set_key(env_path, access_key, access_token)
            if refresh_token:
                set_key(env_path, refresh_key, refresh_token)
    except OSError:
        LOGGER.warning("Could not write refreshed Twitch token to %s", env_path, exc_info=True)


async def refresh_access_token(stale_token=None, role=BOT):
    """Refresh the access token. Returns True if a usable new token is in place.

    Pass the token that just failed; if another caller already replaced it,
    this returns True without a second refresh. Attempts are rate limited.
    """
    lock = _refresh_locks.setdefault(role, asyncio.Lock())

    async with lock:
        if stale_token and current_token(role) != normalize_token(stale_token):
            return True
        last_attempt = _last_refresh_attempts.get(role, 0.0)
        if last_attempt and time.monotonic() - last_attempt < MIN_REFRESH_INTERVAL_SECONDS:
            return False
        _last_refresh_attempts[role] = time.monotonic()

        load_dotenv(override=True)
        client_id = (os.getenv("TWITCH_CLIENT_ID") or "").strip()
        client_secret = (os.getenv("TWITCH_CLIENT_SECRET") or "").strip()
        refresh_token = (os.getenv(_ENV_KEYS[role][1]) or "").strip()
        if not (client_id and client_secret and refresh_token):
            LOGGER.warning("Cannot refresh Twitch token: client id, secret or refresh token missing")
            return False

        data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client_id,
            "client_secret": client_secret,
        }
        try:
            async with aiohttp.ClientSession(timeout=REQUEST_TIMEOUT) as session:
                async with session.post(TOKEN_URL, data=data) as response:
                    if response.status != 200:
                        LOGGER.error("Twitch token refresh failed with HTTP %s", response.status)
                        return False
                    payload = await response.json()
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            LOGGER.error("Twitch token refresh request failed: %s", error)
            return False

        access_token = normalize_token(payload.get("access_token"))
        if not access_token:
            LOGGER.error("Twitch token refresh response had no access token")
            return False

        _persist(access_token, payload.get("refresh_token"), role)
        LOGGER.info("Twitch %s access token refreshed", role)
        for callback in list(_listeners if role == BOT else []):
            try:
                callback(access_token)
            except Exception:
                LOGGER.exception("Twitch token listener failed")
        return True


async def ensure_fresh_token(role=BOT):
    """Refresh now if the token is invalid or close to expiring."""
    payload = await validate_token(role=role)
    if payload is None:
        return await refresh_access_token(stale_token=current_token(role), role=role)
    expires_in = payload.get("expires_in")
    if isinstance(expires_in, int) and 0 < expires_in < REFRESH_MARGIN_SECONDS:
        return await refresh_access_token(stale_token=current_token(role), role=role)
    return True


async def token_maintenance_loop(role=BOT):
    """Keep the token fresh for the whole session."""
    while True:
        try:
            await ensure_fresh_token(role)
        except asyncio.CancelledError:
            raise
        except Exception:
            LOGGER.exception("Twitch %s token maintenance failed", role)
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
