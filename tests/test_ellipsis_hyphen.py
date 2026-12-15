import unittest

from core import pause_only, speech_text


class EllipsisHyphenTests(unittest.TestCase):
    def test_ocr_hyphen_after_ellipsis_is_not_spoken(self):
        for text in ("•••-", "••• -", "...-", "……-", "⋯—", "···－"):
            cleaned = speech_text(text)
            self.assertTrue(pause_only(cleaned), text)
            self.assertNotIn("-", cleaned)

    def test_dialogue_words_are_preserved(self):
        self.assertEqual(speech_text("저기•••- 선생님"), "저기••• 선생님")
        self.assertEqual(speech_text("잠깐...-!"), "잠깐...!")

    def test_all_hyphens_and_dashes_are_silent(self):
        self.assertEqual(speech_text("A-B"), "A B")
        self.assertEqual(speech_text("안녕-"), "안녕")
        for dash in "-‐‑‒–—―−﹘﹣－":
            self.assertTrue(pause_only(speech_text(dash)))
            self.assertEqual(speech_text("안녕" + dash + "선생님"), "안녕 선생님")
