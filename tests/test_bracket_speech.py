import queue
import threading
import unittest
from unittest.mock import Mock, patch

from core import readable, speech_text
from speaker_voices import DEFAULT_VOICE_ID
from typecast_speech import SpeechRequest, SpeechService, synthesize_request


class BracketSpeechTests(unittest.TestCase):
    def request(self, text):
        service = SpeechService.__new__(SpeechService)
        service.pending = queue.Queue()
        service.lock = threading.Lock()
        service.generation = 0
        service.closed = threading.Event()
        service.say(text, key="dummy")
        return service.pending.get_nowait()

    def test_leading_brackets_reduce_volume_without_removing_contents(self):
        for opening, closing in (("(", ")"), ("（", "）"), ("[", "]"), ("「", "」")):
            req = self.request(f"  {opening}그, 그러니까 나한테 물어봐도……!{closing}")
            self.assertAlmostEqual(req.playback_gain, 10 ** (-10 / 20))
            self.assertEqual(req.text, "그, 그러니까 나한테 물어봐도……!")

    def test_next_unbracketed_line_returns_to_normal_gain(self):
        self.assertAlmostEqual(self.request("(속마음)").playback_gain, 10 ** (-10 / 20))
        self.assertEqual(self.request("보통 대사 (설명)").playback_gain, 1.0)

    def test_trailing_exclamation_is_not_a_standalone_api_segment(self):
        session = Mock()
        session.post.return_value.status_code = 200
        session.post.return_value.content = b"RIFF"
        req = self.request("(그, 그러니까 나한테 물어봐도……!)")
        synthesize_request(session, req, DEFAULT_VOICE_ID)
        segments = session.post.call_args.kwargs["json"]["segments"]
        tts = [segment for segment in segments if segment["type"] == "tts"]
        self.assertEqual(len(tts), 1)
        self.assertEqual(tts[0]["text"], "그, 그러니까 나한테 물어봐도")
        self.assertTrue(all(readable(segment["text"]) for segment in tts))
        self.assertEqual(segments[-1], {"type": "pause", "duration_seconds": .5})
        self.assertNotIn("playback_gain", tts[0])

    def test_local_playback_applies_gain_without_muting_next_line(self):
        pygame = Mock()
        pygame.mixer.get_init.return_value = True
        pygame.mixer.music.get_busy.return_value = False
        events = queue.Queue()
        with patch.dict("sys.modules", {"pygame": pygame}):
            service = SpeechService(events)
            try:
                service.set_volume(.8)
                with patch.object(service, "_audio", return_value=b"RIFF"):
                    for text, expected in (("(속마음)", .8 * 10 ** (-10 / 20)),
                                           ("보통 대사", .8)):
                        generation = service.say(text, key="dummy")
                        while True:
                            kind, value = events.get(timeout=3)
                            self.assertNotEqual(kind, "speech_error", value)
                            if kind == "speech_finished" and value == generation:
                                break
                        self.assertAlmostEqual(
                            pygame.mixer.music.set_volume.call_args.args[0], expected)
                self.assertEqual(service.get_volume(), .8)
            finally:
                service.close()
