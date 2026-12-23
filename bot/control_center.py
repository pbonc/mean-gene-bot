"""Local authenticated operator surface; no runtime service construction."""
from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, field
import hashlib
import hmac
import logging
import os
from pathlib import Path
import re
import secrets
import time
from typing import Callable, Literal

from aiohttp import web
from bot.custom_text_commands import CommandError
from bot.command_inventory import registered_inventory, matches


@dataclass(frozen=True)
class ControlCenterSettings:
    host: str = "127.0.0.1"
    port: int = 8090
    password: str = field(default="", repr=False)

    @classmethod
    def from_env(cls):
        try:
            port = int(os.getenv("CONTROL_CENTER_PORT", "8090"))
        except ValueError:
            port = -1
        return cls(os.getenv("CONTROL_CENTER_HOST", "127.0.0.1"), port,
                   os.getenv("CONTROL_CENTER_PASSWORD", ""))

    def validate(self):
        if self.host != "127.0.0.1":
            raise ValueError("Control Center requires the 127.0.0.1 loopback literal")
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("Invalid Control Center port")
        if not self.password:
            raise ValueError("Control Center authentication password is missing")
        if not isinstance(self.password, str) or not 16 <= len(self.password) <= 1024:
            raise ValueError("Control Center authentication password must be 16-1024 characters")
        if self.password.isspace():
            raise ValueError("Control Center authentication password cannot be whitespace only")

    def validate_overlay_port(self, configured_port: str):
        try:
            base = int(configured_port.strip() or "8080")
        except ValueError:
            base = 8080
        if self.port in (base, base + 1, base + 2):
            raise ValueError("Control Center port overlaps the overlay listener range")

    @property
    def origin(self):
        return f"http://{self.host}:{self.port}"


State = Literal["unknown", "unavailable", "channels_joined"]


@dataclass(frozen=True)
class ReconnectStatus:
    supported: bool = False
    reason: str = "No safe isolated manual reconnect is established."


@dataclass(frozen=True)
class ServiceStatus:
    name: str
    state: State
    detail: str
    reconnect: ReconnectStatus | None = None


@dataclass(frozen=True)
class DashboardStatus:
    meangene: Literal["unknown"]
    channels: tuple[str, ...]
    services: tuple[ServiceStatus, ...]
    schema_version: int = 1

    def to_dict(self):
        return asdict(self)


class OwnedStatus:
    """Read only verified channel evidence; existence never means healthy."""
    def __init__(self, twitch, discord):
        self.twitch, self.discord = twitch, discord

    def __call__(self) -> DashboardStatus:
        channels = ()
        try:
            channels = tuple(sorted({c.name for c in self.twitch.connected_channels
                                     if isinstance(c.name, str) and re.fullmatch(r"[A-Za-z0-9_]{1,25}", c.name)}))
        except Exception:
            pass
        return DashboardStatus("unknown", channels, (
            ServiceStatus("Twitch", "channels_joined" if channels else "unknown" if self.twitch is not None else "unavailable",
                          "Joined channels observed; this is not a health check." if channels else "No current joined-channel evidence.", ReconnectStatus()),
            ServiceStatus("Discord", "unknown" if self.discord is not None else "unavailable", "No verified live health signal is exposed by this adapter.", ReconnectStatus()),
        ))


@dataclass
class Session:
    csrf: str
    expires: float
    authenticated: bool = False


