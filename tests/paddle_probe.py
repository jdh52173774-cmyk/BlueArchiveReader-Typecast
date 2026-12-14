"""Compare Korean PaddleOCR on explicitly supplied local images (no TTS)."""
import argparse
import json
import os
from pathlib import Path
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="+", type=Path)
    args = parser.parse_args()
    # Model downloads are allowed; input image pixels stay on this computer.
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    from paddleocr import PaddleOCR
    from PIL import Image, ImageOps
    import numpy as np

    cache = Path(os.environ["LOCALAPPDATA"]) / "BlueArchiveReader" / "paddle-models"
    engine = PaddleOCR(
        lang="korean", use_gpu=False, use_angle_cls=False, show_log=False,
        enable_mkldnn=False, cpu_threads=2,
        det_model_dir=str(cache / "det"),
        rec_model_dir=str(cache / "rec"),
        cls_model_dir=str(cache / "cls"),
    )
    for path in args.images:
        image = Image.open(path).convert("RGB")
        for scale in (1, 2):
            scaled = image.resize((image.width * scale, image.height * scale),
                                  Image.Resampling.LANCZOS)
            # Leave a margin for characters touching a crop edge.
            scaled = ImageOps.expand(scaled, border=16, fill=(30, 40, 50))
            started = time.monotonic()
            result = engine.ocr(np.asarray(scaled)[:, :, ::-1].copy(), cls=False)
            lines = [
                {"text": item[1][0], "confidence": round(float(item[1][1]), 4)}
                for page in (result or []) if page for item in page
            ]
            print(json.dumps({"image": path.name, "scale": scale, "lines": lines,
                              "seconds": round(time.monotonic() - started, 3)},
                             ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
