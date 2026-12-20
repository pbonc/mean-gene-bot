"""Socket-free registry and authenticated request tests."""
import ast
from functools import wraps
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace, MethodType
import unittest
from unittest.mock import patch
from aiohttp.test_utils import make_mocked_request
from twitchio.ext import commands
from bot.command_inventory import registered_inventory, matches
from bot.control_center import ControlCenterServer, ControlCenterSettings, Session
from bot.commands.custom_text_cog import CustomTextCog
from tests.test_custom_text_cog import FakeBot


async def callback(ctx):
    pass


class InventoryTests(unittest.TestCase):
    def test_classification_precedence_and_misleading_names(self):
        cases = [
            ('bot.commands.song_cog', 'SongCog.song', 'SFX', 'Songs/Media'),
            ('bot.commands.song_request_simple', 'SongRequestCog.srx', 'SFX', 'Songs/Media'),
            ('bot.commands.tts_cog', 'TtsCog.tts', 'SFX', 'Songs/Media'),
            ('bot.commands.media_overlay', 'MediaOverlayCog.randomsfx', 'Songs/Media', 'SFX'),
            ('bot.commands.media_overlay', 'MediaOverlayCog.play', 'SFX', 'SFX'),
            ('unknown.module', 'MediaOverlayCog.randomsfx', 'SFX', 'Other'),
            (None, 'Bot.yt_command', 'SFX', 'Other'),
            ('bot.main', 'Bot.other', 'SFX', 'Other'),
            ('bot.commands.media_overlay', 'MediaOverlayCog.play', [], 'Songs/Media'),
        ]
        for module, identity, marker, expected in cases:
            for name in ('song', 'randomsfx', 'yt', 'unrelated'):
                with self.subTest(module=module, identity=identity, marker=marker, name=name):
                    command = SimpleNamespace(name=name, aliases=['sfx', 'song'],
                        cog=SimpleNamespace(name='MisleadingSongCog'), _inventory_category=marker,
                        _callback=SimpleNamespace(__module__=module, __qualname__=identity))
                    row = registered_inventory(SimpleNamespace(commands={name: command}))[0]
                    self.assertEqual(row['category'], expected)
                    self.assertEqual(row['owner'], 'MisleadingSongCog')
                    self.assertEqual(set(row), {'name', 'aliases', 'owner', 'category', 'kind', 'editable'})
                    command._custom_text_command = True
                    self.assertEqual(registered_inventory(SimpleNamespace(commands={name: command})), [])

    def test_actual_scan_shapes_and_registration_collisions(self):
        tree = ast.parse(Path('bot/commands/media_overlay.py').read_text(encoding='utf-8'))
        names = {'_scan_media_commands_impl', '_register_media_command', '_should_skip_registration'}
        methods = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in names]
        owner_class = ast.ClassDef(name='MediaOverlayCog', bases=[], keywords=[], body=methods, decorator_list=[])
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as directory:
            root = Path(directory)
            gifs, sfx = root / 'gifs', root / 'sfx'
            for relative in ('gifs/heart/picture.gif', 'gifs/both.gif', 'sfx/flat.mp3',
                             'sfx/mods.mp3', 'sfx/mods/private.mp3', 'sfx/pack/single.mp3', 'sfx/both.mp3'):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            namespace = dict(commands=commands, os=os, GIF_ROOT=str(gifs), SFX_ROOT=str(sfx),
                             IMAGE_EXTS=('.gif',), AUDIO_EXTS=('.mp3',), MODS_FOLDER='mods',
                             map_filename_to_command=lambda name: name, __name__='bot.commands.media_overlay',
                             RESERVED_RPG_COMMANDS={'reserved'}, get_media_trigger_set=lambda: {'routed'})
            exec(compile(ast.fix_missing_locations(ast.Module(body=[owner_class], type_ignores=[])), '<offline-scan>', 'exec'), namespace)
            owner = namespace['MediaOverlayCog']()
            bot = object.__new__(commands.Bot)
            bot._commands, bot._command_aliases = {}, {}
            owner.bot, owner._registered, owner.logger = bot, set(), Mock()
            owner.media_commands = {}
            snapshot = owner._scan_media_commands_impl()
            self.assertEqual(set(snapshot), {'picture<3', 'both', 'flat', 'mods', 'private', 'single', 'pack'})
            self.assertEqual({name: entry['sfx'][1] for name, entry in snapshot.items() if 'sfx' in entry},
                             {'both': 'flat', 'flat': 'flat', 'mods': 'modfolderfile', 'private': 'modfile',
                              'single': 'file', 'pack': 'folder'})
            self.assertEqual(set(snapshot['both']), {'image', 'sfx'})
            for name, entry in snapshot.items():
                owner._register_media_command(name, entry)
            self.assertEqual({r['name']: r['category'] for r in registered_inventory(bot)},
                             {name: 'Songs/Media' if name == 'picture<3' else 'SFX' for name in snapshot})
            builtin = commands.Command(name='occupied', func=callback, aliases=['reservedalias'])
            bot.add_command(builtin)
            for name in ('occupied', 'reservedalias'):
                owner._register_media_command(name, {'sfx': ()})
                self.assertIs(bot.get_command(name), builtin)
                self.assertNotIn(name, owner._registered)
            self.assertEqual(next(r for r in registered_inventory(bot) if r['name'] == 'occupied')['category'], 'Other')
            for name in ('reserved', 'routed'):
                owner._register_media_command(name, {'sfx': ()})
                self.assertIsNone(bot.get_command(name))
                self.assertEqual(owner.media_commands[name], {'sfx': ()})
                self.assertNotIn(name, {r['name'] for r in registered_inventory(bot)})

    def test_all_media_modules_and_main_yt_with_other_fallback(self):
        cases = [
            ('bot.commands.song_cog', 'song', 'Songs/Media'),
            ('bot.commands.song_request_simple', 'sr', 'Songs/Media'),
            ('bot.commands.media_overlay', 'ytmode', 'Songs/Media'),
            ('bot.commands.tts_cog', 'tts', 'Songs/Media'),
            ('bot.main', 'yt', 'Songs/Media'),
            ('__main__', 'yt', 'Songs/Media'),
            ('bot.main', 'other', 'Other'),
            ('unrecognized.module', 'yt', 'Other'),
            (None, 'song', 'Other'),
        ]
        for module, name, category in cases:
            with self.subTest(module=module, name=name):
                command = SimpleNamespace(name=name, _callback=SimpleNamespace(__module__=module, __qualname__="Bot.yt_command" if name == "yt" else "unknown"))
                row = registered_inventory(SimpleNamespace(commands={name: command}))[0]
                self.assertEqual(row['category'], category)
                self.assertEqual(row['owner'], module)

    def test_actual_media_registration_metadata_without_runtime_import(self):
        # Execute only registration source, never its constructor or playback.
        tree = ast.parse(Path('bot/commands/media_overlay.py').read_text(encoding='utf-8'))
        method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == '_register_media_command')
        namespace = {'commands': commands, '__name__': 'bot.commands.media_overlay'}
        owner_class = ast.ClassDef(name='MediaOverlayCog', bases=[], keywords=[], body=[method], decorator_list=[])
        exec(compile(ast.fix_missing_locations(ast.Module(body=[owner_class], type_ignores=[])), '<offline-registration>', 'exec'), namespace)
        register = namespace['MediaOverlayCog']._register_media_command
        bot = object.__new__(commands.Bot)
        bot._commands, bot._command_aliases = {}, {}
        from unittest.mock import Mock
        owner = SimpleNamespace(bot=bot, _registered=set(), _should_skip_registration=lambda name: False, logger=Mock())
        for name, entry, category in [('song', {'sfx': ()}, 'SFX'), ('sfx', {'image': ()}, 'Songs/Media'),
                                      ('both', {'sfx': (), 'image': ()}, 'SFX')]:
            register(owner, name, entry)
            row = next(r for r in registered_inventory(bot) if r['name'] == name)
            self.assertEqual(row['category'], category)
            self.assertEqual(set(row), {'name', 'aliases', 'owner', 'category', 'kind', 'editable'})
            # Pre-marker live objects still retain their authoritative playback entry.
            del bot.commands[name]._inventory_category
            self.assertEqual(next(r for r in registered_inventory(bot) if r['name'] == name)['category'], category)
            original_callback = bot.commands[name]._callback
            @wraps(original_callback)
            async def wrapped(ctx):
                raise AssertionError('Discovery must not invoke playback')
            @wraps(wrapped)
            async def outer(ctx):
                raise AssertionError('Discovery must not invoke wrappers')
            for candidate in (wrapped, outer, MethodType(original_callback, owner), MethodType(outer, owner)):
                bot.commands[name]._callback = candidate
                self.assertEqual(next(r for r in registered_inventory(bot) if r['name'] == name)['category'], category)
            bot.commands[name]._callback = original_callback
        original = registered_inventory(bot)
        bot._commands = dict(reversed(list(bot._commands.items())))
        self.assertEqual(registered_inventory(bot), original)
        # An unrelated/newer scan is not the source used by an existing callback.
        owner.media_commands = {'song': {'image': ()}}
        register(owner, 'song', {'image': ()})  # Already-registered early return.
        self.assertEqual(next(r for r in registered_inventory(bot) if r['name'] == 'song')['category'], 'SFX')
        unknown = SimpleNamespace(name='song', _inventory_category='SFX', _callback=callback)
        self.assertEqual(registered_inventory(SimpleNamespace(commands={'song': unknown}))[0]['category'], 'Other')

        # Watcher replacement/reload creates a new callback; old objects remain
        # classifiable using their own entry, even after module re-execution.
        old_command = bot.commands['song']
        bot.remove_command('song')
        owner._registered.discard('song')
        exec(compile(ast.fix_missing_locations(ast.Module(body=[owner_class], type_ignores=[])), '<offline-reload>', 'exec'), namespace)
        namespace['MediaOverlayCog']._register_media_command(owner, 'song', {'image': ()})
        self.assertIsNot(bot.commands['song']._callback, old_command._callback)
        self.assertEqual(registered_inventory(SimpleNamespace(commands={'old': old_command}))[0]['category'], 'SFX')
        self.assertEqual(next(r for r in registered_inventory(bot) if r['name'] == 'song')['category'], 'Songs/Media')

    def test_transparent_wrappers_bound_methods_and_cycles(self):
        cases = [('bot.commands.song_cog', 'SongCog.song', 'Songs/Media'),
                 ('bot.commands.song_request_simple', 'SongRequestCog.srx', 'Songs/Media'),
                 ('bot.commands.tts_cog', 'TtsCog.tts', 'Songs/Media'),
                 ('bot.commands.media_overlay', 'MediaOverlayCog.randomsfx', 'SFX'),
                 ('bot.commands.media_overlay', 'MediaOverlayCog.ytmode', 'Songs/Media'),
                 ('bot.main', 'Bot.yt_command', 'Songs/Media'),
                 ('__main__', 'Bot.yt_command', 'Songs/Media')]
        for module, identity, expected in cases:
            async def original(self, ctx):
                raise AssertionError('Never invoke callbacks')
            original.__module__, original.__qualname__ = module, identity
            async def wrapper(*args):
                raise AssertionError('Never invoke wrappers')
            wrapper.__wrapped__ = original  # Even without copied module/name.
            for candidate in (original, wrapper, MethodType(original, object()), MethodType(wrapper, object())):
                with self.subTest(module=module, identity=identity, candidate=type(candidate)):
                    command = SimpleNamespace(name='renamed', _callback=candidate)
                    row = registered_inventory(SimpleNamespace(commands={'renamed': command}))[0]
                    self.assertEqual((row['category'], row['owner']), (expected, module))
        wrapper.__wrapped__ = wrapper
        command._callback = wrapper
        self.assertEqual(registered_inventory(SimpleNamespace(commands={'cycle': command}))[0]['category'], 'Other')

    def test_static_media_callback_identities_survive_public_renaming(self):
        tree = ast.parse(Path('bot/commands/media_overlay.py').read_text(encoding='utf-8'))
        cog = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'MediaOverlayCog')
        methods = [n for n in cog.body if isinstance(n, ast.AsyncFunctionDef)
                   and any(isinstance(d, ast.Call) and ast.unparse(d.func) == 'commands.command'
                           for d in n.decorator_list)]
        for method in methods:
            method.body = [ast.Pass()]
        cog.body = methods
        namespace = {'commands': commands, '__name__': 'bot.commands.media_overlay'}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[cog], type_ignores=[])), '<offline-static>', 'exec'), namespace)
        bot = object.__new__(commands.Bot)
        bot._commands, bot._command_aliases, bot._cogs = {}, {}, {}
        bot.add_cog(namespace['MediaOverlayCog']())
        expected_sfx = {'randomsfx', 'sfxcount', 'sfx', 'syncsfx', 'sfxvolume'}
        for name, command in bot.commands.items():
            expected = 'SFX' if name in expected_sfx else 'Songs/Media'
            command = commands.Command(name='unrelated-public-name', func=command._callback)
            self.assertEqual(registered_inventory(SimpleNamespace(commands={name: command}))[0]['category'], expected)

    def test_unmarked_generated_callback_without_entry_is_not_assumed_media(self):
        command = SimpleNamespace(name='randomsfx', _callback=SimpleNamespace(
            __module__='bot.commands.media_overlay',
            __qualname__='MediaOverlayCog._register_media_command.<locals>.media_player'))
        self.assertEqual(registered_inventory(SimpleNamespace(commands={'randomsfx': command}))[0]['category'], 'Other')

    def test_real_registry_contract_without_client_construction(self):
        # Only registry fields: no Bot.__init__, client, listener, or connection.
        bot = object.__new__(commands.Bot)
        bot._commands, bot._command_aliases, bot._cogs = {}, {}, {}
        class OfflineCog(commands.Cog):
            @commands.command(name='feature', aliases=['alias'])
            async def feature(self, ctx):
                pass
        bot.add_cog(OfflineCog())
        self.assertIs(bot.get_command('alias'), bot.commands['feature'])
        self.assertNotIn('alias', bot.commands)
        row = registered_inventory(bot)[0]
        self.assertEqual((row['name'], row['aliases'], row['owner']),
                         ('feature', ['alias'], 'OfflineCog'))

    def test_order_independent_duplicate_references(self):
        first = SimpleNamespace(name='alpha', aliases=['z', 'a', 'z', 'alpha'])
        last = SimpleNamespace(name='omega')
        pairs = [('omega', last), ('z', first), ('alpha', first), ('extra', last)]
        expected = registered_inventory(SimpleNamespace(commands=dict(pairs)))
        self.assertEqual(expected, registered_inventory(SimpleNamespace(commands=dict(reversed(pairs)))))
        self.assertEqual([row['name'] for row in expected], ['alpha', 'omega'])
        self.assertEqual(expected[0]['aliases'], ['a', 'z'])
        self.assertTrue(all(row['owner'] is None and row['category'] == 'Other' for row in expected))

    def test_registry_metadata(self):
        media = SimpleNamespace(__module__='bot.commands.song_cog')
        song = SimpleNamespace(name='song', aliases=['np', 'np', 'song', 'current'],
                               cog=SimpleNamespace(name='SongCog'), _callback=media)
        other = SimpleNamespace(name='other', aliases=None, _callback=callback)
        unknown = SimpleNamespace(name='unknown')
        custom = SimpleNamespace(name='custom', _custom_text_command=True)
        rows = registered_inventory(SimpleNamespace(commands=dict(song=song, np=song, other=other, unknown=unknown, custom=custom)))
        self.assertEqual([r['name'] for r in rows], ['other', 'song', 'unknown'])
        self.assertEqual(rows[1]['aliases'], ['current', 'np'])
        self.assertEqual(rows[1]['owner'], 'SongCog')
        self.assertEqual(rows[1]['category'], 'Songs/Media')
        self.assertEqual(rows[0]['owner'], __name__)
        self.assertEqual(rows[0]['category'], 'Other')
        self.assertIsNone(rows[2]['owner'])
        self.assertTrue(all(r['kind'] == 'builtin' and not r['editable'] for r in rows))
        for query in ('SONG', 'NP', 'SongCog', 'Songs/Media'):
            self.assertTrue(matches(rows[1], query))
        self.assertIsNone(registered_inventory(None))
        self.assertEqual(registered_inventory(SimpleNamespace(commands={})), [])


class CreationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'commands.json'
        self.bot = FakeBot()
        builtin = SimpleNamespace(name='feature', aliases=['alias'], _callback=callback)
        self.bot.commands.update(feature=builtin, alias=builtin)
        with patch('bot.commands.custom_text_cog.COMMAND_FILE', self.path):
            self.cog = CustomTextCog(self.bot)
        self.store = self.cog.store
        self.server = ControlCenterServer(ControlCenterSettings(password='offline-password-only'), lambda: None,
            commands=lambda: self.store, command_bot=lambda: self.bot)
        self.server.sessions['test'] = Session('csrf', float('inf'), True)

    async def request(self, path='/control/api/commands', body=None, method='POST', auth=True, origin='http://127.0.0.1:8090', csrf='csrf'):
        headers = {'Host':'127.0.0.1:8090', 'Content-Type':'application/json'}
        if csrf is not None: headers['X-CSRF-Token'] = csrf
        if auth: headers['Cookie'] = 'meangene_control=test'
        if origin is not None: headers['Origin'] = origin
        request = make_mocked_request(method, path, headers=headers, app=self.server.app)
        async def read_json(): return body
        request.json = read_json
        match = await self.server.app.router.resolve(request)
        request._match_info = match
        return await self.server._security(request, match.handler)

    def body(self, name='!NeW', response='Hello'):
        return dict(name=name, response=response, revision=self.store.snapshot()['revision'])

    async def test_create_shared_path_and_persist_before_register(self):
        revision_before = self.store.snapshot()['revision']
        original = self.store._save
        original_publish = self.store.publish
        events = []
        def save(serialized):
            self.assertNotIn('new', self.store.entries)
            self.assertNotIn('new', self.bot.commands)
            original(serialized)
            self.assertNotIn('new', self.store.entries)
            self.assertNotIn('new', self.bot.commands)
            events.append('persisted')
        def publish(action, name):
            self.assertEqual(events, ['persisted'])
            self.assertEqual(json.loads(self.path.read_text()), self.store.entries)
            self.assertEqual(self.store.entries[name]['response'], 'Hello')
            self.assertNotIn(name, self.bot.commands)
            original_publish(action, name)
            events.append('published')
        with patch.object(self.store, '_save', side_effect=save), patch.object(self.store, 'publish', side_effect=publish), patch.object(self.store, 'mutate', wraps=self.store.mutate) as mutate:
            response = await self.request(body=self.body())
        self.assertEqual(events, ['persisted', 'published'])
        self.assertEqual(response.status, 200)
        self.assertNotEqual(json.loads(response.text)['revision'], revision_before)
        self.assertEqual(mutate.call_args.args[0], 'add')
        self.assertIn('new', self.bot.commands)
        self.assertEqual(json.loads(self.path.read_text()), self.store.entries)
        payload = json.loads((await self.request(method='GET')).text)
        self.assertEqual(len(payload['commands']), 1)
        self.assertEqual([r['kind'] for r in payload['inventory']], ['custom', 'builtin'])
        self.assertTrue(payload['inventory'][0]['editable'])
        revision = self.store.snapshot()['revision']
        response = await self.request('/control/api/commands/new', body={'response':'Edited', 'revision':revision})
        self.assertEqual(response.status, 200)
        self.assertEqual(self.store.entries['new']['response'], 'Edited')

    async def test_rejections_and_conflicts(self):
        await self.request(body=self.body())
        before = self.path.read_bytes()
        for name in ('NEW', '!feature', 'ALIAS', 'baron', 'cmd', 'customcmd', 'a', 'bad space',
                     None, 12, '', ' padded ', 'x' * 26, 'bad-name', 'caf\u00e9'):
            self.assertEqual((await self.request(body=self.body(name))).status, 400, name)
        for value in ('', ' ', 'x'*401, 'bad\ntext', None):
            self.assertEqual((await self.request(body=self.body('valid', value))).status, 400)
        body = self.body('valid'); body['revision'] = '0'*64
        self.assertEqual((await self.request(body=body)).status, 409)
        for body in ({}, dict(self.body(), revision=None), dict(self.body(), action='add')):
            self.assertEqual((await self.request(body=body)).status, 400)
        self.assertEqual((await self.request('/control/api/commands/feature', body={'response':'oops','revision':self.store.snapshot()['revision']})).status, 404)
        with patch.object(self.store, '_save', side_effect=OSError('private')):
            response = await self.request(body=self.body('valid'))
            self.assertEqual(response.status, 503)
            self.assertNotIn('private', response.text)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn('valid', self.bot.commands)

    async def test_security_and_unavailable(self):
        for path in ('/control/', '/control/api/commands'):
            self.assertEqual((await self.request(path, method='GET', auth=False)).status, 401)
        self.assertEqual((await self.request(body=self.body(), auth=False)).status, 401)
        for origin in (None, 'null', 'http://evil.test'):
            self.assertEqual((await self.request(body=self.body(), origin=origin)).status, 403)
        for csrf in (None, '', 'bad'):
            self.assertEqual((await self.request(body=self.body(), csrf=csrf)).status, 403)
        for session in (Session('csrf', float('inf'), False), Session('csrf', 0, True)):
            self.server.sessions['test'] = session
            self.assertEqual((await self.request(body=self.body())).status, 401)
        self.server.sessions['test'] = Session('csrf', float('inf'), True)
        self.server.command_bot = lambda: None
        self.assertEqual((await self.request(body=self.body())).status, 503)
        self.assertFalse(json.loads((await self.request(method='GET')).text)['registry_available'])

    async def test_real_alias_collision_uses_shared_resolver(self):
        bot = object.__new__(commands.Bot)
        bot._commands, bot._command_aliases = {}, {}
        bot.add_command(commands.Command(name='feature', func=callback, aliases=['alias']))
        self.cog.bot = bot
        self.server.command_bot = lambda: bot
        with patch.object(self.store, '_save') as save, patch.object(self.store, 'publish') as publish:
            for name in ('!FEATURE', '!!ALIAS'):
                self.assertEqual((await self.request(body=self.body(name))).status, 400)
            save.assert_not_called()
            publish.assert_not_called()

    async def test_inventory_search_and_failed_create_does_not_publish(self):
        for query in ('FEATURE', 'ALIAS'):
            data = json.loads((await self.request('/control/api/commands?q=' + query, method='GET')).text)
            self.assertEqual([row['name'] for row in data['inventory']], ['feature'])
            self.assertEqual(data['commands'], [])
        before = self.store.snapshot()
        with patch.object(self.store, '_save', side_effect=OSError()), patch.object(self.store, 'publish') as publish:
            self.assertEqual((await self.request(body=self.body())).status, 503)
            publish.assert_not_called()
        self.assertEqual(self.store.snapshot(), before)
