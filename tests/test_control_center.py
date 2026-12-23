"""Offline Control Center tests: fake services and ephemeral aiohttp sockets only."""
import ast
import asyncio
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from bot.custom_text_commands import CustomTextCommands
from aiohttp import CookieJar, web
from aiohttp.test_utils import TestClient, TestServer
from bot.control_center import ControlCenterServer, ControlCenterSettings, OwnedStatus, DashboardStatus

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = 'offline-test-password-only'


class SettingsTests(unittest.TestCase):
    def test_loopback_default_and_dedicated_port(self):
        settings = ControlCenterSettings(password=PASSWORD)
        settings.validate()
        self.assertEqual((settings.host, settings.port), ('127.0.0.1', 8090))
        self.assertNotIn(PASSWORD, repr(settings))

    def test_overlay_port_collision_refused(self):
        for port in (8080, 8081, 8082):
            with self.assertRaises(ValueError):
                ControlCenterSettings(port=port).validate_overlay_port('8080')
        ControlCenterSettings().validate_overlay_port('invalid')

    def test_bad_settings_fail_closed(self):
        for host in ('0.0.0.0', '::', '::1', 'localhost', '192.168.1.2', '127.0.0.1.evil'):
            with self.subTest(host=host), self.assertRaises(ValueError):
                ControlCenterServer(ControlCenterSettings(host=host, password=PASSWORD), Mock())
        for password in ('', 'short', ' ' * 20, None, 'a' * 1025):
            with self.subTest(kind=type(password)), self.assertRaises(ValueError):
                ControlCenterServer(ControlCenterSettings(password=password), Mock())
        for port in (0, -1, 65536, True, '8090'):
            with self.assertRaises(ValueError):
                ControlCenterSettings(port=port, password=PASSWORD).validate()

    def test_environment_convention_without_real_environment(self):
        with patch.dict('os.environ', {}, clear=True):
            with self.assertRaises(ValueError):
                ControlCenterSettings.from_env().validate()
        with patch.dict('os.environ', {'CONTROL_CENTER_PORT':'bad'}, clear=True):
            self.assertEqual(ControlCenterSettings.from_env().port, -1)
        with patch.dict('os.environ', {'CONTROL_CENTER_PORT':'8099','CONTROL_CENTER_PASSWORD':PASSWORD}, clear=True):
            settings = ControlCenterSettings.from_env()
            settings.validate()
            self.assertEqual(settings.port, 8099)


class StatusTests(unittest.TestCase):
    def test_typed_selected_serialization(self):
        secret = 'DO-NOT-SERIALIZE'
        twitch = SimpleNamespace(connected_channels=[SimpleNamespace(name='channel_one'), SimpleNamespace(name='<script>')], token=secret)
        other = SimpleNamespace(config={'api_key':secret}, exception=RuntimeError(secret))
        status = OwnedStatus(twitch, other)()
        self.assertIsInstance(status, DashboardStatus)
        payload = json.loads(json.dumps(status.to_dict()))
        self.assertEqual(set(payload), {'schema_version','meangene','channels','services'})
        self.assertEqual(payload['channels'], ['channel_one'])
        self.assertEqual(payload['meangene'], 'unknown')
        self.assertEqual(payload['services'][0]['state'], 'channels_joined')
        self.assertNotIn(secret, json.dumps(payload))
        self.assertNotIn('config', json.dumps(payload))
        for service in status.services:
            self.assertFalse(service.reconnect.supported)
            self.assertTrue(service.reconnect.reason)

    def test_missing_evidence_and_services(self):
        for status in OwnedStatus(object(), object())().services:
            self.assertEqual(status.state, 'unknown')
        for status in OwnedStatus(None, None)().services:
            self.assertEqual(status.state, 'unavailable')

    def test_exception_details_sanitized(self):
        class Broken:
            @property
            def connected_channels(self):
                raise RuntimeError('private failure')
        payload = json.dumps(OwnedStatus(Broken(), None)().to_dict())
        self.assertNotIn('private failure', payload)


class HTTPTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = 10
        self.provider = Mock(return_value=OwnedStatus(None, None)())
        self.server = ControlCenterServer(ControlCenterSettings(password=PASSWORD), self.provider, clock=lambda:self.now)
        self.client = TestClient(TestServer(self.server.app), cookie_jar=CookieJar(unsafe=True))
        await self.client.start_server()
        self.directory = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.directory.cleanup)
        self.command_path = Path(self.directory.name) / 'commands.json'
        self.command_path.write_text(json.dumps({'hello': {'response': 'Before'}, 'other': {'response': 'World'}}))
        self.store = CustomTextCommands(self.command_path)
        self.server.commands = lambda: self.store
        self.headers = {'Host':'127.0.0.1:8090'}
        self.mutation = {**self.headers, 'Origin':'http://127.0.0.1:8090'}

    async def asyncTearDown(self):
        await self.client.close()
        await self.server.close()

    async def login_session(self):
        response = await self.client.get('/control/login', headers=self.headers)
        csrf = re.search(r'data-csrf="([^"]+)"', await response.text())[1]
        cookie = response.cookies[self.server.COOKIE]
        return csrf, cookie

    async def authenticate(self):
        csrf, cookie = await self.login_session()
        response = await self.client.post('/control/login', headers={**self.mutation,'X-CSRF-Token':csrf}, json={'password':PASSWORD})
        self.assertEqual(response.status, 200)
        self.assertNotEqual(response.cookies[self.server.COOKIE].value, cookie.value)
        status = await self.client.get('/control/api/status', headers=self.headers)
        return (await status.json())['csrf']

    async def test_success_and_cookie_security(self):
        _, cookie = await self.login_session()
        self.assertTrue(cookie['httponly'])
        self.assertEqual(cookie['samesite'], 'Strict')
        self.assertEqual(cookie['path'], '/control/')
        self.assertFalse(cookie['secure'])
        # Discard the first pre-login cookie to exercise session rotation afresh.
        self.client.session.cookie_jar.clear()
        csrf = await self.authenticate()
        response = await self.client.get('/control/', headers=self.headers)
        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
        self.assertNotIn(PASSWORD, await response.text())
        self.assertTrue(csrf)

    async def test_failed_authentication(self):
        csrf, _ = await self.login_session()
        response = await self.client.post('/control/login', headers={**self.mutation,'X-CSRF-Token':csrf}, json={'password':'incorrect'})
        self.assertEqual(response.status, 401)
        self.assertFalse(self.server.sessions)

    async def test_malformed_unicode_login_is_bad_request(self):
        csrf, _ = await self.login_session()
        response = await self.client.post('/control/login',
            headers={**self.mutation, 'X-CSRF-Token': csrf}, json={'password': '\ud800'})
        self.assertEqual(response.status, 400)
        self.assertFalse(any(session.authenticated for session in self.server.sessions.values()))

    async def test_oversized_command_payload_preserves_state(self):
        csrf = await self.authenticate()
        live, before = self.store.entries, self.command_path.read_bytes()
        with patch.object(self.store, 'mutate') as mutate:
            response = await self.client.post('/control/api/commands/hello',
                headers={**self.mutation, 'X-CSRF-Token': csrf},
                json={'response': 'x' * 5000, 'revision': self.store.snapshot()['revision']})
            self.assertEqual(response.status, 413)
            mutate.assert_not_called()
        self.assertEqual(self.store.entries, live)
        self.assertEqual(self.command_path.read_bytes(), before)

    async def test_duplicate_origin_and_expired_session_cannot_mutate(self):
        csrf = await self.authenticate()
        body = {'response': 'After', 'revision': self.store.snapshot()['revision']}
        headers = [*self.mutation.items(), ('X-CSRF-Token', csrf),
                   ('Origin', self.server.settings.origin)]
        with patch.object(self.store, 'mutate') as mutate:
            response = await self.client.post('/control/api/commands/hello', headers=headers, json=body)
            self.assertEqual(response.status, 403)
            self.now += 3601
            response = await self.client.post('/control/api/commands/hello',
                headers={**self.mutation, 'X-CSRF-Token': csrf}, json=body)
            self.assertEqual(response.status, 401)
            mutate.assert_not_called()

    async def test_browser_edit_reaches_registered_twitch_callback(self):
        from bot.commands import custom_text_cog
        from tests.test_custom_text_cog import FakeBot
        with patch.object(custom_text_cog, 'COMMAND_FILE', self.command_path):
            cog = custom_text_cog.CustomTextCog(FakeBot())
        self.server.commands = lambda: cog.store
        csrf = await self.authenticate()
        response = await self.client.post('/control/api/commands/hello',
            headers={**self.mutation, 'X-CSRF-Token': csrf},
            json={'response': 'Browser response', 'revision': cog.store.snapshot()['revision']})
        self.assertEqual(response.status, 200)
        ctx = SimpleNamespace(send=AsyncMock())
        await cog.bot.commands['hello']._callback(ctx)
        ctx.send.assert_awaited_once_with('Browser response')

    async def test_protected_content_and_mutations(self):
        for path in ('/control/', '/control/api/status', '/control/assets/dashboard.js', '/control/api/commands'):
            response = await self.client.get(path, headers=self.headers)
            self.assertEqual(response.status, 401)
        browser = await self.client.get('/control/', headers={**self.headers, 'Accept': 'text/html'}, allow_redirects=False)
        self.assertEqual((browser.status, browser.headers['Location']), (302, '/control/login'))
        for path in ('/control/logout','/control/api/reconnect/twitch', '/control/api/commands/hello'):
            response = await self.client.post(path, headers=self.mutation, json={})
            self.assertEqual(response.status, 401)
        self.provider.assert_not_called()

    async def test_login_requires_origin_and_csrf(self):
        csrf, _ = await self.login_session()
        for headers in (self.headers, self.mutation, {**self.mutation,'X-CSRF-Token':'bad'},
                        {**self.headers,'Origin':'http://evil.test','X-CSRF-Token':csrf}):
            response = await self.client.post('/control/login', headers=headers, json={'password':PASSWORD})
            self.assertEqual(response.status, 403)

    async def test_mutation_security_matrix(self):
        csrf = await self.authenticate()
        for path in ('/control/logout','/control/api/reconnect/twitch', '/control/api/reconnect/discord', '/control/api/commands/hello'):
            for origin in (None, 'null', 'http://evil.test', 'http://127.0.0.1:8080', 'http://localhost:8090', 'http://127.0.0.1:8090/'):
                headers = {**self.headers,'X-CSRF-Token':csrf}
                if origin is not None:
                    headers['Origin'] = origin
                response = await self.client.post(path, headers=headers, json={})
                self.assertEqual(response.status, 403)
            for token in ('', 'invalid'):
                response = await self.client.post(path, headers={**self.mutation,'X-CSRF-Token':token}, json={})
                self.assertEqual(response.status, 403)

    async def test_malformed_mutations(self):
        csrf = await self.authenticate()
        headers = {**self.mutation,'X-CSRF-Token':csrf}
        for body in ('not json', '[]', 'null'):
            response = await self.client.post('/control/logout', headers={**headers,'Content-Type':'application/json'}, data=body)
            self.assertEqual(response.status, 400)
        response = await self.client.post('/control/logout', headers=headers, data='{}')
        self.assertEqual(response.status, 400)
        response = await self.client.post('/control/logout', headers=headers, json={'extra':1})
        self.assertEqual(response.status, 400)

    async def test_logout_invalidates_server_session(self):
        csrf = await self.authenticate()
        old = next(key for key, value in self.server.sessions.items() if value.authenticated)
        response = await self.client.post('/control/logout', headers={**self.mutation,'X-CSRF-Token':csrf}, json={})
        self.assertEqual(response.status, 200)
        self.assertNotIn(old, self.server.sessions)
        response = await self.client.get('/control/api/status', headers={**self.headers,'Cookie':f'{self.server.COOKIE}={old}'})
        self.assertEqual(response.status, 401)

    async def test_login_get_does_not_log_out_authenticated_session(self):
        await self.authenticate()
        keys = set(self.server.sessions)
        response = await self.client.get('/control/login', headers=self.headers)
        self.assertEqual(response.status, 200)
        self.assertEqual(keys, set(self.server.sessions))
        response = await self.client.get('/control/api/status', headers=self.headers)
        self.assertEqual(response.status, 200)

    async def test_expiry(self):
        await self.authenticate()
        self.now += 3601
        response = await self.client.get('/control/api/status', headers=self.headers)
        self.assertEqual(response.status, 401)

    async def test_unsupported_reconnect_no_lifecycle_calls(self):
        csrf = await self.authenticate()
        for service in ('twitch','discord'):
            response = await self.client.post('/control/api/reconnect/'+service, headers={**self.mutation,'X-CSRF-Token':csrf}, json={})
            self.assertEqual(response.status, 409)
            self.assertFalse((await response.json())['supported'])
        self.assertEqual(self.provider.call_count, 1)  # Authentication helper's GET only.

    async def test_host_check_and_sanitized_failure(self):
        response = await self.client.get('/control/login', headers={'Host':'evil.test'})
        self.assertEqual(response.status, 403)
        await self.authenticate()
        self.provider.side_effect = RuntimeError('SECRET-EXCEPTION')
        response = await self.client.get('/control/api/status', headers=self.headers)
        self.assertEqual(response.status, 500)
        self.assertNotIn('SECRET-EXCEPTION', await response.text())

    async def test_navigation_and_placeholder_pages(self):
        await self.authenticate()
        response = await self.client.get('/control/', headers=self.headers)
        html = await response.text()
        for destination in ('dashboard','commands','wheel','raffle','audio-media','logs','settings'):
            self.assertIn('href="#'+destination+'"', html)
        response = await self.client.get('/control/assets/dashboard.js', headers=self.headers)
        js = await response.text()
        self.assertIn('Sprint 1 placeholder', js)
        self.assertIn('Read-only', js)
        self.assertIn('button.disabled = true', js)
        self.assertNotIn('innerHTML', js)

    async def test_command_list_search_and_shared_edit(self):
        csrf = await self.authenticate()
        before = self.command_path.read_bytes()
        response = await self.client.get('/control/api/commands?q=WORLD', headers=self.headers)
        data = await response.json()
        self.assertEqual(data['commands'], [{'name': 'other', 'response': 'World'}])
        self.assertEqual(before, self.command_path.read_bytes())
        with patch.object(self.store, 'mutate', wraps=self.store.mutate) as mutate:
            response = await self.client.post('/control/api/commands/hello',
                headers={**self.mutation, 'X-CSRF-Token': csrf},
                json={'response': 'After', 'revision': data['revision']})
            self.assertEqual(response.status, 200)
            mutate.assert_called_once_with('edit', 'hello', 'After', actor='control-center', revision=data['revision'])
        self.assertNotEqual((await response.json())['revision'], data['revision'])
        self.assertEqual(self.store.entries, json.loads(self.command_path.read_text()))
        self.assertEqual(self.store.entries['hello']['response'], 'After')

    async def test_command_invalid_payloads_stale_revision_and_save_failure(self):
        csrf = await self.authenticate()
        headers = {**self.mutation, 'X-CSRF-Token': csrf}
        revision = self.store.snapshot()['revision']
        before = self.command_path.read_bytes()
        live = self.store.entries
        cases = [('hello', {'response': value, 'revision': revision}, 400)
                 for value in (None, 1, '', '  ', 'x' * 401, 'bad\ntext', 'bad\u202etext')]
        cases += [('hello', body, 400) for body in ({}, {'response': 'ok'},
                  {'response': 'ok', 'revision': None}, {'response': 'ok', 'revision': ''},
                  {'response': 'ok', 'revision': revision, 'name': 'renamed'},
                  {'response': 'ok', 'revision': revision, 'action': 'add'})]
        cases += [('hello', {'response': 'ok', 'revision': revision, key: 'forged'}, 400)
                  for key in ('actor', 'updated_by', 'updated_at')]
        cases += [('unknown', {'response': 'ok', 'revision': revision}, 404),
                  ('Bad!', {'response': 'ok', 'revision': revision}, 400),
                  ('hello', {'response': 'ok', 'revision': '0' * 64}, 409)]
        with patch.object(self.store, '_save') as save:
            for name, body, status in cases:
                response = await self.client.post('/control/api/commands/' + name, headers=headers, json=body)
                self.assertEqual(response.status, status, body)
            for body in ('[]', 'null', 'invalid'):
                response = await self.client.post('/control/api/commands/hello',
                    headers={**headers, 'Content-Type': 'application/json'}, data=body)
                self.assertEqual(response.status, 400)
            save.assert_not_called()
        with patch('bot.custom_text_commands.os.replace', side_effect=OSError('SECRET-PATH')):
            response = await self.client.post('/control/api/commands/hello', headers=headers,
                json={'response': 'After', 'revision': revision})
            self.assertEqual(response.status, 503)
            self.assertNotIn('SECRET-PATH', await response.text())
        self.assertEqual(self.store.entries, live)
        self.assertEqual(self.command_path.read_bytes(), before)

    async def test_twitch_edit_invalidates_browser_revision(self):
        from bot.commands.custom_text_cog import CustomTextCog
        csrf = await self.authenticate()
        revision = self.store.snapshot()['revision']
        # Execute the real Twitch callback against the same injected state owner.
        cog = SimpleNamespace(store=self.store, entries=self.store.entries, logger=Mock())
        ctx = SimpleNamespace(author=SimpleNamespace(is_mod=True, name='tester'),
            message=SimpleNamespace(content='!cmd edit hello Twitch'), send=AsyncMock())
        await CustomTextCog.manage_command._callback(cog, ctx)
        headers = {**self.mutation, 'X-CSRF-Token': csrf}
        with patch.object(self.store, '_save') as save:
            response = await self.client.post('/control/api/commands/hello', headers=headers,
                json={'response': 'Browser', 'revision': revision})
            self.assertEqual(response.status, 409)
            save.assert_not_called()
        revision = self.store.snapshot()['revision']
        response = await self.client.post('/control/api/commands/hello', headers=headers,
            json={'response': 'Browser', 'revision': revision})
        self.assertEqual(response.status, 200)

    async def test_command_provider_unavailable_and_overlay_separate(self):
        csrf = await self.authenticate()
        self.server.commands = lambda: None
        response = await self.client.get('/control/api/commands', headers=self.headers)
        self.assertEqual(response.status, 503)
        with patch.object(self.store, 'mutate') as mutate:
            response = await self.client.post('/control/api/commands/hello',
                headers={**self.mutation, 'X-CSRF-Token': csrf},
                json={'response': 'After', 'revision': self.store.snapshot()['revision']})
            self.assertEqual(response.status, 503)
            mutate.assert_not_called()
        for path in ('/wom', '/api/raffle', '/overlay'):
            response = await self.client.get(path, headers=self.headers)
            self.assertEqual(response.status, 401)  # /control/ cookie never goes to overlay paths.
        self.assertTrue(all(route.resource.canonical.startswith('/control/') for route in self.server.app.router.routes()))
        self.assertNotIn('/control/', (ROOT / 'bot/overlay_server.py').read_text())

    async def test_command_ui_contract(self):
        await self.authenticate()
        response = await self.client.get('/control/', headers=self.headers)
        html = await response.text()
        for element in ('command-list', 'command-response', 'command-save', 'command-search', 'commands-refresh'):
            self.assertIn('id="' + element + '"', html)
        js = (ROOT / 'bot/control_static/dashboard.js').read_text()
        for text in ('revision:commandRevision', 'response.status === 409', 'Session expired',
                     'Response saved.', 'commandFailure', 'Latest responses loaded'):
            self.assertIn(text, js)


    async def test_controls_api(self):
        for path in ('/control/api/controls', '/control/api/gamewatch/games'):
            self.assertEqual((await self.client.get(path, headers=self.headers)).status, 401)
        for path in ('/control/api/counter/reset', '/control/api/gamewatch/stop'):
            self.assertEqual((await self.client.post(path, headers=self.mutation, json={})).status, 401)
        csrf = await self.authenticate()
        headers = {**self.mutation, 'X-CSRF-Token': csrf}
        self.assertEqual((await self.client.post('/control/api/counter/reset', headers=headers, json={})).status, 503)
        counter = SimpleNamespace(web_snapshot=Mock(return_value={'title': 'x'}), web_apply=Mock(return_value='x: 1'))
        gamewatch = SimpleNamespace(web_snapshot=Mock(return_value={'watches': []}), web_stop=Mock(return_value=True),
                                    web_start=AsyncMock(return_value=True), web_games=AsyncMock(return_value=[]))
        cogs = {'CounterCog': counter, 'GameWatchCog': gamewatch}
        channel = object()
        bot = SimpleNamespace(get_cog=cogs.get, connected_channels=[channel])
        self.server.command_bot = lambda: bot
        data = await (await self.client.get('/control/api/controls', headers=self.headers)).json()
        self.assertEqual((data['counter'], data['raffle']), ({'title': 'x'}, None))
        response = await self.client.post('/control/api/counter/add', headers=headers, json={'value': 2})
        self.assertEqual(response.status, 200)
        counter.web_apply.assert_called_with('add', 2)
        counter.web_apply.return_value = None
        self.assertEqual((await self.client.post('/control/api/counter/bogus', headers=headers, json={})).status, 400)
        self.assertEqual((await self.client.post('/control/api/counter/add', headers=headers, json={'x': 1})).status, 400)
        self.assertEqual((await self.client.post('/control/api/gamewatch/start', headers=headers, json={'number': 3, 'tts': True})).status, 200)
        gamewatch.web_start.assert_awaited_with(channel, 3, True)
        self.assertEqual((await self.client.post('/control/api/gamewatch/start', headers=headers, json={})).status, 400)
        self.assertEqual((await self.client.post('/control/api/gamewatch/start', headers=headers, json={'number': '3'})).status, 400)
        self.assertEqual((await self.client.post('/control/api/gamewatch/stop', headers=headers, json={})).status, 200)
        gamewatch.web_stop.assert_called_with(None)
        self.assertEqual((await self.client.get('/control/api/gamewatch/games', headers=self.headers)).status, 200)

    async def test_srx_api_security_and_actions(self):
        for path in ('/control/api/srx', '/control/api/srx/search'):
            self.assertEqual((await self.client.get(path, headers=self.headers)).status, 401)
        self.assertEqual((await self.client.post('/control/api/srx/skip', headers=self.mutation, json={})).status, 401)
        csrf = await self.authenticate()
        self.assertEqual((await self.client.get('/control/api/srx', headers=self.headers)).status, 503)
        cog = SimpleNamespace(web_snapshot=Mock(return_value={'queue': []}),
                              web_control=AsyncMock(return_value=(True, 'Done.')),
                              manager=SimpleNamespace(playlist_cache=[{'number': 7, 'title': 'Hello', 'artist': 'Adele'}],
                                                      is_song_in_queue=lambda s: None, is_song_on_cooldown=lambda s: False,
                                                      splice=SimpleNamespace(pool={})))
        bot = SimpleNamespace(get_cog=lambda name: cog if name == 'SongRequestCog' else None, connected_channels=[])
        self.server.command_bot = lambda: bot
        self.assertEqual((await (await self.client.get('/control/api/srx', headers=self.headers)).json()), {'queue': []})
        found = await (await self.client.get('/control/api/srx/search?q=adele', headers=self.headers)).json()
        self.assertEqual(found['results'][0]['number'], 7)
        headers = {**self.mutation, 'X-CSRF-Token': csrf}
        response = await self.client.post('/control/api/srx/skip', headers=headers, json={})
        self.assertEqual(response.status, 200)
        cog.web_control.assert_awaited_with('skip', None, None, None)
        self.assertEqual((await self.client.post('/control/api/srx/skip', headers=headers, json={'evil': 1})).status, 400)

    async def test_playlists_api(self):
        self.assertEqual((await self.client.get('/control/api/playlists', headers=self.headers)).status, 401)
        self.assertEqual((await self.client.post('/control/api/playlists/play', headers=self.mutation, json={})).status, 401)
        csrf = await self.authenticate()
        self.assertEqual((await self.client.get('/control/api/playlists', headers=self.headers)).status, 503)
        cog = SimpleNamespace(playlists_snapshot=Mock(return_value={'playlists': [], 'active': None}),
                              web_playlist=AsyncMock(return_value=(True, 'Done.')))
        self.server.command_bot = lambda: SimpleNamespace(get_cog=lambda n: cog, connected_channels=[])
        self.assertEqual((await self.client.get('/control/api/playlists', headers=self.headers)).status, 200)
        headers = {**self.mutation, 'X-CSRF-Token': csrf}
        response = await self.client.post('/control/api/playlists/add', headers=headers, json={'code': 'met', 'number': 3})
        self.assertEqual(response.status, 200)
        cog.web_playlist.assert_awaited_with('add', 'met', None, 3, None, None)
        self.assertEqual((await self.client.post('/control/api/playlists/add', headers=headers, json={'evil': 1})).status, 400)
        self.assertEqual((await self.client.get('/control/assets/playlists.js', headers=self.headers)).status, 200)

    async def test_health_and_logs_api(self):
        for path in ('/control/api/health', '/control/api/logs'):
            self.assertEqual((await self.client.get(path, headers=self.headers)).status, 401)
        await self.authenticate()
        import tempfile
        self.server.log_dir = Path(tempfile.mkdtemp())
        (self.server.log_dir / 'bot_1.log').write_text('2026-01-01 10:00:00,1 ERROR oops password=hunter2hunter2\n', encoding='utf-8')
        health = await (await self.client.get('/control/api/health', headers=self.headers)).json()
        self.assertEqual(health['problems']['errors'], 1)
        self.assertIn('eventsub', health)
        logs = await (await self.client.get('/control/api/logs?level=error', headers=self.headers)).json()
        self.assertEqual(len(logs['entries']), 1)
        self.assertNotIn('hunter2hunter2', logs['entries'][0]['message'])
        self.assertEqual((await self.client.get('/control/assets/panels.js', headers=self.headers)).status, 200)


class ControlLogsTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / 'bot_20260101_000000.log').write_text(
            '2026-01-01 10:00:00,100 INFO started\n'
            '2026-01-01 10:00:01,100 WARNING Fetch failed after 3 tries\n'
            '2026-01-01 10:00:02,100 WARNING Fetch failed after 5 tries\n'
            '2026-01-01 10:00:03,100 ERROR boom token=abcdef1234567890\nTraceback line\n', encoding='utf-8')

    def test_filter_mask_and_tracebacks(self):
        from bot import control_logs
        data = control_logs.read_logs(self.dir, 'error')
        self.assertEqual(len(data['entries']), 1)
        self.assertIn('Traceback line', data['entries'][0]['message'])
        self.assertNotIn('abcdef1234567890', data['entries'][0]['message'])
        self.assertEqual(len(control_logs.read_logs(self.dir, 'all', 'fetch')['entries']), 2)

    def test_problem_grouping(self):
        from bot import control_logs
        summary = control_logs.summarise_problems(self.dir)
        self.assertEqual((summary['errors'], summary['warnings']), (1, 2))
        self.assertEqual(summary['groups'][0]['count'], 2)

    def test_missing_directory(self):
        from bot import control_logs
        self.assertIsNone(control_logs.read_logs(self.dir / 'nope')['file'])


