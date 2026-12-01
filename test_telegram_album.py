"""Tests for Telegram's photo and media-group batching."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

import telegram


class TelegramAlbumTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.directory = Path(self.temp_dir.name)

    def make_images(self, count: int) -> list[Path]:
        paths = []
        for index in range(count):
            path = self.directory / f"page-{index + 1}.png"
            Image.new("RGB", (320, 180), (255, 255, 255)).save(path)
            paths.append(path)
        return paths

    @patch.dict(os.environ, {"TELEGRAMBOT": "test-token", "TELEGRAMCHANNEL": "test-channel"})
    @patch("telegram.requests.post")
    def test_eleven_photos_are_sent_as_album_of_ten_then_single_photo(self, post):
        post.return_value = Mock(
            ok=True,
            status_code=200,
            text="",
            json=Mock(return_value={"ok": True}),
        )
        paths = self.make_images(11)

        telegram.send_photos(paths, "Test album caption")

        self.assertEqual(post.call_count, 2)
        first_call, second_call = post.call_args_list

        self.assertTrue(first_call.args[0].endswith("/sendMediaGroup"))
        first_media = json.loads(first_call.kwargs["data"]["media"])
        self.assertEqual(len(first_media), 10)
        self.assertEqual(first_media[0]["caption"], "Test album caption")
        self.assertTrue(all("caption" not in item for item in first_media[1:]))

        self.assertTrue(second_call.args[0].endswith("/sendPhoto"))
        self.assertEqual(second_call.kwargs["data"]["caption"], "")

    @patch.dict(os.environ, {"TELEGRAMBOT": "test-token", "TELEGRAMCHANNEL": "test-channel"})
    @patch("telegram.requests.post")
    def test_two_photos_are_sent_in_one_album(self, post):
        post.return_value = Mock(
            ok=True,
            status_code=200,
            text="",
            json=Mock(return_value={"ok": True}),
        )
        paths = self.make_images(2)

        telegram.send_photos(paths, "Two-page test")

        post.assert_called_once()
        self.assertTrue(post.call_args.args[0].endswith("/sendMediaGroup"))
        media = json.loads(post.call_args.kwargs["data"]["media"])
        self.assertEqual(len(media), 2)
        self.assertEqual(media[0]["caption"], "Two-page test")

    @patch.dict(os.environ, {"TELEGRAMBOT": "test-token", "TELEGRAMCHANNEL": "test-channel"})
    @patch("telegram.requests.post")
    def test_single_photo_is_sent_without_media_group(self, post):
        post.return_value = Mock(
            ok=True,
            status_code=200,
            text="",
            json=Mock(return_value={"ok": True}),
        )
        paths = self.make_images(1)

        telegram.send_photos(paths, "One-page test")

        post.assert_called_once()
        self.assertTrue(post.call_args.args[0].endswith("/sendPhoto"))
        self.assertEqual(post.call_args.kwargs["data"]["caption"], "One-page test")


if __name__ == "__main__":
    unittest.main()
