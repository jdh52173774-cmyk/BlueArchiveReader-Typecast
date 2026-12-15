import queue
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image
from core import Region
from ocr import OCRReading
from worker import OCRWorker


class UnknownSpeakerRetryTests(unittest.TestCase):
    def check_retry(self, recover, fallback=False):
        events = queue.Queue()
        engine = Mock()
        engine.recognize_dialogue = AsyncMock(return_value=OCRReading("선생님, 안녕하세요."))
        calls = []

        async def name_read(crop, enhance=True):
            calls.append(enhance)
            return "히마리" if recover and len(calls) >= 5 else "미등록이름"

        engine.recognize = name_read
        tracker = Mock()
        tracker.observe.side_effect = lambda speaker, text, now: (speaker, text)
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
            stable, statuses, frames = [], [], 0
            deadline = time.monotonic() + 5
            try:
                while time.monotonic() < deadline:
                    kind, value = events.get(timeout=3)
                    if kind == "ocr_error":
                        self.fail(value[1])
                    if kind == "worker_status":
                        statuses.append(value[1])
                    if kind == "stable":
                        stable.append(value)
                        if recover or fallback:
                            break
                    if kind == "ocr":
                        frames += 1
                        if not recover and not fallback and frames >= 5:
                            break
            finally:
                worker.stop()
                worker.thread.join(timeout=3)
            self.assertTrue(any("이름 재인식" in status for status in statuses))
            self.assertGreaterEqual(len(calls), 5)
            if fallback:
                from speaker_voices import voice_for, DEFAULT_VOICE_ID
                self.assertEqual(len(stable), 1)
                self.assertEqual(stable[0][2], "미등록이름")
                self.assertEqual(voice_for(stable[0][2]).voice_id, DEFAULT_VOICE_ID)
            elif recover:
                self.assertEqual(len(stable), 1)
                self.assertEqual(stable[0][2], "히마리")
            else:
                self.assertEqual(stable, [])
                tracker.observe.assert_not_called()
            self.assertFalse(worker.thread.is_alive())

    def test_unregistered_name_never_submits_narration(self):
        self.check_retry(False)

    def test_retry_recovers_registered_name(self):
        self.check_retry(True)

    def test_timeout_uses_default_voice_instead_of_waiting_forever(self):
        with patch("worker.NAME_RETRY_TIMEOUT", .05), \
             patch("worker.NAME_RETRY_INTERVAL", .02):
            self.check_retry(False, fallback=True)

    def test_requested_retry_timings(self):
        from worker import NAME_RETRY_INTERVAL, NAME_RETRY_TIMEOUT
        self.assertEqual(NAME_RETRY_INTERVAL, .3)
        self.assertEqual(NAME_RETRY_TIMEOUT, 2.0)
