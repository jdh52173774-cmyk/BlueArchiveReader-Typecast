import asyncio
import unittest
from unittest.mock import AsyncMock

from PIL import Image, ImageDraw
from ocr import OCRReading, WindowsOCR
from vision import prepare_text


class ContextSpeakerTests(unittest.TestCase):
    def image(self):
        image = Image.new("RGB", (250, 60), "#203040")
        draw = ImageDraw.Draw(image)
        draw.rectangle((10, 10, 39, 44), outline="white", width=3)
        draw.rectangle((50, 10, 79, 44), outline="white", width=3)
        return image

    def engine(self, image, names, inside=True):
        engine = WindowsOCR.__new__(WindowsOCR)
        names = iter(names)
        width = prepare_text(image).width
        async def read(combined, enhance):
            name = next(names)
            boundary = combined.width - width
            x = boundary + 16 if inside else 16
            return OCRReading("안내 " + name, boxes=(
                (16, 16, 25, 30), (x, 16, 40, 30)))
        engine._read = AsyncMock(side_effect=read)
        return engine

    def test_two_contexts_must_agree_on_registered_name(self):
        image = self.image()
        engine = self.engine(image, ("유즈", "유즈"))
        self.assertEqual(asyncio.run(engine.recognize_context_speaker(image)), "유즈")
        self.assertEqual(engine._read.await_count, 2)

    def test_differing_registered_names_are_not_guessed(self):
        image = self.image()
        engine = self.engine(image, ("유즈", "미유"))
        self.assertEqual(asyncio.run(engine.recognize_context_speaker(image)), "")

    def test_guide_area_is_never_used_as_student_name(self):
        image = self.image()
        engine = self.engine(image, ("유즈", "유즈"), inside=False)
        self.assertEqual(asyncio.run(engine.recognize_context_speaker(image)), "")

    def test_unknown_name_is_not_accepted(self):
        image = self.image()
        engine = self.engine(image, ("미등록이름", "미등록이름"))
        self.assertEqual(asyncio.run(engine.recognize_context_speaker(image)), "")
