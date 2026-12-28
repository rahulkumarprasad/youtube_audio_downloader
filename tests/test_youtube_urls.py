import unittest

from youtube_urls import InvalidYoutubeUrl, parse_youtube_url, resolve_download_target


class YoutubeUrlTests(unittest.TestCase):
    def test_watch_url(self):
        parsed = parse_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
        self.assertEqual(parsed.video_id, "dQw4w9WgXcQ")
        self.assertEqual(parsed.kind, "video")
        self.assertEqual(parsed.canonical_url, "https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    def test_short_and_share_urls_normalize_to_same_video(self):
        urls = [
            "https://youtu.be/dQw4w9WgXcQ?si=abc123&t=10",
            "https://youtube.com/watch?v=dQw4w9WgXcQ&",
            "youtube.com/watch?v=dQw4w9WgXcQ",
            "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://music.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://www.youtube.com/shorts/dQw4w9WgXcQ",
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
            "https://www.youtube.com/live/dQw4w9WgXcQ",
            "dQw4w9WgXcQ",
        ]
        keys = {parse_youtube_url(url).duplicate_key_single for url in urls}
        self.assertEqual(keys, {"video:dQw4w9WgXcQ"})

    def test_playlist_only_url(self):
        parsed = parse_youtube_url("https://youtube.com/playlist?list=PLO7-VO1D0_6MnOoKQGmYNY2OoCOP3GRfm&si=xyz")
        self.assertTrue(parsed.is_playlist_only)
        target = resolve_download_target(parsed, playlists=False)
        self.assertEqual(target["mode"], "playlist")
        self.assertTrue(target["auto_playlist"])

    def test_watch_plus_list_depends_on_checkbox(self):
        parsed = parse_youtube_url(
            "https://www.youtube.com/watch?v=-YlmnPh-6rE&list=PLO7-VO1D0_6MnOoKQGmYNY2OoCOP3GRfm&index=1"
        )
        single = resolve_download_target(parsed, playlists=False)
        playlist = resolve_download_target(parsed, playlists=True)
        self.assertEqual(single["mode"], "single")
        self.assertEqual(single["url"], "https://www.youtube.com/watch?v=-YlmnPh-6rE")
        self.assertEqual(playlist["mode"], "playlist")
        self.assertEqual(playlist["duplicate_key"], "playlist:PLO7-VO1D0_6MnOoKQGmYNY2OoCOP3GRfm")

    def test_mix_url(self):
        parsed = parse_youtube_url("https://www.youtube.com/watch?v=ZlOZktsODpA&list=RDZlOZktsODpA&start_radio=1")
        self.assertTrue(parsed.is_mix)
        self.assertEqual(resolve_download_target(parsed, playlists=False)["mode"], "single")
        self.assertEqual(resolve_download_target(parsed, playlists=True)["mode"], "playlist")

    def test_rdmm_my_mix_url_keeps_playlist_id(self):
        parsed = parse_youtube_url("https://www.youtube.com/watch?v=dTu5dTEzVM4&list=RDMM&index=1")
        self.assertEqual(parsed.playlist_id, "RDMM")
        self.assertTrue(parsed.is_mix)
        self.assertEqual(parsed.canonical_url, "https://www.youtube.com/watch?v=dTu5dTEzVM4&list=RDMM")
        target = resolve_download_target(parsed, playlists=True)
        self.assertEqual(target["mode"], "playlist")
        self.assertEqual(target["url"], "https://www.youtube.com/watch?v=dTu5dTEzVM4&list=RDMM")
        self.assertEqual(target["duplicate_key"], "playlist:RDMM:dTu5dTEzVM4")

    def test_channel_requires_playlist_mode(self):
        parsed = parse_youtube_url("https://www.youtube.com/@YouTube")
        self.assertTrue(parsed.is_channel)
        self.assertTrue(parsed.canonical_url.endswith("/videos"))
        with self.assertRaises(InvalidYoutubeUrl):
            resolve_download_target(parsed, playlists=False)
        target = resolve_download_target(parsed, playlists=True)
        self.assertEqual(target["mode"], "playlist")

    def test_rejects_non_youtube_links(self):
        with self.assertRaises(InvalidYoutubeUrl):
            parse_youtube_url("https://example.com/watch?v=dQw4w9WgXcQ")


if __name__ == "__main__":
    unittest.main()
