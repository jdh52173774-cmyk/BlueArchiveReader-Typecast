import queue
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image
from core import Region
from ocr import OCRReading
from worker import OCRWorker


class PageNarrationTests(unittest.TestCase):
    def test_same_page_ocr_changes_do_not_replace_narration(self):
        events = queue.Queue()
        engine = Mock()
        engine.recognize_dialogue = AsyncMock(return_value=OCRReading("같은 페이지 대사"))
        engine.recognize = AsyncMock(return_value="미유")
        tracker = Mock()
        # Even if stability tracking accepts changing transcriptions, narration
        # must only be submitted once until the page epoch actually advances.
        tracker.observe.side_effect = lambda *args: ("미유", str(time.monotonic()))
        frame = Image.new("RGB", (1600, 900), "#203040")
        with patch("worker.find_game", return_value=1), patch("worker.AdvanceInput"), \
             patch("worker.win32gui.IsIconic", return_value=False), \
             patch("worker.grab_game", return_value=frame), \
             patch("worker.detect_dialogue_region", return_value=Region(144, 716, 1264, 130)), \
             patch("worker.WindowsOCR", return_value=engine), \
             patch("worker.StableDialogue", return_value=tracker), \
             patch.dict("os.environ", {"BA_OCR_ENGINE": "windows"}):
            worker = OCRWorker(events, Mock())
            worker.start()
            ocr_count, stable = 0, []
            deadline = time.monotonic() + 5
            try:
                while ocr_count < 5 and time.monotonic() < deadline:
                    kind, value = events.get(timeout=3)
                    if kind == "ocr_error":
                        self.fail(value[1])
                    if kind == "stable":
                        stable.append(value)
                    if kind == "ocr":
                        ocr_count += 1
            finally:
                worker.stop()
                worker.thread.join(timeout=3)
            self.assertEqual(ocr_count, 5)
            self.assertEqual(len(stable), 1)
            engine.recognize.assert_awaited_once()
            self.assertFalse(worker.thread.is_alive())
