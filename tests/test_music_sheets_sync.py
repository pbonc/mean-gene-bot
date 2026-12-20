import json
import os
import tempfile
import unittest
from unittest.mock import patch

from bot import music_sheets_sync as mss


class QueueOnlySyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = os.path.join(self.tmp.name, "playlist_cache.json")
        with open(self.cache, "w", encoding="utf-8") as handle:
            json.dump([], handle)
        env = {"GOOGLE_SERVICE_ACCOUNT_JSON": "k.json", "PLAYLIST_SPREADSHEET_ID": "sid"}
        self.patches = [
            patch.dict(os.environ, env),
            patch.object(mss, "PLAYLIST_CACHE_PATH", self.cache),
            patch.object(mss.os.path, "exists", return_value=True),
            patch.object(mss, "sync_catalog_to_sheets", return_value=True),
            patch.object(mss, "sync_queue_to_sheets", return_value=True),
        ]
        self.mocks = [p.start() for p in self.patches]
        self.catalog, self.queue = self.mocks[3], self.mocks[4]
        self.manager = mss.MusicSheetsManager()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_queue_updates_do_not_rewrite_catalog_and_skip_duplicates(self):
        self.manager.update_queue([{"title": "A"}])
        self.manager.update_queue([{"title": "A"}])
        self.manager.update_queue([{"title": "A"}, {"title": "B"}])
        self.assertEqual(self.queue.call_count, 2)
        self.assertEqual(self.catalog.call_count, 1)  # first run only

    def test_catalog_resynced_when_playlist_file_changes(self):
        self.manager.update_queue([])
        self.assertEqual(self.catalog.call_count, 1)
        os.utime(self.cache, (1, 1))
        self.manager.update_queue([{"title": "X"}])
        self.assertEqual(self.catalog.call_count, 2)


if __name__ == "__main__":
    unittest.main()
