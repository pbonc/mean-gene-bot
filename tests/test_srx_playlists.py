import asyncio
import logging
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from bot.commands import song_request_simple as music
from bot.srx_playlists import Playlists, valid_code
from bot.srx_splice import Splice
from tests.test_srx_splice import entry, track


class PlaylistStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "pl.json"

    def test_codes_and_order_persist(self):
        store = Playlists(self.path)
        self.assertTrue(valid_code("Met"))
        for bad in ("", "add", "has space", "toolongcode123x", "a-b"):
            self.assertFalse(valid_code(bad))
        self.assertTrue(store.create("MET", "Metallica")[0])
        self.assertFalse(store.create("met")[0])
        for number in (5, 2, 9):
            self.assertTrue(store.add_song("met", number)[0])
        self.assertFalse(store.add_song("met", 2)[0])
        self.assertTrue(store.move_song("met", 9, -1))
        self.assertFalse(store.move_song("met", 5, -1))
        again = Playlists(self.path)
        self.assertEqual(again.get("MET")["songs"], [5, 9, 2])
        self.assertTrue(again.remove_song("met", 9))
        self.assertTrue(again.delete("met"))
        self.assertEqual(Playlists(self.path).lists, {})

    def test_corrupt_file_is_ignored(self):
        self.path.write_text("{nope", encoding="utf-8")
        self.assertEqual(Playlists(self.path).lists, {})


class PlaylistManagerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        m = self.manager = music.SimpleSongManager.__new__(music.SimpleSongManager)
        m.logger = logging.getLogger("pl-test")
        m.splice = Splice(Path(self.temp.name) / "splice.json", rng=random.Random(1))
        m.playlists = Playlists(Path(self.temp.name) / "pl.json")
        m.active_playlist = None
        m.playlist_cursor = 0
        m.current_queue = []
        m.playlist_cache = [track(i) for i in range(1, 51)]
        m.current_song_info = None
        m.max_queue_length = 50
        m.song_cooldowns = {}
        m.cooldown_minutes = 20
        m._async_sync_queue_to_sheets = AsyncMock()
        m.start_smart_pre_cache = AsyncMock()
        self.cog = music.SongRequestCog(SimpleNamespace(song_manager=m, get_cog=lambda _: None))
        self.ctx = SimpleNamespace(author=SimpleNamespace(name="Mod", is_mod=True, is_broadcaster=False),
                                   channel=SimpleNamespace(name="Broadcaster"), send=AsyncMock())

    async def say(self, arg, mod=True):
        self.ctx.author.is_mod = mod
        await music.SongRequestCog.srx_playlist_command._callback(self.cog, self.ctx, argument=arg)
        await asyncio.sleep(0)

    async def test_chat_add_queue_in_order_and_mod_only(self):
        for n in (7, 3, 12):
            await self.say(f"met add {n}")
        self.assertEqual(self.manager.playlists.get("met")["songs"], [7, 3, 12])
        await self.say("met", mod=False)
        self.assertEqual(self.manager.current_queue, [])
        await self.say("met")
        self.assertEqual([q[0]["number"] for q in self.manager.current_queue], [7, 3, 12])
        await self.say("met")  # already queued: nothing duplicated
        self.assertEqual(len(self.manager.current_queue), 3)
        await self.say("")
        self.assertIn("met (3)", self.ctx.send.await_args.args[0])
        await self.say("met add 9999")
        self.assertEqual(self.manager.playlists.get("met")["songs"], [7, 3, 12])
        await self.say("met delete")
        self.assertIsNone(self.manager.playlists.get("met"))

    async def test_autoplay_follows_order_and_cycles(self):
        m = self.manager
        for n in (4, 2):
            m.playlists.create("p") if n == 4 else None
            m.playlists.add_song("p", n)
        await self.say("p on")
        self.assertEqual([m.next_playlist_song()["number"] for _ in range(3)], [4, 2, 4])
        await self.say("off")
        self.assertIsNone(m.active_playlist)
        m.set_active_playlist("p")
        m.playlists.delete("p")
        self.assertIsNone(m.next_playlist_song())
        self.assertIsNone(m.active_playlist)

    async def test_web_playlist_actions(self):
        cog = self.cog
        self.assertTrue((await cog.web_playlist("create", "met", "Metallica"))[0])
        self.assertFalse((await cog.web_playlist("create", "add", "x"))[0])
        self.assertFalse((await cog.web_playlist("add", "nope", number=1))[0])
        self.assertFalse((await cog.web_playlist("add", "met", number=9999))[0])
        self.assertFalse((await cog.web_playlist("add", "met", number=True))[0])
        for n in (1, 2, 3):
            self.assertTrue((await cog.web_playlist("add", "met", number=n))[0])
        self.assertTrue((await cog.web_playlist("move", "met", number=3, offset=-1))[0])
        self.assertTrue((await cog.web_playlist("play", "met", channel=SimpleNamespace(name="B")))[0])
        self.assertEqual([q[0]["number"] for q in self.manager.current_queue], [1, 3, 2])
        self.assertTrue((await cog.web_playlist("autoplay_on", "met"))[0])
        self.assertEqual(cog.playlists_snapshot()["active"], "met")
        self.assertTrue((await cog.web_playlist("rename", "met", "Mets"))[0])
        self.assertTrue((await cog.web_playlist("delete", "met"))[0])
        self.assertIsNone(self.manager.active_playlist)
        self.assertFalse((await cog.web_playlist("bogus", "met"))[0])
        await asyncio.sleep(0)


if __name__ == "__main__":
    unittest.main()
