"""Regression tests for collecting and publishing every fixture poster page."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import main


class FixturePagePublishingTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.output = Path(self.temp_dir.name) / "fixtures.png"

    def touch(self, name: str) -> Path:
        path = self.output.with_name(name)
        path.write_bytes(b"test image")
        return path

    def test_collects_all_pages_in_numeric_order(self):
        self.touch("fixtures.png")
        for page_number in range(10, 1, -1):
            self.touch(f"fixtures-{page_number}.png")
        self.touch("fixtures-preview.png")

        pages = main._collect_fixture_pages(self.output)

        self.assertEqual(
            [path.name for path in pages],
            ["fixtures.png", *(f"fixtures-{number}.png" for number in range(2, 11))],
        )

    def test_rejects_missing_intermediate_page(self):
        self.touch("fixtures.png")
        self.touch("fixtures-2.png")
        self.touch("fixtures-4.png")

        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            main._collect_fixture_pages(self.output)

    def test_rejects_missing_first_page(self):
        with self.assertRaises(FileNotFoundError):
            main._collect_fixture_pages(self.output)

    def test_sends_every_page_as_one_album(self):
        self.touch("fixtures.png")
        page_two = self.touch("fixtures-2.png")
        page_three = self.touch("fixtures-3.png")
        caption = "📅 مسابقات امروز | 2026-12-01"

        with patch("main.send_photos") as send_photos, patch("main.send_photo") as send_photo:
            count = main._send_fixture_pages(self.output, caption)

        self.assertEqual(count, 3)
        send_photos.assert_called_once_with(
            [self.output, page_two, page_three],
            caption,
        )
        send_photo.assert_not_called()

    def test_sends_single_page_as_a_single_photo(self):
        self.touch("fixtures.png")
        caption = "📅 مسابقات امروز | 2026-12-01"

        with patch("main.send_photos") as send_photos, patch("main.send_photo") as send_photo:
            count = main._send_fixture_pages(self.output, caption)

        self.assertEqual(count, 1)
        send_photo.assert_called_once_with(self.output, caption)
        send_photos.assert_not_called()


if __name__ == "__main__":
    unittest.main()
