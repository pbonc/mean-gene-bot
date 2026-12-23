import asyncio
import logging
import random
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from bot.srx_splice import AUTO, Splice, requester
from bot.commands import song_request_simple as music


def track(number):
    return {"number": number, "title": f"Song {number}", "artist": "Artist",
            "youtube_url": f"https://youtu.be/song{number}", "duration": 180}


def entry(number, user="A"):
    return (track(number), user, None)


def labels(queue):
    return ["splice" if item[0].get(AUTO) else item[1] for item in queue]


class SpliceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "splice.json"
        self.splice = Splice(self.path, rng=random.Random(1), clock=lambda: 100000)
        self.splice.set_enabled(True)
        self.catalog = [track(i) for i in range(1, 101)]

    def plan(self, queue, **kwargs):
        return self.splice.reorder(queue, self.catalog, **kwargs)

    def test_below_threshold_stays_fifo(self):
        self.splice.played(track(1), "A")
        queue = [entry(2), entry(3, "B")]
        self.assertEqual(queue, self.plan(queue))

    def test_current_plus_two_pending_triggers_new_requester_priority(self):
        self.splice.played(track(1), "A")
        self.assertEqual(["B", "A", "A"], labels(self.plan([entry(2), entry(3), entry(4, "B")])))

    def test_no_current_front_three_yields_to_waiting_user(self):
        self.assertEqual(["B", "A", "A", "A"], labels(self.plan([entry(1), entry(2), entry(3), entry(4, "B")])))

    def test_later_run_does_not_trigger_front_priority(self):
        self.splice.played(track(1), "A")
        queue = [entry(2, "B"), entry(3), entry(4), entry(5), entry(6, "C")]
        self.assertEqual(queue, self.plan(queue))

    def test_turns_preserve_each_users_song_order(self):
        self.splice.played(track(1), "A")
        queue = [entry(2), entry(3), entry(4), entry(5, "B"), entry(6, "B"), entry(7, "C"), entry(8, "C")]
        planned = self.plan(queue)
        self.assertEqual(["B", "C", "A", "B", "C", "A", "A"], labels(planned))
        for user in ("A", "B", "C"):
            self.assertEqual([x for x in queue if x[1] == user], [x for x in planned if x[1] == user])
        self.assertEqual(planned, self.plan(planned))

    def test_new_user_joins_turns_without_repeated_requests_jumping(self):
        self.splice.played(track(1), "A")
        planned = self.plan([entry(2), entry(3), entry(4, "B")])
        planned = self.plan(planned + [entry(5, "B"), entry(6, "C")])
        self.assertEqual(["B", "C", "A", "B", "A"], labels(planned))

    def test_history_including_current_counts_while_disabled(self):
        self.splice.set_enabled(False)
        self.splice.played(track(1), "A")
        self.splice.played(track(2), "a")
        self.splice.set_enabled(True)
        self.assertEqual(["B", "A"], labels(self.plan([entry(3), entry(4, "B")])))

    def test_filler_after_three_not_after_two_or_at_end(self):
        self.splice.add(90)
        self.splice.played(track(1), "A")
        queue = [entry(2), entry(3), entry(4)]
        planned = self.plan(queue)
        self.assertEqual(["A", "A", "splice", "A"], labels(planned))
        self.assertEqual(planned, self.plan(planned))
        self.assertEqual(["A", "A"], labels(self.plan(queue[:2])))
        self.assertNotIn(AUTO, self.catalog[89])

    def test_user_requests_replace_automatic_fillers(self):
        self.splice.add(90)
        self.splice.played(track(1), "A")
        queue = self.plan([entry(2), entry(3), entry(4)])
        queue = self.plan(queue + [entry(5, "B")])
        self.assertEqual(["B", "A", "A", "A"], labels(queue))

    def test_pool_persists_stats_but_not_enabled_setting(self):
        self.splice.add(33)
        self.splice.played(track(33), "A")
        restored = Splice(self.path)
        self.assertFalse(restored.enabled)
        self.assertEqual({33: {"plays": 1, "last_played": 100000}}, restored.pool)
        self.assertFalse(restored.add(33))

    def test_off_clear_and_remove_preserve_manual_copies(self):
        for action in ("off", "clear", "remove"):
            with self.subTest(action=action):
                self.splice.set_enabled(True)
                self.splice.add(90)
                auto = ({**track(90), AUTO: True}, "SRX Splice", None)
                manual = entry(90, "B")
                if action == "off":
                    self.splice.set_enabled(False)
                elif action == "clear":
                    self.splice.clear()
                else:
                    self.splice.remove(90)
                self.assertEqual([manual], self.plan([auto, manual]))
                if action != "off":
                    self.assertNotIn(90, Splice(self.path).pool)

    def test_pool_skips_queued_current_missing_and_cooldown_songs(self):
        for n in (1, 2, 90, 999):
            self.splice.add(n)
        self.splice.played(track(1), "A")
        queue = [entry(2), entry(3), entry(4)]
        self.assertEqual(queue, self.plan(queue, on_cooldown=lambda song: song["number"] == 90))

    def test_failed_filler_does_not_loop(self):
        self.splice.add(90)
        self.splice.played(track(1), "A")
        self.splice.played(track(2), "A")
        self.splice.played(track(3), "A")
        queue = self.plan([entry(4)])
        self.assertTrue(queue[0][0][AUTO])
        self.splice.failed(queue[0][0])
        self.assertEqual([entry(4)], self.plan(queue))

    def test_automatic_and_system_playback_reset_requester_streak(self):
        for song, user in (({**track(90), AUTO: True}, "SRX Splice"), (track(91), "AutoPlaylist"), (track(92), "System")):
            self.splice.played(track(1), "A")
            self.splice.played(track(2), "A")
            self.splice.played(song, user)
            self.assertEqual(0, self.splice.run_length)
            self.assertIsNone(self.splice.last_requester)

    def test_hot_queue_keeps_explicit_priority(self):
        hot = ({**track(20), "hot_queue": True}, "Mod (Hot)", None)
        queue = [hot, entry(1), entry(2), entry(3), entry(4, "B")]
        planned = self.plan(queue)
        self.assertIs(planned[0], hot)
        self.assertEqual("mod", requester(hot))

    def test_random_selection_weights_recency_and_usage(self):
        self.splice.add(90)
        self.splice.add(91)
        self.splice.pool[90] = {"plays": 10, "last_played": 99999}
        self.splice.rng = Mock()
        self.splice.rng.choices.return_value = [91]
        self.plan([entry(1), entry(2), entry(3), entry(4)])
        weights = self.splice.rng.choices.call_args.kwargs["weights"]
        self.assertGreater(weights[1], weights[0])
        self.assertEqual({90, 91}, set(self.splice.pool))

    def test_full_playthrough_never_exceeds_three_when_filler_available(self):
        self.splice.add(90)
        queue = [entry(i) for i in range(1, 31)]
        heard = []
        while queue:
            queue = self.plan(queue)
            song, user, _ = queue.pop(0)
            self.splice.played(song, user)
            heard.append("splice" if song.get(AUTO) else user)
            self.assertLessEqual(self.splice.run_length, 3)
        self.assertEqual(30, heard.count("A"))
        self.assertEqual(9, heard.count("splice"))

    def test_full_playthrough_takes_turns_and_preserves_fifo_for_each_user(self):
        self.splice.played(track(1), "A")
        queue = [entry(2), entry(3), entry(4), entry(5, "B"), entry(6, "B"), entry(7, "C"), entry(8, "C")]
        heard = []
        while queue:
            queue = self.plan(queue)
            item = queue.pop(0)
            heard.append(item[0]["number"])
            self.splice.played(*item[:2])
        self.assertEqual([5, 7, 2, 6, 8, 3, 4], heard)

    def test_pool_write_failure_leaves_membership_unchanged(self):
        self.splice.add(90)
        with patch.object(Path, "replace", side_effect=OSError("disk unavailable")):
            with self.assertRaises(OSError):
                self.splice.remove(90)
        self.assertIn(90, self.splice.pool)

    def test_empty_queue_ends_weaving_but_retains_playback_history(self):
        self.splice.played(track(1), "A")
        self.plan([entry(2), entry(3), entry(4, "B")])
        self.assertTrue(self.splice.weaving)
        self.plan([])
        self.assertFalse(self.splice.weaving)
        self.assertEqual(1, self.splice.run_length)

    def test_long_queue_no_manual_losses_and_fillers_never_repeat_within_plan(self):
        for number in (90, 91, 92):
            self.splice.add(number)
        queue = [entry(i) for i in range(1, 31)]
        planned = self.plan(queue)
        self.assertEqual(queue, [x for x in planned if not x[0].get(AUTO)])
        fillers = [x[0]["number"] for x in planned if x[0].get(AUTO)]
        self.assertEqual(len(fillers), len(set(fillers)))


