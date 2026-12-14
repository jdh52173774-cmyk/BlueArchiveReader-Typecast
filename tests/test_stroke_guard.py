import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from PIL import Image
from ocr import KieukHistory, OCRReading, WindowsOCR, stroke_conflict


class StrokeGuardTests(unittest.TestCase):
    def test_alternating_giyeok_kieuk_prefers_kieuk_only_where_observed(self):
        history = KieukHistory()
        self.assertEqual(history.apply("사기가 간다."), "사기가 간다.")
        self.assertEqual(history.apply("사키가 간다."), "사키가 간다.")
        self.assertEqual(history.apply("사기가 간다."), "사키가 간다.")

    def test_consistent_giyeok_and_other_stroke_pairs_are_not_rewritten(self):
        history = KieukHistory()
        for _ in range(5):
            self.assertEqual(history.apply("사기 사건"), "사기 사건")
        self.assertEqual(history.apply("온전"), "온전")
        self.assertEqual(history.apply("온천"), "온천")
        self.assertEqual(history.apply("온전"), "온전")

    def test_history_clears_on_new_page(self):
        engine = WindowsOCR.__new__(WindowsOCR)
        engine.reset_page(1)
        engine._dialogue_strokes.apply("사기")
        engine._dialogue_strokes.apply("사키")
        engine.reset_page(1)
        self.assertEqual(engine._dialogue_strokes.apply("사기"), "사키")
        engine.reset_page(2)
        self.assertEqual(engine._dialogue_strokes.apply("사기"), "사기")

    def test_both_directions_of_confirmed_stroke_pairs(self):
        for left, right in (("사키", "사기"), ("창고에", "장고에"), ("온천", "온전")):
            self.assertTrue(stroke_conflict(left, right))
            self.assertTrue(stroke_conflict(right, left))

    def test_punctuation_spacing_are_not_conflicts(self):
        self.assertFalse(stroke_conflict("온전한 상태야.", "온전한 상태야!"))
        self.assertFalse(stroke_conflict("사 키", "사키"))
        self.assertFalse(stroke_conflict("가", "커"))  # Different vowel, not the same glyph pair.

    def test_agreement_does_not_rewrite_normal_words(self):
        for text in ("사기 사건", "온전한 상태", "창고", "크게"):
            engine = WindowsOCR.__new__(WindowsOCR)
            engine._read = AsyncMock(return_value=OCRReading(text))
            with patch("ocr.words_cover_visible_text", return_value=True):
                reading = asyncio.run(engine.recognize_dialogue(Image.new("RGB", (200, 60))))
            self.assertEqual(reading.text, text)
            self.assertTrue(reading.complete)

    def test_incomplete_original_cannot_be_overridden_by_conflicting_cleanup(self):
        engine = WindowsOCR.__new__(WindowsOCR)
        engine._read = AsyncMock(side_effect=[OCRReading("창고"), OCRReading("장고")])
        with patch("ocr.words_cover_visible_text", return_value=False):
            reading = asyncio.run(engine.recognize_dialogue(Image.new("RGB", (200, 60))))
        self.assertFalse(reading.complete)
        self.assertIn("인식 충돌", reading.reason)

    def test_cookie_conflict_does_not_block_miyu(self):
        engine = WindowsOCR.__new__(WindowsOCR)
        engine._read = AsyncMock(side_effect=[
            OCRReading("나, 나는 오트일 포리지와 초콜릿 쿠키로"),
            OCRReading("나, 나는 오트밀 포리지와 초콜릿 쿠기로"),
        ])
        with patch("ocr.words_cover_visible_text", return_value=True):
            reading = asyncio.run(engine.recognize_dialogue(Image.new("RGB", (600, 100))))
        self.assertTrue(reading.complete)
        self.assertIn("쿠키로", reading.text)
