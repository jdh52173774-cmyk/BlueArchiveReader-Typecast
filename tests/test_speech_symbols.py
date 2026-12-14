import unittest
from core import BRACKET_SYMBOLS, pause_only, speech_text
from typecast_speech import SpeechRequest, tts_payload
from speaker_voices import DEFAULT_VOICE_ID


class SpeechSymbolTests(unittest.TestCase):
    def test_brackets_not_read_contents_kept(self):
        self.assertEqual(speech_text("안녕<선생님> [준코] (웃으며) {네}"),
                         "안녕 선생님 준코 웃으며 네")
        self.assertEqual(speech_text("선생님(준코)안녕"), "선생님 준코 안녕")

    def test_fullwidth_and_all_configured_brackets(self):
        text = speech_text("대사" + BRACKET_SYMBOLS + "계속")
        self.assertEqual(text, "대사 계속")

    def test_emotional_punctuation_and_pause_marks_preserved(self):
        self.assertEqual(speech_text("[네?] (와!) 저... ㅡ"), "네? 와! 저... ㅡ")
        self.assertTrue(pause_only("[...]"))
        self.assertFalse(pause_only("()"))
        self.assertEqual(speech_text("(),"), ",")

    def test_request_sends_clean_body_not_bracket_names(self):
        req = SpeechRequest(0, "[안녕] (선생님)?", "dummy", True, "(이전) 대사")
        body = tts_payload(req, DEFAULT_VOICE_ID)
        self.assertEqual(body["text"], "안녕 선생님?")
        self.assertEqual(body["prompt"]["previous_text"], "이전 대사")
        self.assertEqual(req.text, "[안녕] (선생님)?")  # OCR display unchanged.


if __name__ == "__main__":
    unittest.main()