class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_specific_disabled_diagnostics_from_real_startup_branch(self):
        tree = ast.parse((ROOT / 'bot/main.py').read_text(encoding='utf-8'))
        branch = next(n for n in ast.walk(tree) if isinstance(n, ast.Try)
                      and 'settings.validate_overlay_port' in ast.unparse(n)
                      and any(isinstance(h.type, ast.Name) and h.type.id == 'ValueError' for h in n.handlers))
        branch.orelse = []  # Exercise only validation/disabled logging, never startup.
        for settings, reason in (
            (ControlCenterSettings(host='private-host', password=PASSWORD), 'loopback'),
            (ControlCenterSettings(port=-1, password=PASSWORD), 'port'),
            (ControlCenterSettings(password=''), 'missing'),
            (ControlCenterSettings(password='short-secret'), 'authentication'),
            (ControlCenterSettings(password=' ' * 20), 'whitespace'),
            (ControlCenterSettings(port=8081, password=PASSWORD), 'overlay')):
            logger = Mock()
            exec(compile(ast.Module(body=[branch], type_ignores=[]), 'offline_validation', 'exec'),
                 {'settings': settings, 'logging': logger, 'os': SimpleNamespace(getenv=lambda *args: '8080')})
            logger.warning.assert_called_once()
            args = logger.warning.call_args.args
            message = args[0] % args[1:]
            self.assertIn(reason, message)
            for secret in (PASSWORD, 'short-secret', 'private-host'):
                self.assertNotIn(secret, message)

    async def test_start_close_and_repeat(self):
        server = ControlCenterServer(ControlCenterSettings(password=PASSWORD), Mock())
        runner = SimpleNamespace(setup=AsyncMock(), cleanup=AsyncMock())
        site = SimpleNamespace(start=AsyncMock())
        with patch('bot.control_center.web.AppRunner', return_value=runner), patch('bot.control_center.web.TCPSite', return_value=site) as factory:
            with self.assertLogs("bot.control_center", level="INFO") as logs:
                await server.start()
            self.assertIn("http://127.0.0.1:8090/control/", " ".join(logs.output))
            self.assertNotIn(PASSWORD, " ".join(logs.output))
            factory.assert_called_once_with(runner,'127.0.0.1',8090)
            with self.assertRaises(RuntimeError):
                await server.start()
            await server.close()
            await server.close()
        runner.cleanup.assert_awaited_once()
        self.assertIsNone(server.runner)

    async def test_partial_startup_original_failure_survives_cleanup(self):
        for stage in ('setup','bind'):
            for cleanup_fails in (False, True):
                server = ControlCenterServer(ControlCenterSettings(password=PASSWORD), Mock())
                original = OSError('startup')
                runner = SimpleNamespace(setup=AsyncMock(side_effect=original if stage=='setup' else None), cleanup=AsyncMock(side_effect=RuntimeError('cleanup') if cleanup_fails else None))
                site = SimpleNamespace(start=AsyncMock(side_effect=original if stage=='bind' else None))
                with patch('bot.control_center.web.AppRunner', return_value=runner), patch('bot.control_center.web.TCPSite', return_value=site):
                    with self.assertRaises(OSError) as caught:
                        await server.start()
                self.assertIs(caught.exception, original)
                runner.cleanup.assert_awaited_once()
                self.assertIsNone(server.runner)

    async def test_real_ephemeral_listener_closes(self):
        server = ControlCenterServer(ControlCenterSettings(password=PASSWORD), Mock())
        real_site = web.TCPSite
        sites = []
        def ephemeral(runner, host, port):
            site = real_site(runner, host, 0)
            sites.append(site)
            return site
        with patch('bot.control_center.web.TCPSite', side_effect=ephemeral):
            await server.start()
        runner = server.runner
        self.assertTrue(runner.addresses)
        await server.close()
        self.assertFalse(runner.addresses)
        self.assertFalse(runner.sites)

    async def test_cancellation_during_setup(self):
        server = ControlCenterServer(ControlCenterSettings(password=PASSWORD), Mock())
        runner = SimpleNamespace(setup=AsyncMock(side_effect=asyncio.CancelledError), cleanup=AsyncMock())
        with patch('bot.control_center.web.AppRunner', return_value=runner):
            with self.assertRaises(asyncio.CancelledError):
                await server.start()
        runner.cleanup.assert_awaited_once()

    async def test_composition_root_executes_owned_injection_and_cleanup(self):
        await self.exercise_root_failure(False)

    async def test_composition_root_cleans_center_after_later_startup_failure(self):
        await self.exercise_root_failure(True)

    async def exercise_root_failure(self, after_center):
        # Extract the real main body; replace every runtime boundary before execution.
        tree = ast.parse((ROOT/'bot/main.py').read_text(encoding='utf-8'))
        main = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name=='main')
        # Execute from resource initialization through the outer cleanup guard.
        index = next(i for i,n in enumerate(main.body) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='overlay_task' for t in n.targets))
        main.body = main.body[index:]
        original = OSError('offline bind failure')
        center = SimpleNamespace(start=AsyncMock(side_effect=None if after_center else original), close=AsyncMock(side_effect=RuntimeError('cleanup failure')))
        bot = SimpleNamespace(get_cog=Mock(return_value=SimpleNamespace(store=object())), close=AsyncMock())
        bot.ticker_cycle_task = Mock(side_effect=original)
        async def overlay():
            await asyncio.Event().wait()
        factory = Mock(return_value=center)
        ns = dict(asyncio=asyncio, logging=Mock(), os=SimpleNamespace(getenv=lambda key, default:default), start_overlay_server_resilient=overlay,
                  create_bot=Mock(return_value=bot),
                                    DISCORD_AVAILABLE=False, ControlCenterSettings=SimpleNamespace(from_env=lambda:ControlCenterSettings(password=PASSWORD)),
                  ControlCenterServer=factory, OwnedStatus=OwnedStatus)
        exec(compile(ast.Module(body=[main],type_ignores=[]),'offline_main','exec'),ns)
        with self.assertRaises(OSError) as caught:
            await ns['main']()
        self.assertIs(caught.exception, original)
        factory.assert_called_once()
        self.assertIs(factory.call_args.kwargs["commands"](), bot.get_cog.return_value.store)
        bot.get_cog.assert_called_once_with("CustomTextCog")
        adapter = factory.call_args.args[1]
        self.assertIs(adapter.twitch, bot)
        center.close.assert_awaited_once()
        bot.close.assert_awaited_once()
        ns['create_bot'].assert_called_once()


if __name__ == '__main__':
    unittest.main()
