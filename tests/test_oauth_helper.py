import unittest
from unittest.mock import call, patch

from bot.oauth_helper import _extract_authorization_code, exchange_authorization_code


class OAuthHelperTests(unittest.TestCase):
    def test_extracts_code_from_redirect_or_plain_value(self):
        self.assertEqual("abc123", _extract_authorization_code("abc123"))
        self.assertEqual(
            "abc 123",
            _extract_authorization_code("http://localhost:3000/?code=abc%20123&scope=chat"),
        )

    @patch("bot.oauth_helper.set_key")
    @patch("bot.oauth_helper.requests.post")
    @patch.dict(
        "os.environ",
        {
            "TWITCH_CLIENT_ID": "client",
            "TWITCH_CLIENT_SECRET": "secret",
            "TWITCH_REDIRECT_URI": "http://localhost:3000",
        },
        clear=False,
    )
    def test_exchange_persists_access_and_refresh_tokens(self, post, set_key):
        response = post.return_value
        response.raise_for_status.return_value = None
        response.json.return_value = {"access_token": "access", "refresh_token": "refresh"}
        success, _ = exchange_authorization_code("code-value")
        self.assertTrue(success)
        self.assertEqual(
            [
                call(".env", "TWITCH_OAUTH_TOKEN", "access"),
                call(".env", "TWITCH_REFRESH_TOKEN", "refresh"),
            ],
            set_key.call_args_list,
        )

    @patch("bot.oauth_helper.set_key")
    @patch("bot.oauth_helper.requests.post")
    @patch.dict(
        "os.environ",
        {
            "TWITCH_CLIENT_ID": "client",
            "TWITCH_CLIENT_SECRET": "secret",
            "TWITCH_REDIRECT_URI": "http://localhost",
        },
        clear=False,
    )
    def test_broadcaster_exchange_does_not_replace_chat_token(self, post, set_key):
        response = post.return_value
        response.raise_for_status.return_value = None
        response.json.return_value = {"access_token": "broadcast", "refresh_token": "refresh"}
        success, _ = exchange_authorization_code("code-value", broadcaster=True)
        self.assertTrue(success)
        self.assertEqual(
            [
                call(".env", "TWITCH_BROADCASTER_OAUTH_TOKEN", "broadcast"),
                call(".env", "TWITCH_BROADCASTER_REFRESH_TOKEN", "refresh"),
            ],
            set_key.call_args_list,
        )


if __name__ == "__main__":
    unittest.main()
