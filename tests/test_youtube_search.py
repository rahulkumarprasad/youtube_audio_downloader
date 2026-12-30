import unittest

from unittest.mock import patch

from youtube_search import (
    clear_search_cache,
    format_duration,
    format_views,
    looks_like_song,
    normalize_search_entry,
    search_youtube,
    song_search_query,
)


class YoutubeSearchTests(unittest.TestCase):
    def test_format_duration(self):
        self.assertEqual(format_duration(268), "4:28")
        self.assertEqual(format_duration(3661), "1:01:01")

    def test_format_views(self):
        self.assertEqual(format_views(517441474), "517.4M views")

    def test_normalize_search_entry(self):
        item = normalize_search_entry({
            "id": "Umqb9KENgmk",
            "title": "Tum Hi Ho",
            "url": "https://www.youtube.com/watch?v=Umqb9KENgmk",
            "channel": "T-Series",
            "duration": 268,
            "view_count": 1000,
        })
        self.assertEqual(item["url"], "https://www.youtube.com/watch?v=Umqb9KENgmk")
        self.assertEqual(item["embed_url"], "https://www.youtube.com/embed/Umqb9KENgmk")
        self.assertEqual(item["duration_text"], "4:28")

    def test_empty_query_rejected(self):
        with self.assertRaises(ValueError):
            search_youtube("   ")

    def test_song_search_query_adds_song_hint(self):
        self.assertEqual(song_search_query("kabira yeh jawaani hai deewani"), "kabira yeh jawaani hai deewani song")
        self.assertEqual(song_search_query("tum hi ho lyrics"), "tum hi ho lyrics")

    def test_looks_like_song_keeps_tracks_and_drops_movies(self):
        self.assertTrue(looks_like_song({
            "id": "jHNNMj5bNQw",
            "title": "Kabira Full Song Yeh Jawaani Hai Deewani",
            "duration": 252,
        }))
        self.assertFalse(looks_like_song({
            "id": "abcdefghijk",
            "title": "Yeh Jawaani Hai Deewani Full Movie 720p",
            "duration": 9648,
        }))
        self.assertFalse(looks_like_song({
            "id": "abcdefghijk",
            "title": "Why KABIRA & YJHD HITS us SOOO HARD?",
            "duration": 1039,
        }))
        self.assertFalse(looks_like_song({
            "id": "short",
            "title": "Kabira",
            "duration": 252,
        }))
        self.assertTrue(looks_like_song({
            "id": "jHNNMj5bNQw",
            "title": "Kabira Full Song",
        }))
        self.assertFalse(looks_like_song({
            "id": "jHNNMj5bNQw",
            "title": "Kabira Full Song",
        }, require_duration=True))

    @patch("youtube_search._enrich_missing_durations", side_effect=lambda entries: entries)
    @patch("youtube_search._extract_entries")
    def test_search_results_are_cached(self, extract_mock, _enrich_mock):
        clear_search_cache()
        extract_mock.return_value = [{
            "id": "jHNNMj5bNQw",
            "title": "Kabira Full Song",
            "duration": 252,
        }]
        first = search_youtube("kabira cache test", limit=1)
        second = search_youtube("kabira cache test", limit=1)
        self.assertEqual(first[0]["video_id"], "jHNNMj5bNQw")
        self.assertEqual(second[0]["video_id"], "jHNNMj5bNQw")
        self.assertEqual(extract_mock.call_count, 1)
        clear_search_cache()


if __name__ == "__main__":
    unittest.main()
