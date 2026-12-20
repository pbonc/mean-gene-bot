import asyncio
import os
import unittest
from unittest.mock import AsyncMock, patch

from bot import twitch_auth
from bot.commands.new_follower_cog import NewFollowerCog


class FakeResponse:
    def __init__(self, status, payload=None):
        self.status = status
        self._payload = payload or {}

    async def json(self):
        return self._payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class FakeSession:
    def __init__(self, follower_statuses):
        self.follower_statuses = list(follower_statuses)
        self.follower_tokens = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def get(self, url, params=None, headers=None):
        if url.endswith("/channels/followers"):
            self.follower_tokens.append(headers["Authorization"])
            status = self.follower_statuses.pop(0)
            return FakeResponse(status, {"data": [{"user_id": "1", "followed_at": "t"}]})
        if url.endswith("/users"):
            return FakeResponse(200, {"data": [{"id": "10"}]})
        return FakeResponse(200, {"user_id": "20"})


class TwitchAuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_live_stats_prefers_broadcaster_token_and_role_keys(self):
        env = {"TWITCH_OAUTH_TOKEN": "bot", "TWITCH_BROADCASTER_OAUTH_TOKEN": "oauth:caster"}
        with patch.dict(os.environ, env):
            self.assertEqual(twitch_auth.live_stats_role(), twitch_auth.BROADCASTER)
            self.assertEqual(twitch_auth.current_token(twitch_auth.BROADCASTER), "caster")
            self.assertEqual(twitch_auth.auth_headers(twitch_auth.BOT)["Authorization"], "Bearer bot")
        with patch.dict(os.environ, {"TWITCH_OAUTH_TOKEN": "bot"}), \
                patch.dict(os.environ, {"TWITCH_BROADCASTER_OAUTH_TOKEN": ""}):
            self.assertEqual(twitch_auth.live_stats_role(), twitch_auth.BOT)

    async def test_refresh_skipped_when_token_already_replaced(self):
        with patch.dict(os.environ, {"TWITCH_OAUTH_TOKEN": "new"}):
            self.assertTrue(await twitch_auth.refresh_access_token(stale_token="old"))

    async def test_ensure_fresh_token_refreshes_only_when_needed(self):
        with patch.object(twitch_auth, "refresh_access_token", AsyncMock(return_value=True)) as refresh:
            with patch.object(twitch_auth, "validate_token", AsyncMock(return_value={"expires_in": 99999})):
                await twitch_auth.ensure_fresh_token()
                refresh.assert_not_awaited()
            with patch.object(twitch_auth, "validate_token", AsyncMock(return_value={"expires_in": 60})):
                await twitch_auth.ensure_fresh_token()
                self.assertEqual(refresh.await_count, 1)
            with patch.object(twitch_auth, "validate_token", AsyncMock(return_value=None)):
                await twitch_auth.ensure_fresh_token()
                self.assertEqual(refresh.await_count, 2)

    async def test_follower_poll_refreshes_and_retries_once_on_401(self):
        cog = NewFollowerCog.__new__(NewFollowerCog)
        cog.broadcaster_id = cog.moderator_id = None
        cog.last_api_warning_at = 0.0
        session = FakeSession([401, 200])

        async def fake_refresh(stale_token=None):
            os.environ["TWITCH_OAUTH_TOKEN"] = "fresh"
            return True

        env = {"TWITCH_CLIENT_ID": "cid", "TWITCH_OAUTH_TOKEN": "stale", "TWITCH_CHANNELS": "chan"}
        with patch.dict(os.environ, env), \
                patch("bot.commands.new_follower_cog.aiohttp.ClientSession", return_value=session), \
                patch.object(twitch_auth, "refresh_access_token", fake_refresh):
            rows = await cog._fetch_recent()
        self.assertEqual(len(rows), 1)
        self.assertEqual(session.follower_tokens, ["Bearer stale", "Bearer fresh"])


if __name__ == "__main__":
    unittest.main()
