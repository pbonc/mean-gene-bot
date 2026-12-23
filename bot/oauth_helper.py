#!/usr/bin/env python3
"""
Twitch OAuth Token Generator for Mean Gene Bot

This script helps you get a new OAuth token for your bot account.
"""

import os
import sys
import webbrowser
from urllib.parse import parse_qs, quote, urlparse

import requests
from dotenv import load_dotenv, set_key

load_dotenv()


def _get_redirect_uri() -> str:
    """Return redirect URI used for Twitch OAuth authorization."""
    redirect_uri = (os.getenv('TWITCH_REDIRECT_URI') or '').strip()
    if redirect_uri:
        return redirect_uri
    # Keep a localhost default, but make it easy to override in .env.
    return 'http://localhost:3000'

def generate_oauth_url(broadcaster=False):
    """Generate the OAuth URL for getting a new token"""
    client_id = os.getenv('TWITCH_CLIENT_ID')
    if not client_id:
        print("❌ TWITCH_CLIENT_ID not found in .env file")
        return
    
    # Scopes needed for the bot
    scopes = ['moderation:read'] if broadcaster else [
        'chat:read',
        'chat:edit', 
        'whispers:read',
        'whispers:edit',
        'moderator:read:followers',
        'moderation:read',
        'channel:moderate',
        'channel:read:subscriptions',
        'bits:read',
        'channel:read:redemptions'
    ]
    
    scope_string = quote(' '.join(scopes))
    redirect_uri_raw = _get_redirect_uri()
    redirect_uri = quote(redirect_uri_raw, safe='')
    
    oauth_url = (
        f"https://id.twitch.tv/oauth2/authorize"
        f"?client_id={client_id}"
        f"&redirect_uri={redirect_uri}"
        f"&response_type=code"
        f"&scope={scope_string}"
        f"&force_verify=true"
    )
    
    print("🔗 OAuth URL Generated!")
    print("=" * 60)
    print(oauth_url)
    print("=" * 60)
    print()
    print(f"Redirect URI in use: {redirect_uri_raw}")
    print("⚠️ This MUST exactly match one OAuth Redirect URL configured in your Twitch app settings.")
    print("⚠️ This is unrelated to Twitch username capitalization (meangenebot vs MeanGeneBot).")
    print("   Twitch Dev Console: https://dev.twitch.tv/console/apps")
    print()
    print("📋 Instructions:")
    print("1. Set TWITCH_REDIRECT_URI in .env to a redirect URL allowed in your Twitch app")
    print("2. Open the URL above while logged into your MEANGENEBOT account")
    print("3. Authorize the application")
    print("4. Copy the 'code' parameter from the redirect URL")
    print("5. Exchange that code for access/refresh tokens")
    print()
    print("🌐 Opening URL in browser...")
    
    try:
        webbrowser.open(oauth_url)
    except Exception as e:
        print(f"Could not open browser: {e}")


def _extract_authorization_code(value):
    candidate = str(value or "").strip()
    if not candidate:
        return ""
    if "://" not in candidate:
        return candidate
    return (parse_qs(urlparse(candidate).query).get("code") or [""])[0]


def exchange_authorization_code(value, broadcaster=False):
    """Exchange a returned code and persist both rotating OAuth tokens."""
    load_dotenv(override=True)
    code = _extract_authorization_code(value)
    client_id = (os.getenv("TWITCH_CLIENT_ID") or "").strip()
    client_secret = (os.getenv("TWITCH_CLIENT_SECRET") or "").strip()
    redirect_uri = _get_redirect_uri()
    if not code:
        return False, "No authorization code was provided."
    if not client_id or not client_secret:
        return False, "TWITCH_CLIENT_ID or TWITCH_CLIENT_SECRET is missing."
    try:
        response = requests.post(
            "https://id.twitch.tv/oauth2/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
            },
            timeout=15,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as error:
        status = getattr(getattr(error, "response", None), "status_code", "unavailable")
        return False, f"Twitch token exchange failed (HTTP {status})."
    access_token = str(payload.get("access_token") or "")
    refresh_token = str(payload.get("refresh_token") or "")
    if not access_token or not refresh_token:
        return False, "Twitch did not return both required tokens."
    access_name = "TWITCH_BROADCASTER_OAUTH_TOKEN" if broadcaster else "TWITCH_OAUTH_TOKEN"
    refresh_name = "TWITCH_BROADCASTER_REFRESH_TOKEN" if broadcaster else "TWITCH_REFRESH_TOKEN"
    set_key(".env", access_name, access_token)
    set_key(".env", refresh_name, refresh_token)
    identity = "broadcaster" if broadcaster else "bot"
    return True, f"OAuth {identity} tokens updated in .env. Restart MeanGeneBot to load them."

def print_quick_fix():
    """Print quick fix options"""
    print("🚀 Quick Fix Options:")
    print()
    print("Option 1 - Use iamdar as bot (EASIEST):")
    print("   Change TWITCH_BOT_ID from 'meangenebot' to 'iamdar' in your .env file")
    print()
    print("Option 2 - Get new token for meangenebot:")
    print("   1. Run: python -m bot.oauth_helper")
    print("   2. Follow the OAuth flow while logged in as meangenebot")
    print("   3. Update TWITCH_OAUTH_TOKEN in your .env file")
    print()
    print("Option 3 - Use existing token but fix identity:")
    print("   Your current token might work if you change the bot ID to match")

if __name__ == "__main__":
    print("Mean Gene Bot - OAuth Helper")
    print("=" * 40)
    
    if len(sys.argv) > 2 and sys.argv[1] in {"exchange", "exchange-broadcaster"}:
        success, message = exchange_authorization_code(
            sys.argv[2], broadcaster=sys.argv[1] == "exchange-broadcaster"
        )
        print(message)
        raise SystemExit(0 if success else 1)
    if len(sys.argv) > 1 and sys.argv[1] in {"url", "url-broadcaster"}:
        generate_oauth_url(broadcaster=sys.argv[1] == "url-broadcaster")
    else:
        print_quick_fix()
        print()
        response = input("Generate OAuth URL? (y/n): ").lower()
        if response in ['y', 'yes']:
            generate_oauth_url()
