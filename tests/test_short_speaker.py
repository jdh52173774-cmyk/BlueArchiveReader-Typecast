import asyncio
import unittest
from unittest.mock import AsyncMock

from PIL import Image, ImageDraw
from ocr import OCRReading, WindowsOCR
from vision import prepare_text


class ShortSpeakerTests(unittest.TestCase):
    def crop(self):
        image = Image.new("RGB", (200, 60), "#203040")
        ImageDraw.Draw(image).rectangle((10, 10, 39, 44), outline="white", width=3)
        return image

    def reading(self, image, text):
        width = prepare_text(image).width
        return OCRReading(text, boxes=((16, 16, 30, 35), (width + 32, 16, 30, 35)))

    def test_two_matching_registered_one_letter_names_are_accepted(self):
        image = self.crop()
        engine = WindowsOCR.__new__(WindowsOCR)
        engine._read = AsyncMock(return_value=self.reading(image, "린\n린"))
        self.assertEqual(asyncio.run(engine.recognize_short_speaker(image)), "린")

    def test_disagreement_unknown_or_missing_duplicate_is_not_guessed(self):
        image = self.crop()
        for text in ("린 리", "리 리", "린", "슌 린"):
            engine = WindowsOCR.__new__(WindowsOCR)
            engine._read = AsyncMock(return_value=self.reading(image, text))
            self.assertEqual(asyncio.run(engine.recognize_short_speaker(image)), "")

    def test_two_reads_must_be_in_separate_tiles(self):
        image = self.crop()
        engine = WindowsOCR.__new__(WindowsOCR)
        engine._read = AsyncMock(return_value=OCRReading(
            "린 린", boxes=((16, 16, 10, 10), (30, 16, 10, 10))))
        self.assertEqual(asyncio.run(engine.recognize_short_speaker(image)), "")

    def test_multi_character_white_label_does_not_use_short_name_fallback(self):
        image = Image.new("RGB", (300, 60), "#203040")
        ImageDraw.Draw(image).rectangle((10, 10, 180, 44), fill="white")
        engine = WindowsOCR.__new__(WindowsOCR)
        engine._read = AsyncMock()
        self.assertEqual(asyncio.run(engine.recognize_short_speaker(image)), "")
        engine._read.assert_not_awaited()
