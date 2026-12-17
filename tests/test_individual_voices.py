import unittest

from character_voices import CHARACTER_VOICES
from speaker_voices import build_voice_rules, voice_for
from typecast_speech import SpeechRequest, tts_payload


class IndividualVoiceTests(unittest.TestCase):
    def test_all_226_have_explicit_independent_settings(self):
        self.assertEqual(len(CHARACTER_VOICES), 226)
        rules = build_voice_rules(CHARACTER_VOICES)
        self.assertEqual(len({id(rule) for rule in rules.values()}), 226)
        for name, (voice_id, tempo, pitch) in CHARACTER_VOICES.items():
            self.assertEqual(rules[name].label, name)
            self.assertEqual(rules[name].voice_id, voice_id)
            self.assertEqual(rules[name].tempo(), tempo)
            self.assertEqual(rules[name].tempo(base=1.8), tempo)
            self.assertEqual(rules[name].pitch, pitch)

    def test_editing_one_student_does_not_change_another_with_same_voice(self):
        before = build_voice_rules(CHARACTER_VOICES)
        settings = dict(CHARACTER_VOICES)
        ident, tempo, pitch = settings["이부키"]
        settings["이부키"] = (ident, .9, -3)
        after = build_voice_rules(settings)
        self.assertEqual(after["이부키"].pitch, -3)
        self.assertEqual(after["이부키"].tempo(), .9)
        for name in before:
            if name != "이부키":
                self.assertEqual(after[name], before[name], name)

    def test_rough_voice_minus_one_semitone_is_in_api_payload(self):
        for name in ("카스미", "게헨나", "노도카"):
            rule = voice_for(name)
            output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker=name),
                                 rule.voice_id)["output"]
            self.assertEqual(output["audio_pitch"], -1)
            self.assertEqual(output["audio_tempo"], 1.0)

    def test_saori_has_independent_elegant_voice_tuning(self):
        rule = voice_for("사오리")
        self.assertEqual(rule.voice_id, "tc_676cda78bde49be9d17f38e0")
        self.assertEqual(rule.pitch, -1)
        self.assertEqual(rule.tempo(), 1.0)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="사오리"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -1)
        self.assertEqual(output["audio_tempo"], 1.0)
        self.assertEqual(voice_for("히마리").pitch, 2)
        self.assertEqual(voice_for("히마리").tempo(), 1.15)

    def test_orwell_has_independent_low_male_voice(self):
        rule = voice_for("오웰")
        self.assertEqual(rule.voice_id, "tc_67e38d8c771b5511659c4534")
        self.assertEqual(rule.label, "오웰")
        self.assertEqual(rule.pitch, -2)
        self.assertEqual(rule.tempo(), .9)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="오웰"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -2)
        self.assertEqual(output["audio_tempo"], .9)
        self.assertEqual(voice_for("시바").pitch, 0)
        self.assertEqual(voice_for("시바").tempo(), 1.15)

    def test_default_voice_is_elegant_without_student_specific_tuning(self):
        rule = voice_for("")
        self.assertEqual(rule.voice_id, "tc_676cda78bde49be9d17f38e0")
        self.assertEqual(rule.tempo(), 1.15)
        self.assertEqual(rule.pitch, 0)
        self.assertEqual(voice_for("미등록이름"), rule)
        self.assertEqual(voice_for("사오리").pitch, -1)

    def test_himari_independent_plus_two_pitch(self):
        rule = voice_for("히마리")
        self.assertEqual(rule.pitch, 2)
        self.assertEqual(rule.tempo(), 1.15)
        self.assertEqual(voice_for("하마리"), rule)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="히마리"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 2)
        self.assertEqual(voice_for("").pitch, 0)

    def test_rio_independent_elegant_voice_tuning(self):
        rule = voice_for("리오")
        self.assertEqual(rule.voice_id, "tc_676cda78bde49be9d17f38e0")
        self.assertEqual(rule.pitch, 0)
        self.assertEqual(rule.tempo(), .95)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="리오"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 0)
        self.assertEqual(output["audio_tempo"], .95)
        self.assertEqual(voice_for("노아").pitch, 0)

    def test_ayame_independent_calm_adult_tuning(self):
        rule = voice_for("아야메")
        self.assertEqual(rule.voice_id, "tc_6aab6f4f07622ec83b7ec21a")
        self.assertEqual(rule.pitch, -1)
        self.assertEqual(rule.tempo(), 1.1)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="아야메"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -1)
        self.assertEqual(output["audio_tempo"], 1.1)
        self.assertEqual(voice_for("네루").tempo(), 1.0)

    def test_arona_independent_pitch_and_speed(self):
        rule = voice_for("아로나")
        self.assertEqual(rule.voice_id, "tc_6ae2b38a6c6f117dcc049386")
        self.assertEqual(rule.pitch, -1)
        self.assertEqual(rule.tempo(), 1.2)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="아로나"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -1)
        self.assertEqual(output["audio_tempo"], 1.2)
        self.assertEqual(voice_for("소라").pitch, 0)
        self.assertEqual(voice_for("소라").tempo(), 1.15)

    def test_prana_independent_elegant_voice(self):
        rule = voice_for("프라나")
        self.assertEqual(rule.voice_id, "tc_676cda78bde49be9d17f38e0")
        self.assertEqual(rule.tempo(), 1.045455)
        self.assertEqual(rule.pitch, 0)
        self.assertEqual(voice_for("후우카").voice_id, "tc_6699eb5749dfac016c29445c")

    def test_hoshino_independent_plus_one_pitch(self):
        rule = voice_for("호시노")
        self.assertEqual(rule.pitch, 1)
        self.assertEqual(rule.tempo(), .9775)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="호시노"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 1)
        self.assertEqual(voice_for("미유").pitch, 2)

    def test_kei_independent_speed(self):
        rule = voice_for("케이")
        self.assertEqual(rule.tempo(), .95)
        self.assertEqual(rule.pitch, 0)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="케이"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_tempo"], .95)
        self.assertEqual(voice_for("모에").tempo(), 1.045455)

    def test_owner_independent_low_male_voice(self):
        rule = voice_for("주인")
        self.assertEqual(rule.voice_id, "tc_67e38d8c771b5511659c4534")
        self.assertEqual(rule.pitch, 0)
        self.assertEqual(rule.tempo(), 1.15)

    def test_kikyou_independent_elegant_voice_tuning(self):
        rule = voice_for("키쿄")
        self.assertEqual(rule.voice_id, "tc_676cda78bde49be9d17f38e0")
        self.assertEqual(rule.pitch, 1)
        self.assertEqual(rule.tempo(), 1.0)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="키쿄"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 1)
        self.assertEqual(output["audio_tempo"], 1.0)
        self.assertEqual(voice_for("카스미").pitch, -1)

    def test_fisherman_independent_low_male_tuning(self):
        rule = voice_for("어부")
        self.assertEqual(rule.voice_id, "tc_67e38d8c771b5511659c4534")
        self.assertEqual(rule.pitch, -4)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="어부"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -4)

    def test_black_suit_independent_minus_two_pitch(self):
        rule = voice_for("검은양복")
        self.assertEqual(rule.pitch, -2)
        self.assertEqual(rule.tempo(), 1.15)
        self.assertEqual(voice_for("검은 양복"), rule)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="검은양복"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -2)
        self.assertEqual(voice_for("시바").pitch, 0)

    def test_golgont_independent_low_male_tuning(self):
        rule = voice_for("골공트")
        self.assertEqual(rule.voice_id, "tc_67e38d8c771b5511659c4534")
        self.assertEqual(rule.pitch, -3)
        self.assertEqual(rule.tempo(), 1.2)
        self.assertEqual(voice_for("고큦트"), rule)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="고큦트"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -3)
        self.assertEqual(output["audio_tempo"], 1.2)

    def test_kuzunoha_independent_voice(self):
        rule = voice_for("쿠즈노하")
        self.assertEqual(rule.voice_id, "tc_602bd483b1837361b08c1ab6")
        self.assertEqual(rule.pitch, 0)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="쿠즈노하"),
                             rule.voice_id)
        self.assertEqual(output["voice_id"], "tc_602bd483b1837361b08c1ab6")
        self.assertEqual(output["output"]["audio_pitch"], 0)

    def test_akane_independent_plus_two_pitch(self):
        rule = voice_for("아카네")
        self.assertEqual(rule.pitch, 2)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="아카네"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 2)
        self.assertEqual(voice_for("하루나").pitch, 0)

    def test_neru_independent_original_pitch(self):
        rule = voice_for("네루")
        self.assertEqual(rule.voice_id, "tc_620c51951c4454a25c855aab")
        self.assertEqual(rule.pitch, 0)
        self.assertEqual(rule.tempo(), 1.0)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="네루"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 0)
        self.assertEqual(voice_for("카스미").pitch, -1)

    def test_citizen_independent_high_male_tuning(self):
        rule = voice_for("시민")
        self.assertEqual(rule.voice_id, "tc_69fc0cff784968297fb45daa")
        self.assertEqual(rule.pitch, 3)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="시민"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 3)
        self.assertEqual(output["audio_tempo"], 1.15)

    def test_kaiser_independent_low_male_tuning(self):
        rule = voice_for("카이저")
        self.assertEqual(rule.voice_id, "tc_67e38d8c771b5511659c4534")
        self.assertEqual(rule.pitch, -5)
        self.assertEqual(rule.tempo(), 1.25)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="카이저"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -5)
        self.assertEqual(output["audio_tempo"], 1.25)
        self.assertEqual(voice_for("시바").pitch, 0)

    def test_aoi_independent_pitch_and_speed(self):
        rule = voice_for("아오이")
        self.assertEqual(rule.voice_id, "tc_66e266f9c568136dce8164e5")
        self.assertEqual(rule.pitch, -1)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="아오이"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -1)
        self.assertEqual(output["audio_tempo"], 1.15)
        self.assertEqual(voice_for("노아").pitch, 0)
        self.assertEqual(voice_for("노아").tempo(), 1.15)

    def test_defense_deputy_has_independent_voice_and_pitch(self):
        rule = voice_for("방위차장")
        self.assertEqual(rule.voice_id, "tc_66bf0dd95e009c61025eb27f")
        self.assertEqual(rule.pitch, 7)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="방위차장"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 7)
        self.assertEqual(output["audio_tempo"], 1.15)

    def test_mangryangz_has_independent_bright_child_voice(self):
        rule = voice_for("망량즈")
        self.assertEqual(rule.voice_id, "tc_6ae2b38a6c6f117dcc049386")
        self.assertEqual(rule.tempo(), 1.15)
        self.assertEqual(rule.pitch, 0)

    def test_chise_independent_pitch_and_speed(self):
        rule = voice_for("치세")
        self.assertEqual(rule.voice_id, "tc_5c3c52caea9791000747155c")
        self.assertEqual(rule.pitch, 2)
        self.assertEqual(rule.tempo(), .85)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="치세"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 2)
        self.assertEqual(output["audio_tempo"], .85)
        self.assertEqual(voice_for("하루카").pitch, 0)
        self.assertEqual(voice_for("하루카").tempo(), .958333)

    def test_yinyang_member_has_independent_bright_child_voice(self):
        rule = voice_for("음양부원")
        self.assertEqual(rule.voice_id, "tc_6ae2b38a6c6f117dcc049386")
        self.assertEqual(rule.pitch, 0)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="음양부원"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 0)
        self.assertEqual(output["audio_tempo"], 1.15)

    def test_hyakkiyako_has_independent_high_teen_voice(self):
        rule = voice_for("백화요란")
        self.assertEqual(rule.voice_id, "tc_65c47f4f7e237f1cb0a80380")
        self.assertEqual(rule.pitch, 0)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="백화요란"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 0)
        self.assertEqual(output["audio_tempo"], 1.15)

    def test_underground_dweller_has_independent_high_male_tuning(self):
        rule = voice_for("지하생활자")
        self.assertEqual(rule.voice_id, "tc_69fc0cff784968297fb45daa")
        self.assertEqual(rule.pitch, 2)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="지하생활자"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], 2)
        self.assertEqual(output["audio_tempo"], 1.15)
        self.assertEqual(voice_for("데카르트").pitch, 0)

    def test_arius_has_independent_low_teen_tuning(self):
        rule = voice_for("아리우스")
        self.assertEqual(rule.voice_id, "tc_67b68ff3ba5438793103bfab")
        self.assertEqual(rule.tempo(), 1.0)
        self.assertEqual(rule.pitch, 1)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="아리우스"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_tempo"], 1.0)
        self.assertEqual(output["audio_pitch"], 1)
        self.assertEqual(voice_for("모에").pitch, 0)

    def test_atsuko_has_independent_minus_one_pitch(self):
        rule = voice_for("아츠코")
        self.assertEqual(rule.voice_id, "tc_6aab6f4f07622ec83b7ec21a")
        self.assertEqual(rule.pitch, -1)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="아츠코"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -1)
        self.assertEqual(voice_for("노아").pitch, 0)

    def test_decalcomanie_has_independent_minus_one_pitch(self):
        rule = voice_for("데칼코마니")
        self.assertEqual(rule.pitch, -1)
        self.assertEqual(rule.tempo(), 1.15)
        output = tts_payload(SpeechRequest(0, "테스트", "dummy", speaker="데칼코마니"),
                             rule.voice_id)["output"]
        self.assertEqual(output["audio_pitch"], -1)
        self.assertEqual(voice_for("데카르트").pitch, 0)

    def test_reject_out_of_range_per_student_values(self):
        ident = CHARACTER_VOICES["사키"][0]
        for tempo, pitch in ((1.15, 13), (1.15, -13), (float("nan"), 0), (0, 0)):
            with self.assertRaises(ValueError):
                build_voice_rules({"사키": (ident, tempo, pitch)})
