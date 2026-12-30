import os
import tempfile
import unittest
from unittest.mock import patch

import database
import local_library
import paths


class LocalLibraryTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.download_dir = os.path.join(self.tempdir.name, "downloads")
        os.makedirs(self.download_dir)
        self.db_path = os.path.join(self.tempdir.name, "test.db")
        self.db_patch = patch.object(database, "DB_NAME", self.db_path)
        self.path_patch = patch.object(paths, "DOWNLOAD_PATH", self.download_dir)
        self.db_patch.start()
        self.path_patch.start()
        local_library.clear_local_song_cache()
        database.init_db()

        self.filename = "Mix-Kabira/jHNNMj5bNQw - Kabira_Full_Song.mp3"
        folder = os.path.join(self.download_dir, "Mix-Kabira")
        os.makedirs(folder)
        with open(os.path.join(self.download_dir, self.filename), "wb") as handle:
            handle.write(b"ID3fake")
        database.insert_downloads([{
            "title": "Kabira Full Song",
            "filename": self.filename,
            "url": "https://www.youtube.com/watch?v=jHNNMj5bNQw",
            "canonical_key": "video:jHNNMj5bNQw",
            "video_id": "jHNNMj5bNQw",
            "folder": "Mix-Kabira",
            "zip_file": None,
            "created_at": "2026-12-30 12:00:00",
        }])

    def tearDown(self):
        local_library.clear_local_song_cache()
        self.path_patch.stop()
        self.db_patch.stop()
        self.tempdir.cleanup()

    def test_find_by_video_id(self):
        song = local_library.find_local_song(video_id="jHNNMj5bNQw")
        self.assertIsNotNone(song)
        self.assertEqual(song["stream_url"], f"/file/{self.filename}")
        self.assertEqual(song["source"], "local")

    def test_find_by_title_query(self):
        song = local_library.find_local_song(query="kabira")
        self.assertIsNotNone(song)
        self.assertEqual(song["video_id"], "jHNNMj5bNQw")

    def test_missing_song_returns_none(self):
        self.assertIsNone(local_library.find_local_song(query="not a real song title"))


if __name__ == "__main__":
    unittest.main()
