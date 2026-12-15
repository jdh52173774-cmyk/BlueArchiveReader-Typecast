import unittest

from character_voices import CHARACTER_VOICES
from speaker_voices import build_voice_rules, voice_for
from typecast_speech import SpeechRequest, tts_payload


class IndividualVoiceTests(unittest.TestCase):
    def test_all_216_have_explicit_independent_settings(self):
        self.assertEqual(len(CHARACTER_VOICES), 216)
        rules = build_voice_rules(CHARACTER_VOICES)
        self.assertEqual(len({id(rule) for rule in rules.values()}), 216)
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
        for name in ("네루", "카스미", "게헨나", "노도카"):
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
        self.assertEqual(voice_for("히마리").pitch, 0)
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
