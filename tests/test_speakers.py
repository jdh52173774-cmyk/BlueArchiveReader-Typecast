import asyncio
import queue
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch
from PIL import Image

from core import Region, StableDialogue
from speaker_voices import (
    DEFAULT_VOICE_ID, VOICE_RULES, PageSpeaker,
    canonical_speaker, known_speaker, voice_for,
)
from typecast_speech import SpeechRequest, tts_payload
from vision import detect_speaker_region
from worker import OCRWorker, recognize_speaker
from legacy_voice_groups import GROUPS, OVERRIDDEN_NAMES


class SpeakerTests(unittest.TestCase):
    def test_all_user_groups_and_all_names_preserved(self):
        self.assertEqual(len(GROUPS), 14)
        expected = {}
        for voice_id, label, slower_by, names in GROUPS:
            self.assertRegex(voice_id, r"^tc_[a-f0-9]{24}$")
            for name in names.split():
                expected[name] = (voice_id, slower_by)
        self.assertEqual(set(expected) | {"오웰", "아리우스", "지하생활자", "백화요란", "음양부원", "망량즈", "방위차장", "카이저", "시민", "골공트", "어부", "주인"}, set(VOICE_RULES))
        for name, (voice_id, slower_by) in expected.items():
            with self.subTest(name=name):
                self.assertEqual(voice_for(name).voice_id,
                                 "tc_676cda78bde49be9d17f38e0" if name in ("사오리", "리오", "프라나", "키쿄")
                                 else "tc_602bd483b1837361b08c1ab6" if name == "쿠즈노하"
                                 else "tc_66e266f9c568136dce8164e5" if name == "아오이"
                                 else "tc_6aab6f4f07622ec83b7ec21a" if name == "아야메" else voice_id)
                self.assertEqual(voice_for(name).label, name)

    def test_duplicates_use_last_group(self):
        self.assertEqual(OVERRIDDEN_NAMES, {"미사키", "노도카", "하나에"})
        self.assertEqual(voice_for("미사키").voice_id, "tc_5c3c52caea9791000747155c")
        self.assertEqual(voice_for("노도카").voice_id, "tc_620c51951c4454a25c855aab")
        self.assertEqual(voice_for("하나에").voice_id, "tc_67513c3cf30802da48949a14")

    def test_speed_divides_existing_baseline(self):
        self.assertEqual(voice_for("프라나").tempo(), round(1.15 / 1.1, 6))
        self.assertEqual(voice_for("주리").tempo(), round(1.15 / 1.1, 6))
        self.assertEqual(voice_for("하루카").tempo(), round(1.15 / 1.2, 6))
        self.assertEqual(voice_for("호시노").tempo(), .9775)

    def test_unknown_empty_and_uncertain_never_inherit_last_voice(self):
        for name in ("", "???", "아리", "아리쓰"):
            self.assertEqual(voice_for(name).voice_id, DEFAULT_VOICE_ID, name)
        self.assertEqual(voice_for("아리스").voice_id, GROUPS[0][0])

    def test_spacing_and_variant_suffix_not_fuzzy_matching(self):
        self.assertEqual(canonical_speaker(" 아 리 스 (메이드) "), "아리스")
        self.assertTrue(known_speaker("아리스(메이드)"))
        self.assertEqual(voice_for("검은 양복").voice_id, "tc_67e38d8c771b5511659c4534")
        self.assertEqual(voice_for("무명 사제").voice_id, "tc_69fc0cff784968297fb45daa")
        self.assertEqual(canonical_speaker("pmc"), "PMC")

    def test_speaker_trailing_text_after_space_is_discarded(self):
        for label in ("노아 세미나", "노아 임의소속명", "노아\t세미나", "노아세미나"):
            self.assertEqual(canonical_speaker(label), "노아")
            self.assertEqual(voice_for(label), voice_for("노아"))
        self.assertEqual(canonical_speaker("미등록이름 세미나"), "미등록이름")
        self.assertFalse(known_speaker("미등록이름 세미나"))
        from core import speech_text
        self.assertEqual(speech_text("그나저나 히마리 부장이 직접 작성한 설계도라니"),
                         "그나저나 히마리 부장이 직접 작성한 설계도라니")

    def test_actual_payload_contains_body_only_and_correct_tempo(self):
        req = SpeechRequest(0, "선생님, 안녕하세요.", "dummy", True, "", "프라나")
        rule = voice_for(req.speaker)
        body = tts_payload(req, rule.voice_id)
        self.assertEqual(body["voice_id"], "tc_676cda78bde49be9d17f38e0")
        self.assertEqual(body["output"]["audio_tempo"], round(1.15 / 1.1, 6))
        self.assertEqual(body["text"], "선생님, 안녕하세요.")
        self.assertNotIn("speaker", body)

    def test_male_routes_not_forced_to_female(self):
        self.assertEqual(voice_for("시바").voice_id, "tc_67e38d8c771b5511659c4534")
        self.assertEqual(voice_for("데카르트").voice_id, "tc_69fc0cff784968297fb45daa")

    def test_general_student_council_president(self):
        for name in ("총학생회장", "총학생 회장"):
            self.assertEqual(voice_for(name).voice_id, "tc_676cda78bde49be9d17f38e0")

    def test_hina_moved_to_elegant_voice(self):
        rule = voice_for("히나")
        self.assertEqual(rule.voice_id, "tc_676cda78bde49be9d17f38e0")
        self.assertEqual(rule.label, "히나")
        self.assertEqual(rule.tempo(), 1.15)
        self.assertEqual(rule.pitch, 0)

    def test_kasumi_moved_to_rough_adult_voice(self):
        rule = voice_for("카스미")
        self.assertEqual(rule.label, "카스미")
        self.assertEqual(rule.voice_id, "tc_620c51951c4454a25c855aab")
        self.assertEqual(rule.pitch, -1)
        self.assertEqual(rule.tempo(), 1.0)

    def test_hina_ocr_correction_does_not_change_hanae(self):
        self.assertEqual(canonical_speaker("하나"), "히나")
        self.assertEqual(canonical_speaker("하 나"), "히나")
        self.assertEqual(voice_for("하나").voice_id, "tc_676cda78bde49be9d17f38e0")
        self.assertEqual(canonical_speaker("하나에"), "하나에")
        self.assertEqual(voice_for("하나에").voice_id, "tc_67513c3cf30802da48949a14")
        self.assertEqual(canonical_speaker("하나선도부"), "히나")
        self.assertEqual(voice_for("하나선도부").voice_id, "tc_676cda78bde49be9d17f38e0")

    def test_updated_bright_child_and_high_teen_voices(self):
        for name in GROUPS[1][3].split():
            self.assertEqual(voice_for(name).voice_id, "tc_6ae2b38a6c6f117dcc049386")
        for name in GROUPS[4][3].split():
            if name != "하나에":  # Later user group overrides this duplicate.
                self.assertEqual(voice_for(name).voice_id, "tc_65c47f4f7e237f1cb0a80380")

    def test_updated_high_adult_voice(self):
        for name in GROUPS[8][3].split():
            self.assertEqual(voice_for(name).voice_id, "tc_602bd483b1837361b08c1ab6")

    def test_updated_rough_adult_voice(self):
        for name in GROUPS[9][3].split():
            self.assertEqual(voice_for(name).voice_id,
                             "tc_676cda78bde49be9d17f38e0" if name in ("사오리", "키쿄")
                             else "tc_6aab6f4f07622ec83b7ec21a" if name == "아야메"
                             else "tc_620c51951c4454a25c855aab")

    def test_group_specific_pitch(self):
        high_adult_names = set(GROUPS[8][3].split())
        slow_child_names = set(GROUPS[3][3].split())
        rough_adult_names = set(GROUPS[9][3].split())
        for name, rule in VOICE_RULES.items():
            expected = 2 if name in high_adult_names or name in slow_child_names else 0
            if name in rough_adult_names:
                expected = -1
            if name in ("사키", "오웰", "검은"):
                expected = -2
            if name in ("데칼코마니", "아츠코", "아오이"):
                expected = -1
            if name == "아리우스":
                expected = 1
            if name == "리오":
                expected = 0
            if name == "히마리":
                expected = 2
            if name == "호시노":
                expected = 1
            if name == "지하생활자":
                expected = 2
            if name == "아로나":
                expected = -1
            if name == "치세":
                expected = 2
            if name == "방위차장":
                expected = 7
            if name == "카이저":
                expected = -5
            if name == "시민":
                expected = 3
            if name == "네루":
                expected = 0
            if name == "키쿄":
                expected = 1
            if name == "아카네":
                expected = 2
            if name == "골공트":
                expected = -3
            if name == "어부":
                expected = -4
            self.assertEqual(rule.pitch, expected, name)
        self.assertEqual(voice_for("미등록").pitch, 0)
        req = SpeechRequest(0, "대사", "dummy", speaker="아로나")
        body = tts_payload(req, voice_for("아로나").voice_id)
        self.assertEqual(body["output"]["audio_pitch"], -1)
        self.assertEqual(body["output"]["audio_tempo"], 1.2)
        adult = SpeechRequest(0, "대사", "dummy", speaker="아스나")
        adult_body = tts_payload(adult, voice_for("아스나").voice_id)
        self.assertEqual(adult_body["voice_id"], "tc_602bd483b1837361b08c1ab6")
        self.assertEqual(adult_body["output"]["audio_pitch"], 2)
        self.assertEqual(adult_body["output"]["audio_tempo"], 1.15)

    def test_slow_child_fifteen_percent_slower_and_two_semitones_higher(self):
        for name in GROUPS[3][3].split():
            rule = voice_for(name)
            self.assertEqual(rule.voice_id, "tc_5c547544fcfee90007fed454")
            self.assertEqual(rule.pitch, 1 if name == "호시노" else 2)
            self.assertAlmostEqual(rule.tempo(), 1.15 * .85)
            output = tts_payload(SpeechRequest(0, "테스트 대사", "dummy", speaker=name),
                                 rule.voice_id)["output"]
            self.assertEqual(output["audio_pitch"], 1 if name == "호시노" else 2)
            self.assertEqual(output["audio_tempo"], .9775)

    def test_cherino_name_ocr_alias(self):
        self.assertEqual(canonical_speaker("제리노"), "체리노")
        self.assertEqual(canonical_speaker("제리노 소속명"), "체리노")
        self.assertTrue(known_speaker("제리노"))
        self.assertEqual(voice_for("제리노"), voice_for("체리노"))
        self.assertEqual(voice_for("제리노").voice_id, "tc_65a8c82a7e7bded32947497e")
        from core import speech_text
        self.assertEqual(speech_text("제리노"), "제리노")

    def test_gehenna_aliases_use_rough_adult_voice(self):
        for name in ("게혠나", "게헨나", "게헌!나", "게헌!나 소속명"):
            self.assertEqual(canonical_speaker(name), "게헨나")
            self.assertTrue(known_speaker(name))
            rule = voice_for(name)
            self.assertEqual(rule.label, "게헨나")
            self.assertEqual(rule.voice_id, "tc_620c51951c4454a25c855aab")
            self.assertEqual(rule.tempo(), 1.0)
            self.assertEqual(rule.pitch, -1)
        from core import speech_text
        self.assertEqual(speech_text("게혠나 게헌!나"), "게혠나 게헌!나")

    def test_golgont_name_ocr_alias_does_not_rewrite_dialogue(self):
        self.assertEqual(canonical_speaker("고큦트"), "골공트")
        self.assertEqual(canonical_speaker("고큦트 소속명"), "골공트")
        self.assertEqual(voice_for("고큦트"), voice_for("골공트"))
        from core import speech_text
        self.assertEqual(speech_text("고큦트"), "고큦트")

    def test_toki_name_ocr_alias(self):
        self.assertEqual(canonical_speaker("토기"), "토키")
        self.assertEqual(canonical_speaker("토기 소속명"), "토키")
        self.assertTrue(known_speaker("토기"))
        self.assertEqual(voice_for("토기"), voice_for("토키"))
        from core import speech_text
        self.assertEqual(speech_text("토기를 만들었어."), "토기를 만들었어.")

    def test_himari_name_ocr_alias(self):
        self.assertEqual(canonical_speaker("하마리"), "히마리")
        self.assertEqual(canonical_speaker("하마리 세미나"), "히마리")
        self.assertTrue(known_speaker("하마리"))
        self.assertEqual(voice_for("하마리"), voice_for("히마리"))
        from core import speech_text
        self.assertEqual(speech_text("하마리"), "하마리")

    def test_ibuki_name_ocr_alias(self):
        self.assertEqual(canonical_speaker("이부기"), "이부키")
        self.assertEqual(canonical_speaker("이부기 소속명"), "이부키")
        self.assertTrue(known_speaker("이부기"))
        self.assertEqual(voice_for("이부기"), voice_for("이부키"))
        self.assertEqual(voice_for("이부기").voice_id, "tc_65a8c82a7e7bded32947497e")
        from core import speech_text
        self.assertEqual(speech_text("이부기"), "이부기")

    def test_all_registered_chieut_initial_names_have_exact_aliases(self):
        names = [name for name in VOICE_RULES
                 if 0 <= ord(name[0]) - 0xAC00 < 11172
                 and (ord(name[0]) - 0xAC00) // 588 == 14]
        self.assertEqual(len(names), 12)
        for name in names:
            misread = chr(ord(name[0]) - 2 * 588) + name[1:]
            self.assertEqual(canonical_speaker(misread), name)
            self.assertEqual(canonical_speaker(misread + " 소속명"), name)
            self.assertTrue(known_speaker(misread))
            self.assertEqual(voice_for(misread), voice_for(name))
            from core import speech_text
            self.assertEqual(speech_text(misread), misread)
        self.assertEqual(canonical_speaker("지아키"), "치아키")
        self.assertEqual(canonical_speaker("즈바키"), "츠바키")
        self.assertEqual(canonical_speaker("종학생회장"), "총학생회장")
        self.assertFalse(known_speaker("지아키아"))

    def test_saki_name_ocr_alias(self):
        self.assertEqual(canonical_speaker("사기"), "사키")
        self.assertEqual(canonical_speaker("사 기"), "사키")
        self.assertEqual(voice_for("사기"), voice_for("사키"))
        from core import speech_text
        self.assertEqual(speech_text("사기 사건이야."), "사기 사건이야.")

    def test_saki_restored_to_low_teen_preserves_individual_pitch(self):
        rule = voice_for("사키")
        self.assertEqual(rule.voice_id, "tc_67b68ff3ba5438793103bfab")
        self.assertEqual(rule.label, "사키")
        self.assertEqual(rule.pitch, -2)
        self.assertEqual(rule.tempo(), round(1.15 / 1.1, 6))
        self.assertEqual(voice_for("주리").pitch, 0)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="사키"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -2)

    def test_noa_moved_to_calm_adult(self):
        rule = voice_for("노아")
        self.assertEqual(rule.label, "노아")
        self.assertEqual(rule.voice_id, "tc_6aab6f4f07622ec83b7ec21a")
        self.assertEqual(rule.tempo(), 1.15)
        self.assertEqual(rule.pitch, 0)
        self.assertEqual(voice_for("노아 세미나"), rule)

    def test_ako_moved_to_calm_adult(self):
        rule = voice_for("아코")
        self.assertEqual(rule.label, "아코")
        self.assertEqual(rule.voice_id, "tc_6aab6f4f07622ec83b7ec21a")
        self.assertEqual(rule.tempo(), 1.15)
        self.assertEqual(rule.pitch, 0)

    def test_moe_moved_to_low_teen(self):
        rule = voice_for("모에")
        self.assertEqual(rule.label, "모에")
        self.assertEqual(rule.voice_id, "tc_67b68ff3ba5438793103bfab")
        self.assertEqual(rule.tempo(), round(1.15 / 1.1, 6))
        self.assertEqual(rule.pitch, 0)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="모에"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 0)
        self.assertEqual(output["audio_tempo"], round(1.15 / 1.1, 6))

    def test_former_rough_adult_has_minus_one_semitone_and_normal_speed(self):
        for name in GROUPS[9][3].split():
            rule = voice_for(name)
            self.assertEqual(rule.voice_id,
                             "tc_676cda78bde49be9d17f38e0" if name in ("사오리", "키쿄")
                             else "tc_6aab6f4f07622ec83b7ec21a" if name == "아야메"
                             else "tc_620c51951c4454a25c855aab")
            self.assertEqual(rule.pitch, 0 if name == "네루" else 1 if name == "키쿄" else -1)
            self.assertEqual(rule.tempo(), 1.1 if name == "아야메" else 1.0)
            req = SpeechRequest(0, "테스트 대사", "dummy", speaker=name)
            output = tts_payload(req, rule.voice_id)["output"]
            self.assertEqual(output["audio_pitch"], 0 if name == "네루" else 1 if name == "키쿄" else -1)
            self.assertEqual(output["audio_tempo"], 1.1 if name == "아야메" else 1.0)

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

    def test_known_affiliation_is_not_part_of_speaker(self):
        for text in ("준코미식연구회", "준코 미식 연구회", "준코 | 미식연구회"):
            self.assertEqual(canonical_speaker(text), "준코")
            self.assertEqual(voice_for(text).voice_id, "tc_6ae2b38a6c6f117dcc049386")
        self.assertEqual(canonical_speaker("아리스게임개발부"), "아리스")
        for text in ("준코아로나", "준코미식연구희", "준코알수없는문구"):
            self.assertEqual(voice_for(text).voice_id, DEFAULT_VOICE_ID)

    def test_raw_ocr_joined_affiliation_resolves_exact_name(self):
        engine = Mock()
        engine.recognize = AsyncMock(side_effect=["", "준코미식연구회"])
        result = asyncio.run(recognize_speaker(engine, Image.new("RGB", (300, 60))))
        self.assertEqual(result, "준코")

    def test_confirmed_speaker_does_not_flip_with_ocr_jitter(self):
        page = PageSpeaker()
        tracker = StableDialogue(stable_seconds=.3)
        spoken = []
        for index, raw in enumerate(("준코", "준코미식연구회", "준코",
                                     "준코미식연구희", "", "준코미식연구회",
                                     "미식연구회", "준코")):
            name = page.resolve(1, raw)
            ready = tracker.observe(name, "우와. 이즈미, 즐겨보면 어떨까?", index * .2)
            if ready:
                page.confirm(1, ready[0])
                spoken.append(ready)
        self.assertEqual(len(spoken), 1)
        self.assertEqual(spoken[0][0], "준코")
        # Never carry that speaker across a real page change.
        self.assertEqual(page.resolve(2, ""), "")
        self.assertEqual(voice_for(page.resolve(2, "???")).voice_id, DEFAULT_VOICE_ID)
        page.confirm(2, "아로나")
        self.assertEqual(page.resolve(2, ""), "아로나")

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
        from ocr import OCRReading
        async def recognize_dialogue(crop):
            return OCRReading("네.")
        engine.recognize_dialogue = recognize_dialogue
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
