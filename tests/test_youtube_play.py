import unittest
from unittest.mock import patch

from youtube_play import PlaybackError, resolve_audio_stream, validate_video_id


class YoutubePlayTests(unittest.TestCase):
    def test_validate_video_id(self):
        self.assertEqual(validate_video_id("Umqb9KENgmk"), "Umqb9KENgmk")

    def test_invalid_video_id_rejected(self):
        with self.assertRaises(ValueError):
            validate_video_id("bad")

    @patch("youtube_play._extract_audio_stream")
    def test_resolve_audio_stream_uses_extractor(self, extract_mock):
        extract_mock.return_value = {
            "video_id": "Umqb9KENgmk",
            "title": "Tum Hi Ho",
            "url": "https://example.com/audio.webm",
            "headers": {},
            "mime": "audio/webm",
            "ext": "webm",
            "expires": 9999999999,
        }
        stream = resolve_audio_stream("Umqb9KENgmk", force_refresh=True)
        self.assertEqual(stream["mime"], "audio/webm")
        extract_mock.assert_called_once_with("Umqb9KENgmk")

    def test_playback_error_is_exception(self):
        self.assertTrue(issubclass(PlaybackError, Exception))


if __name__ == "__main__":
    unittest.main()
