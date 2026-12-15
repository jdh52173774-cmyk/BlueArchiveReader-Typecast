import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from PIL import Image
from ocr import OCRReading, WindowsOCR
from vision import text_mask
from worker import recognize_speaker


class StrokeConsensusTests(unittest.TestCase):
    def engine(self, texts):
        engine = WindowsOCR.__new__(WindowsOCR)
        engine.enable_stroke_fallback = True
        engine._read = AsyncMock(side_effect=[OCRReading(text) for text in texts])
        return engine

    def read(self, engine):
        with patch("ocr.words_cover_visible_text", return_value=True):
            return asyncio.run(engine.recognize_dialogue(Image.new("RGB", (500, 80))))

    def test_oatmeal_uses_matching_word_votes_not_dictionary_replacement(self):
        engine = self.engine(["오트일 포리지와 쿠키로", "오트밀 포리지와 쿠기로",
                              "오트밀 포리지와 쿠키로"])
        reading = self.read(engine)
        self.assertTrue(reading.complete)
        self.assertEqual(reading.text, "오트밀 포리지와 쿠키로")
        self.assertEqual(engine._read.await_count, 3)

    def test_original_hot_spring_wins_over_corrupted_binary(self):
        engine = self.engine(["온천 파는 건 몰라.", "온전 파는 건 몰라.", "온천 파는 건 몰라."])
        self.assertEqual(self.read(engine).text, "온천 파는 건 몰라.")

    def test_all_different_does_not_guess_stroke_conflict(self):
        engine = self.engine(["온천", "온전", "온건"])
        self.assertFalse(self.read(engine).complete)

    def test_unchanged_verified_image_reuses_result(self):
        engine = self.engine(["같은 문장", "같은 문장"])
        first = self.read(engine)
        second = self.read(engine)
        self.assertEqual(first, second)
        self.assertEqual(engine._read.await_count, 2)

    def test_page_reset_invalidates_cache(self):
        engine = self.engine(["같은 문장", "같은 문장", "같은 문장", "같은 문장"])
        engine.reset_page(1)
        self.read(engine)
        engine.reset_page(2)
        self.read(engine)
        self.assertEqual(engine._read.await_count, 4)

    def test_low_brightness_strokes_are_preserved_in_fallback_only(self):
        image = Image.new("RGB", (10, 10), (150, 150, 150))
        self.assertIsNone(text_mask(image).getbbox())
        self.assertIsNotNone(text_mask(image, preserve_strokes=True).getbbox())

    def test_unknown_name_tries_stroke_preserving_pass_before_default(self):
        engine = self.engine([])
        engine.recognize = AsyncMock(side_effect=["미등록이름", "미등록이름", "히마리"])
        name = asyncio.run(recognize_speaker(engine, Image.new("RGB", (200, 60))))
        self.assertEqual(name, "히마리")
        self.assertEqual(engine.recognize.await_count, 3)
