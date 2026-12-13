import asyncio
import queue
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch
from PIL import Image

from core import Region, StableDialogue
from speaker_voices import (
    DEFAULT_VOICE_ID, GROUPS, OVERRIDDEN_NAMES, VOICE_RULES,
    canonical_speaker, known_speaker, voice_for,
)
from typecast_speech import SpeechRequest, tts_payload
from vision import detect_speaker_region
from worker import OCRWorker, recognize_speaker


class SpeakerTests(unittest.TestCase):
    def test_all_user_groups_and_all_names_preserved(self):
        self.assertEqual(len(GROUPS), 14)
        expected = {}
        for voice_id, label, slower_by, names in GROUPS:
            self.assertRegex(voice_id, r"^tc_[a-f0-9]{24}$")
            for name in names.split():
                expected[name] = (voice_id, slower_by)
        self.assertEqual(set(expected), set(VOICE_RULES))
        for name, (voice_id, slower_by) in expected.items():
            with self.subTest(name=name):
                self.assertEqual(voice_for(name).voice_id, voice_id)
                self.assertEqual(voice_for(name).slower_by, slower_by)

    def test_duplicates_use_last_group(self):
        self.assertEqual(OVERRIDDEN_NAMES, {"미사키", "노도카", "하나에"})
        self.assertEqual(voice_for("미사키").voice_id, "tc_5c3c52caea9791000747155c")
        self.assertEqual(voice_for("노도카").voice_id, "tc_69f2e455ea79fd197aa0476f")
        self.assertEqual(voice_for("하나에").voice_id, "tc_67513c3cf30802da48949a14")

    def test_speed_divides_existing_baseline(self):
        self.assertEqual(voice_for("프라나").tempo(), round(1.15 / 1.1, 6))
        self.assertEqual(voice_for("주리").tempo(), round(1.15 / 1.1, 6))
        self.assertEqual(voice_for("하루카").tempo(), round(1.15 / 1.2, 6))
        self.assertEqual(voice_for("호시노").tempo(), 1.15)

    def test_unknown_empty_and_uncertain_never_inherit_last_voice(self):
        for name in ("", "???", "아리", "아리쓰", "아리스 또는 아로나", "아리스 소속"):
            self.assertEqual(voice_for(name).voice_id, DEFAULT_VOICE_ID, name)
        self.assertEqual(voice_for("아리스").voice_id, GROUPS[0][0])

    def test_spacing_and_variant_suffix_not_fuzzy_matching(self):
        self.assertEqual(canonical_speaker(" 아 리 스 (메이드) "), "아리스")
        self.assertTrue(known_speaker("아리스(메이드)"))
        self.assertEqual(voice_for("검은 양복").voice_id, "tc_67e38d8c771b5511659c4534")
        self.assertEqual(voice_for("무명 사제").voice_id, "tc_69fc0cff784968297fb45daa")
        self.assertEqual(canonical_speaker("pmc"), "PMC")

    def test_actual_payload_contains_body_only_and_correct_tempo(self):
        req = SpeechRequest(0, "선생님, 안녕하세요.", "dummy", True, "", "프라나")
        rule = voice_for(req.speaker)
        body = tts_payload(req, rule.voice_id)
        self.assertEqual(body["voice_id"], "tc_6699eb5749dfac016c29445c")
        self.assertEqual(body["output"]["audio_tempo"], round(1.15 / 1.1, 6))
        self.assertEqual(body["text"], "선생님, 안녕하세요.")
        self.assertNotIn("speaker", body)

    def test_male_routes_not_forced_to_female(self):
        self.assertEqual(voice_for("시바").voice_id, "tc_67e38d8c771b5511659c4534")
        self.assertEqual(voice_for("데카르트").voice_id, "tc_69fc0cff784968297fb45daa")

    def test_general_student_council_president(self):
        for name in ("총학생회장", "총학생 회장"):
            self.assertEqual(voice_for(name).voice_id, "tc_676cda78bde49be9d17f38e0")

    def test_updated_bright_child_and_high_teen_voices(self):
        for name in GROUPS[1][3].split():
            self.assertEqual(voice_for(name).voice_id, "tc_6ae2b38a6c6f117dcc049386")
        for name in GROUPS[4][3].split():
            if name != "하나에":  # Later user group overrides this duplicate.
                self.assertEqual(voice_for(name).voice_id, "tc_65c47f4f7e237f1cb0a80380")

    def test_updated_high_adult_voice(self):
        for name in GROUPS[8][3].split():
            self.assertEqual(voice_for(name).voice_id, "tc_602bd483b1837361b08c1ab6")

    def test_name_crop_tracks_detected_separator_and_stays_out_of_body(self):
        frame = Image.new("RGB", (1463, 823))
        body = Region(132, 650, 1155, 124)
        name = detect_speaker_region(frame, body)
        self.assertIsNotNone(name)
        self.assertEqual(name.left, body.left)
        self.assertLess(name.top + name.height, body.top)
        self.assertTrue(name.inside({"left": 0, "top": 0, "width": 1463, "height": 823}))
        resized = detect_speaker_region(Image.new("RGB", (2926, 1646)),
                                        Region(264, 1300, 2310, 248))
        self.assertLessEqual(abs(resized.top - name.top * 2), 1)

    def test_name_ocr_prefers_exact_known_name_and_retries_raw(self):
        crop = Image.new("RGB", (200, 60))
        engine = Mock()
        engine.recognize = AsyncMock(side_effect=["아 리 스", "should not be called"])
        self.assertEqual(asyncio.run(recognize_speaker(engine, crop)), "아리스")
        self.assertEqual(engine.recognize.await_count, 1)
        engine.recognize = AsyncMock(side_effect=["아리쓰", "아리스"])
        self.assertEqual(asyncio.run(recognize_speaker(engine, crop)), "아리스")
        self.assertEqual(engine.recognize.await_count, 2)
        engine.recognize = AsyncMock(side_effect=["", ""])
        self.assertEqual(asyncio.run(recognize_speaker(engine, crop)), "")

    def test_same_dialogue_new_name_is_not_suppressed(self):
        tracker = StableDialogue(stable_seconds=.3)
        for t in (0, .2, .4):
            result = tracker.observe("아리스", "네.", t)
        self.assertEqual(result, ("아리스", "네."))
        for t in (1, 1.2, 1.4):
            result = tracker.observe("아로나", "네.", t)
        self.assertEqual(result, ("아로나", "네."))

    def test_worker_emits_stable_name_and_body_together_without_game_input(self):
        events = queue.Queue()
        frame = Image.new("RGB", (1600, 900), "#203040")
        body = Region(144, 716, 1264, 130)
        engine = Mock()
        async def recognize(crop, enhance=True):
            return "네." if crop.width == body.width else "아리스"
        engine.recognize = recognize
        with patch("worker.find_game", return_value=1), \
             patch("worker.AdvanceInput"), \
             patch("worker.win32gui.IsIconic", return_value=False), \
             patch("worker.grab_game", return_value=frame), \
             patch("worker.detect_dialogue_region", return_value=body), \
             patch("worker.WindowsOCR", return_value=engine):
            worker = OCRWorker(events, Mock())
            worker.start()
            ready = None
            deadline = time.monotonic() + 5
            try:
                while time.monotonic() < deadline:
                    event, value = events.get(timeout=3)
                    if event == "ocr_error":
                        self.fail(value[1])
                    if event == "stable":
                        ready = value
                        break
            finally:
                worker.stop()
                worker.thread.join(timeout=3)
            self.assertFalse(worker.thread.is_alive())
            self.assertIsNotNone(ready)
            self.assertIs(ready[0], worker)
            self.assertEqual(ready[2:], ("아리스", "네."))


if __name__ == "__main__":
    unittest.main()
