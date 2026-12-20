"""Overlay composition tests using real aiohttp assembly and no listening sockets."""
import ast
import asyncio
import json
import os
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import web
from aiohttp.test_utils import make_mocked_request
from bot import overlay_server as overlay


class AssemblyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        await overlay.shutdown()

    async def test_default_routes_and_assets(self):
        with patch.object(web, 'AppRunner') as runner:
            app = overlay.create_overlay_app()
        self.assertIsInstance(app, web.Application)
        self.assertFalse(app.frozen)
        runner.assert_not_called()
        self.assertFalse(overlay._background_tasks)
        paths = {r.resource.canonical for r in app.router.routes()}
        expected = {'/ws', '/', '/afk', '/cards', '/raffle', '/giveaway', '/as', '/anime', '/ag', '/nfl', '/nba', '/nhl', '/mlb', '/wheel', '/battle', '/rpg-micro', '/rpg-battle', '/grid', '/bittleships', '/wom', '/wotwom', '/fishing', '/fishing-afk', '/election-central', '/tetris', '/api/cards', '/api/raffle', '/api/coup', '/api/wotwom/inventory', '/api/wotwom/auth/start', '/api/wotwom/auth/callback', '/api/wotwom/auth/status', '/api/wotwom/results', '/api/wotwom/sold'}
        for prefix, directory in [('/gifs', overlay.GIFS_DIR), ('/cards', overlay.CARDS_DIR)] + [(prefix, os.path.join(overlay.STATIC_DIR, directory)) for prefix, directory in [('/rpg-micro-assets', 'rpg_micro'), ('/rpg-battle-assets', 'rpg_battle'), ('/bittleships_audio', 'bittleships_audio'), ('/wom_audio', 'wom_audio'), ('/fishing-assets', 'fishing')]]:
            if os.path.isdir(directory):
                expected.add(prefix)
        self.assertEqual(paths, expected)
        for path in ('/', '/afk', '/wheel'):
            request = make_mocked_request('GET', path, app=app)
            match = await app.router.resolve(request)
            self.assertIsInstance(await match.handler(request), web.FileResponse)

    async def test_http_and_independent_websocket_extension(self):
        app = overlay.create_overlay_app()
        async def http(request):
            return web.json_response({'synthetic': True})
        async def websocket(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            await ws.send_json({'synthetic': 'connected'})
            await ws.close()
            return ws
        app.router.add_get('/synthetic', http)
        app.router.add_get('/synthetic/ws', websocket)
        request = make_mocked_request('GET', '/synthetic', app=app)
        match = await app.router.resolve(request)
        self.assertEqual(json.loads((await match.handler(request)).text), {'synthetic': True})
        request = make_mocked_request('GET', '/synthetic/ws', app=app)
        match = await app.router.resolve(request)
        self.assertIs(match.handler, websocket)
        ws = Mock(spec=web.WebSocketResponse)
        ws.prepare = AsyncMock()
        ws.send_json = AsyncMock()
        ws.close = AsyncMock()
        with patch.object(web, 'WebSocketResponse', return_value=ws), patch.object(overlay, 'websocket_handler', side_effect=AssertionError('central dispatch')):
            self.assertIs(await match.handler(request), ws)
        ws.prepare.assert_awaited_once_with(request)
        ws.send_json.assert_awaited_once_with({'synthetic': 'connected'})
        with self.assertRaises(RuntimeError):
            app.router.add_get('/synthetic/ws', websocket)
        self.assertIsNone(overlay._runner)
        self.assertFalse(overlay._background_tasks)

    async def test_assembly_failure_has_no_ownership(self):
        with patch.object(overlay, 'create_overlay_app', side_effect=ValueError('invalid registration')), patch.object(web, 'AppRunner') as runner:
            with self.assertRaises(ValueError):
                await overlay.start_overlay_server()
        runner.assert_not_called()
        self.assertIsNone(overlay._runner)
        self.assertFalse(overlay._background_tasks)

    async def test_real_runner_reuses_prepared_app_through_main_retry_and_cancel(self):
        tree = ast.parse(Path('bot/main.py').read_text(encoding='utf-8'))
        resilient = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == 'start_overlay_server_resilient')
        app = overlay.create_overlay_app()
        factory = Mock(return_value=app)
        ns = dict(create_overlay_app=factory, start_overlay_server=overlay.start_overlay_server, os=os)
        exec(compile(ast.Module(body=[resilient], type_ignores=[]), 'offline_composition', 'exec'), ns)
        entered = asyncio.Event()
        runners = []
        real_runner = web.AppRunner
        class RecordingRunner(real_runner):
            def __init__(self, app):
                super().__init__(app)
                self.cleanup_count = 0

            async def cleanup(self):
                self.cleanup_count += 1
                await super().cleanup()

        def make_runner(prepared):
            self.assertIs(prepared, app)
            runner = RecordingRunner(prepared)
            runners.append(runner)
            return runner
        attempts = []
        async def bind(site):
            attempts.append(site._port)
            if len(attempts) == 1:
                raise OSError(10048, 'occupied')
            entered.set()
        async def idle():
            await asyncio.Event().wait()
        with patch.dict(os.environ, {'OVERLAY_HOST': '127.0.0.1', 'OVERLAY_PORT': '19000'}), patch.object(web, 'AppRunner', side_effect=make_runner), patch.object(web.TCPSite, 'start', bind), patch.object(overlay, 'as_overlay_task', idle), patch.object(overlay, 'rpg_state_task', idle):
            task = asyncio.create_task(ns['start_overlay_server_resilient']())
            try:
                await asyncio.wait_for(entered.wait(), 2)
                self.assertEqual(len(overlay._background_tasks), 2)
            finally:
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
        factory.assert_called_once_with()
        self.assertEqual(attempts, [19000, 19001])
        for runner in runners:
            self.assertEqual(runner.cleanup_count, 1)
        self.assertIsNone(overlay._runner)
        self.assertFalse(overlay._background_tasks)
