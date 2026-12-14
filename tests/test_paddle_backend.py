import asyncio
import unittest
from unittest.mock import Mock

from PIL import Image

from paddle_ocr import KoreanPaddleOCR


class PaddleBackendTests(unittest.TestCase):
    def engine(self):
        engine = KoreanPaddleOCR.__new__(KoreanPaddleOCR)
        # No Paddle or numpy import/download is needed for adapter unit tests.
        pixels = Mock()
        pixels.__getitem__ = Mock(return_value=pixels)
        pixels.copy.return_value = pixels
        engine.np = Mock()
        engine.np.asarray.return_value = pixels
        engine.engine = Mock()
        return engine

    def test_line_coordinates_map_back_to_crop(self):
        engine = self.engine()
        engine.engine.ocr.return_value = [[
            [[[36, 36], [236, 36], [236, 76], [36, 76]], ("저, 저기……", .99)],
        ]]
        reading = asyncio.run(engine._read(Image.new("RGB", (200, 60)), False))
        self.assertEqual(reading.text, "저, 저기……")
        self.assertEqual(reading.boxes, ((10., 10., 100., 20.),))
        engine.engine.ocr.assert_called_once()

    def test_blank_detection(self):
        engine = self.engine()
        engine.engine.ocr.return_value = [None]
        reading = asyncio.run(engine._read(Image.new("RGB", (200, 60)), False))
        self.assertEqual(reading.text, "")
        self.assertEqual(reading.boxes, ())

    def test_detected_words_are_not_treated_as_separate_speaker_lines(self):
        engine = self.engine()
        box = [[36, 36], [236, 36], [236, 76], [36, 76]]
        engine.engine.ocr.return_value = [[
            [box, ("검은", .99)], [box, ("양복", .99)],
        ]]
        reading = asyncio.run(engine._read(Image.new("RGB", (200, 60)), False))
        self.assertEqual(reading.text, "검은 양복")