class RawVideoIdTests(unittest.TestCase):
    def test_eleven_letter_words_are_search_terms_not_video_ids(self):
        manager = music.SimpleSongManager.__new__(music.SimpleSongManager)
        for word in ("coincidance", "compliments", "Coincidance"):
            self.assertFalse(manager.is_youtube_url(word))
        for video_id in ("dQw4w9WgXcQ", "MtN1YnoL46Q", "abcdefghi_k", "aBcDeFgHiJk"):
            self.assertTrue(manager.is_youtube_url(video_id))


class SpliceIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.manager = music.SimpleSongManager.__new__(music.SimpleSongManager)
        m = self.manager
        m.logger = logging.getLogger("splice-test")
        m.splice = Splice(Path(self.temp.name) / "splice.json", rng=random.Random(1))
        m.current_queue = []
        m.playlist_cache = [track(i) for i in range(1, 101)]
        m.current_song_info = None
        m.max_queue_length = 50
        m.song_cooldowns = {}
        m.cooldown_minutes = 20
        m.get_user_queue_limit = Mock(return_value=25)
        m._async_sync_queue_to_sheets = AsyncMock()
        m.start_smart_pre_cache = AsyncMock()
        m.pre_cache_next_random = AsyncMock()
        m.music_enabled = True
        self.cog = music.SongRequestCog(SimpleNamespace(song_manager=m, get_cog=lambda _: None))
        self.ctx = SimpleNamespace(author=SimpleNamespace(name="Mod", is_mod=True, is_broadcaster=False),
                                   channel=SimpleNamespace(name="Broadcaster"), send=AsyncMock())

    async def command(self, arg):
        await music.SongRequestCog.song_request._callback(self.cog, self.ctx, "splice", url=arg)
        await asyncio.sleep(0)

    async def test_commands_add_remove_clear_on_off_and_no_list(self):
        await self.command("33")
        self.assertIn(33, self.manager.splice.pool)
        self.assertEqual([], self.manager.current_queue)
        self.manager.current_queue = [entry(1), entry(2), entry(3), entry(4, "B")]
        await self.command("on")
        self.assertEqual("B", self.manager.current_queue[0][1])
        await self.command("off")
        self.assertFalse(self.manager.splice.enabled)
        await self.command("remove 33")
        self.assertNotIn(33, self.manager.splice.pool)
        await self.command("33")
        await self.command("clear")
        self.assertEqual({}, self.manager.splice.pool)
        for arg in ("list", "", "remove", "on extra", "999"):
            await self.command(arg)
        self.assertEqual({}, self.manager.splice.pool)

    async def test_web_snapshot_and_controls(self):
        m = self.manager
        m.is_playing = m.is_paused = False
        m.current_queue = [entry(1, "A"), entry(2, "B"), entry(3, "C")]
        self.cog.playlist_running = False
        snap = self.cog.web_snapshot()
        self.assertEqual([q["requester"] for q in snap["queue"]], ["A", "B", "C"])
        self.assertEqual(snap["splice"]["pool"], [])
        ok, _ = await self.cog.web_control("top", number=3, index=2)
        self.assertTrue(ok)
        self.assertEqual([q[0]["number"] for q in m.current_queue], [3, 1, 2])
        ok, message = await self.cog.web_control("remove", number=99, index=0)
        self.assertFalse(ok)
        self.assertEqual(len(m.current_queue), 3)
        self.assertTrue((await self.cog.web_control("remove", number=1, index=1))[0])
        self.assertTrue((await self.cog.web_control("splice_add", number=33))[0])
        self.assertFalse((await self.cog.web_control("splice_add", number=33))[0])
        self.assertFalse((await self.cog.web_control("splice_add", number=9999))[0])
        self.assertTrue((await self.cog.web_control("splice_on"))[0])
        self.assertTrue(m.splice.enabled)
        self.assertTrue((await self.cog.web_control("splice_remove", number=33))[0])
        self.assertFalse((await self.cog.web_control("bogus"))[0])
        await asyncio.sleep(0)

    async def test_web_queue_from_catalog(self):
        m = self.manager
        m.current_queue = [entry(1, "A")]
        chan = SimpleNamespace(name="Broadcaster")
        self.assertTrue((await self.cog.web_control("queue", number=50, channel=chan))[0])
        self.assertTrue((await self.cog.web_control("queue_next", number=60, channel=chan))[0])
        self.assertEqual([q[0]["number"] for q in m.current_queue], [60, 1, 50])
        self.assertEqual(m.current_queue[0][1], "Broadcaster")
        self.assertFalse((await self.cog.web_control("queue", number=50, channel=chan))[0])
        self.assertFalse((await self.cog.web_control("queue", number=9999, channel=chan))[0])
        m.max_queue_length = 3
        self.assertFalse((await self.cog.web_control("queue", number=70, channel=chan))[0])
        await asyncio.sleep(0)

    async def test_non_mod_cannot_manage_splice_broadcaster_can(self):
        self.ctx.author.is_mod = False
        for arg in ("33", "on", "clear", "remove 33", "off"):
            await self.command(arg)
        self.assertFalse(self.manager.splice.enabled)
        self.assertEqual({}, self.manager.splice.pool)
        self.ctx.author.is_broadcaster = True
        await self.command("33")
        self.assertIn(33, self.manager.splice.pool)
        self.ctx.author.is_broadcaster = False
        self.ctx.author.name = "Broadcaster"
        await self.command("on")
        self.assertTrue(self.manager.splice.enabled)

    async def test_playlist_request_reports_actual_spliced_position(self):
        m = self.manager
        m.splice.set_enabled(True)
        m.splice.played(track(1), "A")
        m.current_queue = [entry(2), entry(3)]
        await self.cog._handle_playlist_request(self.ctx, 4, "B")
        self.assertEqual("B", m.current_queue[0][1])
        self.assertIn("Position 1", self.ctx.send.call_args.args[0])
        await asyncio.sleep(0)

    async def test_paid_youtube_request_participates_without_changing_cost(self):
        m = self.manager
        m.splice.set_enabled(True)
        m.splice.played(track(1), "A")
        m.current_queue = [entry(2), entry(3)]
        m.quarters_per_youtube_request = 1
        m.get_user_quarters = Mock(return_value=5)
        m.spend_quarters = Mock(return_value=True)
        with patch("yt_dlp.YoutubeDL") as ydl:
            ydl.return_value.__enter__.return_value.extract_info.return_value = {"title": "Paid song", "uploader": "Artist"}
            await self.cog._handle_youtube_request(self.ctx, "https://youtu.be/paid", "B")
        self.assertEqual("B", m.current_queue[0][1])
        m.spend_quarters.assert_called_once_with("B", 1)
        self.assertIn("Position 1", self.ctx.send.call_args.args[0])
        await asyncio.sleep(0)

    async def test_automatic_reservation_does_not_use_request_capacity(self):
        m = self.manager
        m.max_queue_length = 4
        m.splice.add(90)
        m.splice.set_enabled(True)
        for n in range(1, 4):
            m.splice.played(track(n), "A")
        m.current_queue = [entry(4), entry(5), entry(6)]
        m.reflow_splice()
        self.assertEqual(4, len(m.current_queue))
        await self.cog._handle_playlist_request(self.ctx, 7, "B")
        self.assertEqual(4, m.queued_request_count())
        self.assertIn("Position 1", self.ctx.send.call_args.args[0])
        await asyncio.sleep(0)

    async def test_manual_request_reclaims_automatic_reservation(self):
        m = self.manager
        m.splice.add(90)
        m.splice.set_enabled(True)
        m.current_queue = [entry(1), entry(2), entry(3), entry(4)]
        m.reflow_splice()
        self.assertTrue(any(item[0].get(AUTO) for item in m.current_queue))
        await self.cog._handle_playlist_request(self.ctx, 90, "B")
        self.assertEqual(1, sum(item[0]["number"] == 90 for item in m.current_queue))
        self.assertFalse(any(item[0].get(AUTO) for item in m.current_queue))
        self.assertEqual(5, m.queued_request_count())
        await asyncio.sleep(0)

    async def test_remove_queued_request_replans_and_keeps_current_song(self):
        m = self.manager
        m.splice.add(90)
        m.splice.set_enabled(True)
        m.splice.played(track(1), "A")
        m.current_song_info = (track(1), "A")
        m.current_queue = [entry(2), entry(3), entry(4)]
        m.reflow_splice()
        await self.cog._remove_last_queued_song_for_user(self.ctx, "A")
        self.assertEqual(["A", "A"], labels(m.current_queue))
        self.assertEqual(1, m.current_song_info[0]["number"])
        await asyncio.sleep(0)

    async def test_failed_automatic_song_does_not_start_background_retry(self):
        m = self.manager
        m.splice.add(90)
        m.splice.set_enabled(True)
        for n in range(1, 4):
            m.splice.played(track(n), "A")
        m.current_queue = [entry(4)]
        m.play_song = AsyncMock(return_value=False)
        m._retry_failed_youtube_song = AsyncMock()
        await m.process_queue()
        await asyncio.sleep(0)
        self.assertTrue(m.play_song.call_args.args[0][AUTO])
        m._retry_failed_youtube_song.assert_not_called()
        self.assertEqual([entry(4)], m.current_queue)

    def prepare_audio(self, success=True):
        m = self.manager
        m.audio_ready = True
        m.audio_backend = "test"
        m.audio_manager = Mock()
        m.audio_manager.play_music.return_value = success
        m.master_volume = .3
        m.is_playing = m.is_paused = False
        m.last_fallback_audio_file = m.last_fallback_song_info = None
        audio = Path(self.temp.name) / "audio.mp3"
        audio.write_bytes(b"test audio")
        m.download_and_normalize_audio = AsyncMock(return_value=str(audio))
        m.update_last_played = Mock()
        m.increment_play_count = Mock()
        return m

    async def test_successful_start_counts_once_failed_start_does_not(self):
        m = self.prepare_audio()
        with patch.object(music, "MUSIC_STATE_AVAILABLE", False):
            self.assertTrue(await m.play_song(track(1), "A"))
            self.assertEqual(1, m.splice.run_length)
            m.is_playing = False
            m.audio_manager.play_music.return_value = False
            self.assertFalse(await m.play_song(track(2), "A"))
            self.assertEqual(1, m.splice.run_length)
        await asyncio.sleep(0)

    async def test_off_during_download_prevents_automatic_start(self):
        m = self.prepare_audio()
        m.splice.add(90)
        m.splice.set_enabled(True)
        automatic = {**track(90), AUTO: True, "_srx_splice_generation": m.splice.generation}
        path = m.download_and_normalize_audio.return_value
        async def downloading(*args, **kwargs):
            m.splice.set_enabled(False)
            return path
        m.download_and_normalize_audio.side_effect = downloading
        with patch.object(music, "MUSIC_STATE_AVAILABLE", False):
            self.assertFalse(await m.play_song(automatic, "SRX Splice"))
        m.audio_manager.play_music.assert_not_called()
        self.assertFalse(m.download_and_normalize_audio.call_args.kwargs["allow_fallback_cached"])


if __name__ == "__main__":
    unittest.main()
