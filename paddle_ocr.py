"""Optional Korean PaddleOCR backend. Recognition runs entirely locally."""
from pathlib import Path
import os

from PIL import Image, ImageOps

from ocr import OCRReading, WindowsOCR
from vision import prepare_text, text_mask


class KoreanPaddleOCR(WindowsOCR):
    def __init__(self):
        import numpy as np
        from paddleocr import PaddleOCR

        self.np = np
        cache = Path(os.environ["LOCALAPPDATA"]) / "BlueArchiveReader" / "paddle-models"
        self.engine = PaddleOCR(
            lang="korean", use_gpu=False, use_angle_cls=False, show_log=False,
            enable_mkldnn=False, cpu_threads=2,
            det_model_dir=str(cache / "det"), rec_model_dir=str(cache / "rec"),
            cls_model_dir=str(cache / "cls"),
        )

    async def _read(self, image, enhance=True):
        offset_x = offset_y = 0
        if enhance:
            bounds = text_mask(image).getbbox()
            if bounds is not None:
                offset_x, offset_y = bounds[0] - 16, bounds[1] - 16
            image = prepare_text(image)
        scale, border = 2, 16
        image = image.convert("RGB").resize(
            (image.width * scale, image.height * scale), Image.Resampling.LANCZOS)
        image = ImageOps.expand(image, border=border, fill=(30, 40, 50))
        pixels = self.np.asarray(image)[:, :, ::-1].copy()
        result = self.engine.ocr(pixels, cls=False)
        lines, boxes = [], []
        for page in result or []:
            for points, (text, confidence) in page or []:
                if not text.strip():
                    continue
                xs, ys = zip(*points)
                boxes.append(((min(xs) - border) / scale + offset_x,
                              (min(ys) - border) / scale + offset_y,
                              (max(xs) - min(xs)) / scale,
                              (max(ys) - min(ys)) / scale))
                lines.append(text)
        # Paddle's detector often returns individual words, not whole lines.
        # Do not make normalize_speaker() discard all but the first word.
        return OCRReading(" ".join(lines), boxes=tuple(boxes))
