import os
import tempfile
import unittest
from unittest.mock import patch

import database
from app import app
from youtube_urls import parse_youtube_url, resolve_download_target


class AppTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tempdir.name, "test.db")
        self.db_patch = patch.object(database, "DB_NAME", self.db_path)
        self.db_patch.start()
        database.init_db()
        self.client = app.test_client()

    def tearDown(self):
        self.db_patch.stop()
        self.tempdir.cleanup()

    def test_inspect_short_url(self):
        response = self.client.get("/inspect", query_string={"url": "https://youtu.be/dQw4w9WgXcQ"})
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["video_id"], "dQw4w9WgXcQ")
        self.assertEqual(payload["kind"], "video")

    def test_rejects_invalid_url(self):
        response = self.client.post("/start", data={"url": "https://example.com/video"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["status"], "error")

    def test_playlist_duplicate_key_ignores_index_param(self):
        first = resolve_download_target(
            parse_youtube_url("https://www.youtube.com/watch?v=-YlmnPh-6rE&list=PLO7-VO1D0_6MnOoKQGmYNY2OoCOP3GRfm&index=1"),
            playlists=True,
        )
        second = resolve_download_target(
            parse_youtube_url("https://www.youtube.com/playlist?list=PLO7-VO1D0_6MnOoKQGmYNY2OoCOP3GRfm"),
            playlists=True,
        )
        self.assertEqual(first["duplicate_key"], second["duplicate_key"])

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertIn("ffmpeg", response.get_json())

    def test_play_info_rejects_invalid_video_id(self):
        response = self.client.get("/play-info/bad")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["status"], "error")

    def test_library_endpoint_returns_browse_payload(self):
        response = self.client.get("/api/library")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["mode"], "browse")
        self.assertIn("playlists", payload)
        self.assertIn("recent", payload)

    def test_cancel_unknown_job(self):
        response = self.client.post("/jobs/missing-job/cancel")
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
