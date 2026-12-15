import asyncio
import queue
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch
from PIL import Image, ImageDraw

from core import Region
from ocr import OCRReading, WindowsOCR
from vision import words_cover_visible_text
from worker import OCRWorker


class OCRCompletenessTests(unittest.TestCase):
    def test_missing_last_word_is_not_accepted(self):
        mask = Image.new("L", (220, 70), 0)
        draw = ImageDraw.Draw(mask)
        draw.rectangle((10, 10, 60, 39), outline=255, width=3)
        draw.rectangle((110, 10, 135, 39), outline=255, width=3)
        self.assertFalse(words_cover_visible_text(mask, ((10, 10, 51, 30),)))
        self.assertTrue(words_cover_visible_text(mask, ((10, 10, 51, 30), (110, 10, 26, 30))))

    def test_tiny_punctuation_or_border_noise_is_not_a_missing_word(self):
        mask = Image.new("L", (220, 70), 0)
        draw = ImageDraw.Draw(mask)
        draw.rectangle((10, 10, 60, 39), outline=255, width=3)
        for x in (100, 108, 116):
            draw.rectangle((x, 34, x + 2, 36), fill=255)
        self.assertTrue(words_cover_visible_text(mask, ((10, 10, 51, 30),)))

    def test_ellipsis_with_lower_period_is_not_a_missing_letter(self):
        mask = Image.new("L", (220, 70), 0)
        draw = ImageDraw.Draw(mask)
        draw.rectangle((10, 10, 60, 39), outline=255, width=3)
        for x in (90, 98, 106):
            draw.rectangle((x, 20, x + 3, 23), fill=255)
        draw.rectangle((114, 30, 117, 33), fill=255)
        self.assertTrue(words_cover_visible_text(mask, ((10, 10, 51, 30),)))

    def test_missing_word_beside_dots_still_blocks(self):
        mask = Image.new("L", (220, 70), 0)
        draw = ImageDraw.Draw(mask)
        draw.rectangle((10, 10, 60, 39), outline=255, width=3)
        draw.rectangle((100, 10, 124, 39), outline=255, width=3)
        for x in (130, 138, 146):
            draw.rectangle((x, 23, x + 3, 26), fill=255)
        self.assertFalse(words_cover_visible_text(mask, ((10, 10, 51, 30),)))

    def test_stroke_conflict_keeps_original_but_blocks_speech(self):
        engine = WindowsOCR.__new__(WindowsOCR)
        engine._read = AsyncMock(side_effect=[
            OCRReading("온천 파는 건 나도 몰라.", boxes=((0, 0, 100, 20),)),
            OCRReading("온전 파는 건 나도 몰라.", boxes=((0, 0, 100, 20),)),
        ])
        with patch("ocr.words_cover_visible_text", return_value=True):
            result = asyncio.run(engine.recognize_dialogue(Image.new("RGB", (200, 60))))
        self.assertFalse(result.complete)
        self.assertIn("온천", result.text)
        self.assertIn("인식 충돌", result.reason)
        self.assertEqual(engine._read.await_count, 2)

    def test_no_blanket_word_replacement(self):
        engine = WindowsOCR.__new__(WindowsOCR)
        engine._read = AsyncMock(return_value=OCRReading("온전한 상태야."))
        with patch("ocr.words_cover_visible_text", return_value=True):
            result = asyncio.run(engine.recognize_dialogue(Image.new("RGB", (200, 60))))
        self.assertEqual(result.text, "온전한 상태야.")

    def test_complete_cleaned_result_can_recover_partial_raw(self):
        engine = WindowsOCR.__new__(WindowsOCR)
        engine._read = AsyncMock(side_effect=[OCRReading("라고 말하면."),
                                               OCRReading("라고 말하면... 끝!")])
        with patch("ocr.words_cover_visible_text", side_effect=[False, True]):
            result = asyncio.run(engine.recognize_dialogue(Image.new("RGB", (200, 60))))
        self.assertTrue(result.complete)
        self.assertTrue(result.text.endswith("끝!"))

    def test_both_partial_results_stay_unverified(self):
        engine = WindowsOCR.__new__(WindowsOCR)
        engine._read = AsyncMock(side_effect=[OCRReading("라고 말하면."),
                                               OCRReading("라고")])
        with patch("ocr.words_cover_visible_text", return_value=False):
            result = asyncio.run(engine.recognize_dialogue(Image.new("RGB", (200, 60))))
        self.assertFalse(result.complete)
        self.assertEqual(result.text, "라고 말하면.")

    def test_worker_does_not_emit_stable_for_incomplete_ending(self):
        events = queue.Queue()
        engine = Mock()
        engine.recognize_dialogue = AsyncMock(return_value=OCRReading("라고 말하면.", False))
        engine.recognize = AsyncMock(return_value="메구")
        frame = Image.new("RGB", (1600, 900), "#203040")
        with patch("worker.find_game", return_value=1), patch("worker.AdvanceInput"), \
             patch("worker.win32gui.IsIconic", return_value=False), \
             patch("worker.grab_game", return_value=frame), \
             patch("worker.detect_dialogue_region", return_value=Region(144, 716, 1264, 130)), \
             patch("worker.WindowsOCR", return_value=engine):
            worker = OCRWorker(events, Mock())
            worker.start()
            count, stable = 0, []
            deadline = time.monotonic() + 5
            try:
                while count < 5 and time.monotonic() < deadline:
                    kind, value = events.get(timeout=3)
                    if kind == "ocr_error":
                        self.fail(value[1])
                    if kind == "ocr":
                        count += 1
                    if kind == "stable":
                        stable.append(value)
            finally:
                worker.stop()
                worker.thread.join(timeout=3)
            self.assertEqual(count, 5)
            self.assertEqual(stable, [])
            self.assertFalse(worker.thread.is_alive())


if __name__ == "__main__":
    unittest.main()
