import unittest

from youtube_search import format_duration, format_views, normalize_search_entry, search_youtube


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


if __name__ == "__main__":
    unittest.main()
