import queue
import threading
import unittest
from unittest.mock import Mock, patch

from app import ReaderApp
from typecast_speech import SpeechService


class VolumeTests(unittest.TestCase):
    def test_volume_clamp_and_validation(self):
        with patch.dict("sys.modules", {"pygame": Mock()}):
            service = SpeechService(queue.Queue())
            try:
                self.assertEqual(service.get_volume(), 1.0)
                service.set_volume(.35)
                self.assertEqual(service.get_volume(), .35)
                service.set_volume(-1)
                self.assertEqual(service.get_volume(), 0)
                service.set_volume(2)
                self.assertEqual(service.get_volume(), 1)
                for bad in (float("nan"), float("inf")):
                    with self.assertRaises(ValueError):
                        service.set_volume(bad)
            finally:
                service.close()

    def test_slider_maps_percent_to_local_volume_only(self):
        app = ReaderApp.__new__(ReaderApp)
        app.volume_label = Mock()
        app.speech = Mock()
        app.change_volume("42.4")
        app.volume_label.set.assert_called_once_with("42%")
        app.speech.set_volume.assert_called_once_with(.42)
        app.speech.say.assert_not_called()

    def test_playback_volume_changes_without_new_synthesis(self):
        events = queue.Queue()
        pygame = Mock()
        pygame.mixer.get_init.return_value = True
        playing = threading.Event()
        changed = threading.Event()
        finish = threading.Event()
        def get_busy():
            playing.set()
            return not finish.is_set()
        def set_volume(value):
            if value == .25:
                changed.set()
        pygame.mixer.music.get_busy.side_effect = get_busy
        pygame.mixer.music.set_volume.side_effect = set_volume
        with patch.dict("sys.modules", {"pygame": pygame}):
            service = SpeechService(events)
            try:
                with patch.object(service, "_audio", return_value=b"RIFF") as audio:
                    service.say("테스트", key="dummy-key")
                    self.assertTrue(playing.wait(3))
                    service.set_volume(.25)
                    self.assertTrue(changed.wait(3))
                    finish.set()
                    while True:
                        kind, value = events.get(timeout=3)
                        self.assertNotEqual(kind, "speech_error", value)
                        if kind == "speech_finished":
                            break
                    audio.assert_called_once()
                    pygame.mixer.music.set_volume.assert_any_call(1.0)
                    pygame.mixer.music.set_volume.assert_any_call(.25)
            finally:
                service.close()


if __name__ == "__main__":
    unittest.main()