class ControlCenterServer:
    COOKIE = "meangene_control"
    PREFIX = "/control/"

    def __init__(self, settings: ControlCenterSettings, status: Callable[[], DashboardStatus], *, clock=time.monotonic, commands=lambda: None, command_bot=lambda: None, log_dir=None):
        settings.validate()
        self.settings = settings
        self._password_digest = hashlib.sha256(settings.password.encode()).digest()
        self.status = status
        self.commands = commands
        self.command_bot = command_bot
        self.log_dir = log_dir or Path(__file__).resolve().parents[1] / "logs"
        self.started_at = time.time()
        self.clock = clock
        self.sessions: dict[str, Session] = {}
        self.runner = None
        self._lock = asyncio.Lock()
        self.app = web.Application(middlewares=[self._security], client_max_size=4096)
        self.app.router.add_get("/control/login", self.login_page)
        self.app.router.add_post("/control/login", self.login)
        self.app.router.add_post("/control/logout", self.logout)
        self.app.router.add_get("/control/", self.dashboard)
        self.app.router.add_get("/control/api/status", self.get_status)
        self.app.router.add_get("/control/api/commands", self.get_commands)
        self.app.router.add_post("/control/api/commands", self.create_command)
        self.app.router.add_post("/control/api/commands/{name}", self.edit_command)
        self.app.router.add_post("/control/api/reconnect/{service}", self.reconnect)
        self.app.router.add_get("/control/api/health", self.get_health)
        self.app.router.add_get("/control/api/logs", self.get_logs)
        self.app.router.add_get("/control/api/srx", self.get_srx)
        self.app.router.add_get("/control/api/controls", self.get_controls)
        self.app.router.add_post("/control/api/counter/{action}", self.counter_action)
        self.app.router.add_get("/control/api/gamewatch/games", self.gamewatch_games)
        self.app.router.add_post("/control/api/gamewatch/{action}", self.gamewatch_action)
        self.app.router.add_get("/control/api/srx/search", self.search_srx)
        self.app.router.add_get("/control/api/playlists", self.get_playlists)
        self.app.router.add_post("/control/api/playlists/{action}", self.playlist_action)
        self.app.router.add_post("/control/api/srx/{action}", self.srx_action)
        self.app.router.add_get("/control/assets/{asset}", self.asset)

    def _session(self, request):
        now = self.clock()
        for key in tuple(self.sessions):
            if self.sessions[key].expires <= now:
                del self.sessions[key]
        return self.sessions.get(request.cookies.get(self.COOKIE, ""))

    @web.middleware
    async def _security(self, request, handler):
        try:
            if request.host != f"{self.settings.host}:{self.settings.port}":
                raise web.HTTPForbidden()
            session = self._session(request)
            public = request.path == "/control/login" or request.path in {"/control/assets/login.js", "/control/assets/style.css"}
            if not public and (session is None or not session.authenticated):
                if request.method == "GET" and request.path == "/control/" and "text/html" in request.headers.get("Accept", ""):
                    raise web.HTTPFound("/control/login")
                raise web.HTTPUnauthorized()
            if request.method not in {"GET", "HEAD"}:
                if request.method != "POST" or request.headers.getall("Origin", []) != [self.settings.origin]:
                    raise web.HTTPForbidden()
                csrf = request.headers.get("X-CSRF-Token", "")
                if session is None or not csrf.isascii() or not hmac.compare_digest(csrf, session.csrf):
                    raise web.HTTPForbidden()
                if request.content_type != "application/json":
                    raise web.HTTPBadRequest()
                try:
                    body = await request.json()
                except web.HTTPRequestEntityTooLarge:
                    raise
                except Exception:
                    raise web.HTTPBadRequest() from None
                if not isinstance(body, dict):
                    raise web.HTTPBadRequest()
                request["body"] = body
            response = await handler(request)
        except web.HTTPFound as redirect:
            response = web.HTTPFound(redirect.location)
        except web.HTTPException as error:
            response = web.json_response({"error": "Request rejected"}, status=error.status)
        except Exception:
            response = web.json_response({"error": "Control Center unavailable"}, status=500)
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"})
        return response

    def _new_session(self, response, *, authenticated=False):
        if len(self.sessions) >= 512:
            raise web.HTTPServiceUnavailable()
        key = secrets.token_urlsafe(32)
        session = Session(secrets.token_urlsafe(32), self.clock() + (3600 if authenticated else 300), authenticated)
        self.sessions[key] = session
        response.set_cookie(self.COOKIE, key, httponly=True, samesite="Strict", secure=False,
                            path=self.PREFIX, max_age=3600 if authenticated else 300)
        return session

    async def login_page(self, request):
        existing = self._session(request)
        if existing is not None and existing.authenticated:
            return web.Response(text='<a href="/control/">Open Control Center</a>', content_type="text/html")
        response = web.Response(content_type="text/html")
        session = existing or self._new_session(response)
        response.text = (Path(__file__).with_name("control_static") / "login.html").read_text(encoding="utf-8").replace("CSRF_VALUE", session.csrf)
        return response

    async def login(self, request):
        body = request["body"]
        password = body.get("password")
        if set(body) != {"password"} or not isinstance(password, str) or len(password) > 1024:
            raise web.HTTPBadRequest()
        try:
            digest = hashlib.sha256(password.encode()).digest()
        except UnicodeEncodeError:
            raise web.HTTPBadRequest() from None
        if not hmac.compare_digest(digest, self._password_digest):
            self.sessions.pop(request.cookies.get(self.COOKIE, ""), None)
            raise web.HTTPUnauthorized()
        self.sessions.pop(request.cookies.get(self.COOKIE, ""), None)
        response = web.json_response({"ok": True})
        self._new_session(response, authenticated=True)
        return response

    async def logout(self, request):
        if request["body"]:
            raise web.HTTPBadRequest()
        self.sessions.pop(request.cookies.get(self.COOKIE, ""), None)
        response = web.json_response({"ok": True})
        response.del_cookie(self.COOKIE, path=self.PREFIX)
        return response

    async def dashboard(self, request):
        return web.Response(text=(Path(__file__).with_name("control_static") / "index.html").read_text(encoding="utf-8"), content_type="text/html")

    async def get_status(self, request):
        return web.json_response({"status": self.status().to_dict(), "csrf": self._session(request).csrf})

    async def get_commands(self, request):
        store = self.commands()
        if store is None:
            return web.json_response({"error": "Custom commands unavailable."}, status=503)
        query = request.query.get("q", "")
        registered = registered_inventory(self.command_bot())
        inventory = [dict(row, aliases=[], owner=None, category="Custom Text", kind="custom", editable=True)
                     for row in store.snapshot()["commands"]] + (registered or [])
        return web.json_response({**store.snapshot(query),
                                  "inventory": [row for row in inventory if matches(row, query)],
                                  "registry_available": registered is not None,
                                  "csrf": self._session(request).csrf})

    async def create_command(self, request):
        body = request["body"]
        if set(body) != {"name", "response", "revision"} or body["revision"] is None:
            return web.json_response({"error": "Supply name, response and revision only."}, status=400)
        if registered_inventory(self.command_bot()) is None:
            return web.json_response({"error": "Registered commands unavailable. Refresh before creating."}, status=503)
        return await self._mutate_command(request, "add", body["name"])

    async def edit_command(self, request):
        body = request["body"]
        if set(body) != {"response", "revision"} or body["revision"] is None:
            return web.json_response({"error": "Supply response and revision only. Command names cannot be changed or created here."}, status=400)
        return await self._mutate_command(request, "edit", request.match_info["name"])

    async def _mutate_command(self, request, action, name):
        body = request["body"]
        store = self.commands()
        if store is None:
            return web.json_response({"error": "Custom commands unavailable."}, status=503)
        try:
            result = store.mutate(action, name, body["response"],
                                  actor="control-center", revision=body["revision"])
        except CommandError as error:
            status = {"missing": 404, "conflict": 409, "persistence": 503}.get(error.code, 400)
            message = "Custom command was not found." if error.code == "missing" else str(error)
            return web.json_response({"error": message, "code": error.code}, status=status)
        return web.json_response({"ok": True, "revision": result["revision"]})

    async def reconnect(self, request):
        if request["body"]:
            raise web.HTTPBadRequest()
        if request.match_info["service"] not in {"twitch", "discord"}:
            raise web.HTTPNotFound()
        return web.json_response({"error": "Reconnect unsupported", "supported": False}, status=409)

    async def get_health(self, request):
        from bot import live_stats, control_logs
        bot = self.command_bot()
        music = getattr(bot, "song_manager", None)
        music_info = None
        if music is not None:
            music_info = {"playing": bool(getattr(music, "is_playing", False)),
                          "paused": bool(getattr(music, "is_paused", False)),
                          "queued": len(getattr(music, "current_queue", []) or [])}
        return web.json_response({
            "uptime_seconds": int(time.time() - self.started_at),
            "eventsub": live_stats.status_snapshot(),
            "music": music_info,
            "problems": control_logs.summarise_problems(self.log_dir),
        })

    async def get_logs(self, request):
        from bot import control_logs
        try:
            limit = int(request.query.get("limit", "200"))
        except ValueError:
            limit = 200
        data = control_logs.read_logs(self.log_dir, request.query.get("level", "all"),
                                      request.query.get("q", "")[:100], limit)
        return web.json_response(data)

    def _srx_cog(self):
        bot = self.command_bot()
        return bot.get_cog("SongRequestCog") if bot is not None else None

    async def get_srx(self, request):
        cog = self._srx_cog()
        if cog is None:
            return web.json_response({"error": "SRX unavailable."}, status=503)
        return web.json_response(cog.web_snapshot())

    async def search_srx(self, request):
        cog = self._srx_cog()
        if cog is None:
            return web.json_response({"error": "SRX unavailable."}, status=503)
        needle = request.query.get("q", "").strip().lower()[:60]
        rows = []
        if needle:
            for song in cog.manager.playlist_cache:
                if needle in f"{song.get('title','')} {song.get('artist','')} {song.get('number')}".lower():
                    manager = cog.manager
                    rows.append({"number": song.get("number"), "title": song.get("title"), "artist": song.get("artist"),
                                 "queued": bool(manager.is_song_in_queue(song)),
                                 "cooldown": bool(manager.is_song_on_cooldown(song)),
                                 "splice": song.get("number") in manager.splice.pool})
                    if len(rows) >= 25:
                        break
        return web.json_response({"results": rows})

    async def get_playlists(self, request):
        cog = self._srx_cog()
        if cog is None:
            return web.json_response({"error": "SRX unavailable."}, status=503)
        return web.json_response(cog.playlists_snapshot())

    async def playlist_action(self, request):
        cog = self._srx_cog()
        if cog is None:
            return web.json_response({"error": "SRX unavailable."}, status=503)
        body = request["body"]
        if not set(body) <= {"code", "name", "number", "offset"}:
            return web.json_response({"error": "Unexpected fields."}, status=400)
        channels = list(getattr(self.command_bot(), "connected_channels", None) or [])
        ok, message = await cog.web_playlist(request.match_info["action"], body.get("code"), body.get("name"),
                                             body.get("number"), body.get("offset"), channels[0] if channels else None)
        logging.info("[CONTROL CENTER] playlist %s %s -> %s", request.match_info["action"], body, message)
        return web.json_response({"ok": ok, "message": message, "state": cog.playlists_snapshot()}, status=200 if ok else 409)

    async def srx_action(self, request):
        cog = self._srx_cog()
        if cog is None:
            return web.json_response({"error": "SRX unavailable."}, status=503)
        body = request["body"]
        if not set(body) <= {"number", "index"}:
            return web.json_response({"error": "Unexpected fields."}, status=400)
        channels = list(getattr(self.command_bot(), "connected_channels", None) or [])
        ok, message = await cog.web_control(request.match_info["action"], body.get("number"), body.get("index"),
                                            channels[0] if channels else None)
        logging.info("[CONTROL CENTER] srx %s %s -> %s", request.match_info["action"], body, message)
        return web.json_response({"ok": ok, "message": message, "state": cog.web_snapshot()}, status=200 if ok else 409)

    def _cog(self, name):
        bot = self.command_bot()
        return bot.get_cog(name) if bot is not None else None

    async def get_controls(self, request):
        out = {}
        for key, name in (("counter", "CounterCog"), ("raffle", "RaffleCog"), ("gamewatch", "GameWatchCog")):
            cog = self._cog(name)
            out[key] = cog.web_snapshot() if cog is not None else None
        return web.json_response(out)

    async def counter_action(self, request):
        cog = self._cog("CounterCog")
        if cog is None:
            return web.json_response({"error": "Counter unavailable."}, status=503)
        body = request["body"]
        if not set(body) <= {"value"}:
            return web.json_response({"error": "Unexpected fields."}, status=400)
        reply = cog.web_apply(request.match_info["action"], body.get("value"))
        if reply is None:
            return web.json_response({"error": "Invalid counter action."}, status=400)
        logging.info("[CONTROL CENTER] counter %s %s -> %s", request.match_info["action"], body, reply)
        return web.json_response({"ok": True, "message": reply, "state": cog.web_snapshot()})

    async def gamewatch_games(self, request):
        cog = self._cog("GameWatchCog")
        if cog is None:
            return web.json_response({"error": "GameWatch unavailable."}, status=503)
        try:
            return web.json_response({"games": await cog.web_games()})
        except Exception as error:
            logging.warning("[CONTROL CENTER] GameWatch list failed: %s", type(error).__name__)
            return web.json_response({"error": "Sports service unreachable."}, status=502)

    async def gamewatch_action(self, request):
        cog = self._cog("GameWatchCog")
        if cog is None:
            return web.json_response({"error": "GameWatch unavailable."}, status=503)
        action, body = request.match_info["action"], request["body"]
        number = body.get("number")
        if not set(body) <= {"number", "tts"} or (number is not None and (not isinstance(number, int) or isinstance(number, bool))):
            return web.json_response({"error": "Invalid fields."}, status=400)
        if action == "stop":
            ok = cog.web_stop(number)
        elif action == "start" and number is not None:
            channels = list(getattr(self.command_bot(), "connected_channels", None) or [])
            if not channels:
                return web.json_response({"error": "No Twitch channel is connected."}, status=409)
            ok = await cog.web_start(channels[0], number, body.get("tts"))
        else:
            return web.json_response({"error": "Invalid action."}, status=400)
        logging.info("[CONTROL CENTER] gamewatch %s %s -> %s", action, body, ok)
        return web.json_response({"ok": ok, "message": "Done." if ok else "Not available; refresh the list.",
                                  "state": cog.web_snapshot()}, status=200 if ok else 409)

    async def asset(self, request):
        name = request.match_info["asset"]
        if name not in {"style.css", "login.js", "dashboard.js", "panels.js", "srx.js", "playlists.js", "controls.js"}:
            raise web.HTTPNotFound()
        return web.Response(text=(Path(__file__).with_name("control_static") / name).read_text(encoding="utf-8"),
                            content_type="text/css" if name.endswith("css") else "text/javascript")

    async def start(self):
        async with self._lock:
            if self.runner is not None:
                raise RuntimeError("Control Center already started")
            runner = web.AppRunner(self.app, access_log=None)
            try:
                await runner.setup()
                await web.TCPSite(runner, self.settings.host, self.settings.port).start()
            except BaseException:
                try:
                    await runner.cleanup()
                except BaseException:
                    pass  # Preserve the original setup/bind/cancellation failure.
                raise
            self.runner = runner
            logging.getLogger(__name__).info("[CONTROL CENTER] Listening at %s/control/", self.settings.origin)

    async def close(self):
        async with self._lock:
            self.sessions.clear()
            if self.runner is not None:
                runner, self.runner = self.runner, None
                await runner.cleanup()
