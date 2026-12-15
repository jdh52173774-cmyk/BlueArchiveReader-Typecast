"""Windows built-in OCR. Pixels never leave this computer."""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, replace
from difflib import SequenceMatcher

from PIL import Image
from vision import prepare_text, text_mask, words_cover_visible_text


@dataclass(frozen=True)
class OCRReading:
    text: str
    complete: bool = True
    boxes: tuple = ()
    reason: str = ""


STROKE_PAIRS = {frozenset((0, 15)), frozenset((12, 14))}  # ㄱ/ㅋ, ㅈ/ㅊ


def _syllable(char):
    value = ord(char) - 0xAC00
    return divmod(value, 588) if 0 <= value < 11172 else None


def needs_stroke_check(text):
    return any((part := _syllable(char)) is not None and part[0] in (0, 15, 12, 14)
               for char in text)


def stroke_conflict(first, second):
    """Detect differing stroke-pair initials, never replace legitimate words."""
    first = "".join(c for c in first if c.isalnum())
    second = "".join(c for c in second if c.isalnum())
    for tag, a, b, c, d in SequenceMatcher(None, first, second, autojunk=False).get_opcodes():
        if tag != "replace" or b - a != d - c:
            continue
        for left, right in zip(first[a:b], second[c:d]):
            lp, rp = _syllable(left), _syllable(right)
            if (lp is not None and rp is not None and lp[1] == rp[1]
                    and frozenset((lp[0], rp[0])) in STROKE_PAIRS):
                return True
    return False


def prefer_observed_kieuk(first, second):
    """Use the user's ㅋ preference when two OCR passes disagree at a position."""
    positions = [i for i, char in enumerate(first) if char.isalnum()]
    left = "".join(first[i] for i in positions)
    right = "".join(char for char in second if char.isalnum())
    result = list(first)
    for tag, a, b, c, d in SequenceMatcher(None, left, right, autojunk=False).get_opcodes():
        if tag != "replace" or b - a != d - c:
            continue
        for index, other in zip(range(a, b), right[c:d]):
            lp, rp = _syllable(left[index]), _syllable(other)
            if (lp is not None and rp is not None and lp[1] == rp[1]
                    and lp[0] == 0 and rp[0] == 15):
                result[positions[index]] = other
    return "".join(result)


class KieukHistory:
    """Prefer ㅋ only at positions observed as BOTH ㄱ and ㅋ on one page."""
    def __init__(self):
        self.seen = {}

    def apply(self, text, record=True):
        chars = [c for c in text if c.isalnum()]
        key = "".join(chr(ord(c) - 15 * 588) if (p := _syllable(c)) and p[0] == 15
                      else c for c in chars)
        if record and key not in self.seen:
            if len(self.seen) >= 16:
                self.seen.pop(next(iter(self.seen)))
            self.seen[key] = {}
        positions = self.seen.get(key, {})
        if record:
            for index, char in enumerate(chars):
                part = _syllable(char)
                if part is not None and part[0] in (0, 15):
                    positions.setdefault(index, set()).add(part[0])
        result, index = [], 0
        for char in text:
            if char.isalnum():
                part = _syllable(char)
                if part is not None and part[0] == 0 and positions.get(index) == {0, 15}:
                    char = chr(ord(char) + 15 * 588)
                index += 1
            result.append(char)
        return "".join(result)


class WindowsOCR:
    def reset_page(self, epoch):
        if getattr(self, "_stroke_epoch", None) != epoch:
            self._stroke_epoch = epoch
            self._dialogue_strokes = KieukHistory()
            self._name_strokes = KieukHistory()
            self._dialogue_cache = None

    def _resolve_reading(self, reading, record=True):
        if not hasattr(self, "_dialogue_strokes"):
            self._dialogue_strokes = KieukHistory()
        return replace(reading, text=self._dialogue_strokes.apply(reading.text, record))

    def __init__(self):
        from winsdk.windows.globalization import Language
        from winsdk.windows.media.ocr import OcrEngine
        self.engine = OcrEngine.try_create_from_language(Language("ko"))
        if self.engine is None:
            raise RuntimeError(
                "Windows 한국어 OCR이 없습니다. Windows 설정 → 시간 및 언어 → 언어 및 지역에서 "
                "한국어 언어 옵션의 ‘광학 문자 인식’을 설치한 뒤 다시 실행하세요."
            )
        self.max_dimension = OcrEngine.max_image_dimension
        self.enable_stroke_fallback = True

    async def recognize(self, image: Image.Image, enhance=True) -> str:
        if not hasattr(self, "_name_strokes"):
            self._name_strokes = KieukHistory()
        return self._name_strokes.apply((await self._read(image, enhance)).text)

    async def recognize_short_speaker(self, image):
        """Windows OCR may ignore a single Hangul glyph. Require two matching
        reads of duplicated *pixels*, not guessed text or affiliation aliases."""
        from speaker_voices import known_speaker
        bounds = text_mask(image).getbbox()
        if bounds is None:
            return ""
        width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
        if height < 12 or not .45 <= width / height <= 1.4:
            return ""
        prepared = prepare_text(image)
        gap = 16
        repeated = Image.new("L", (prepared.width * 2 + gap, prepared.height), 255)
        repeated.paste(prepared, (0, 0))
        repeated.paste(prepared, (prepared.width + gap, 0))
        reading = await self._read(repeated, False)
        compact = re.sub(r"\s+", "", reading.text)
        if (len(compact) != 2 or compact[0] != compact[1]
                or not known_speaker(compact[0]) or len(reading.boxes) != 2):
            return ""
        centers = sorted(x + w / 2 for x, y, w, h in reading.boxes)
        if not (0 <= centers[0] < prepared.width
                and prepared.width + gap <= centers[1] < repeated.width):
            return ""
        return compact[0]

    async def recognize_context_speaker(self, image):
        """Add neutral visual context for short labels Windows OCR ignores.
        Only accept matching registered names read inside the original crop
        under two different guide labels. Guide pixels are never returned."""
        from PIL import ImageDraw, ImageFont
        from pathlib import Path
        import os
        from speaker_voices import known_speaker
        bounds = text_mask(image).getbbox()
        if bounds is None:
            return ""
        width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
        if height < 12 or not .45 <= width / height <= 3.2:
            return ""
        try:
            font = ImageFont.truetype(
                str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "malgunbd.ttf"),
                height)
        except OSError:
            return ""
        prepared, matches = prepare_text(image), []
        for guide in ("이름", "화자"):
            bbox = font.getbbox(guide)
            label = Image.new("L", (bbox[2] - bbox[0] + 32, prepared.height), 255)
            ImageDraw.Draw(label).text((16 - bbox[0], 16 - bbox[1]), guide, font=font, fill=0)
            boundary = label.width + 16
            combined = Image.new("L", (boundary + prepared.width, prepared.height), 255)
            combined.paste(label, (0, 0))
            combined.paste(prepared, (boundary, 0))
            reading = await self._read(combined, False)
            words = reading.text.split()
            if len(words) != len(reading.boxes):
                return ""
            name = "".join(word for word, (x, y, w, h) in zip(words, reading.boxes)
                           if x >= boundary and x + w <= combined.width)
            if not known_speaker(name):
                return ""
            matches.append(name)
        return matches[0] if matches[0] == matches[1] else ""

    async def recognize_dialogue(self, image: Image.Image) -> OCRReading:
        # Reuse a verified result for identical pixels. Unverified readings
        # still retry, and reset_page() invalidates this cache.
        enabled = getattr(self, "enable_stroke_fallback", False)
        key = (image.mode, image.size, image.tobytes()) if enabled else None
        cached = getattr(self, "_dialogue_cache", None)
        if key is not None and cached is not None and cached[0] == key:
            return cached[1]
        result = await self._recognize_dialogue(image)
        if key is not None and result.complete:
            self._dialogue_cache = (key, result)
        return result

    async def _recognize_dialogue(self, image: Image.Image) -> OCRReading:
        """Prefer original lettering; use cleanup only if original is incomplete."""
        mask = text_mask(image)
        raw = self._resolve_reading(await self._read(image, False))
        enhanced = None
        if raw.text.strip() and words_cover_visible_text(mask, raw.boxes):
            if needs_stroke_check(raw.text):
                enhanced = self._resolve_reading(await self._read(image, True), record=False)
                consensus = await self._stroke_consensus(image, mask, raw, enhanced)
                if consensus is not None:
                    return consensus
                raw, enhanced = self._prefer_kieuk(raw, enhanced)
                if stroke_conflict(raw.text, enhanced.text):
                    return OCRReading(raw.text, False, raw.boxes,
                                      "ㄱ/ㅋ 또는 ㅈ/ㅊ 인식 충돌 · 낭독/자동 넘김 보류")
            return OCRReading(raw.text, True, raw.boxes)
        if enhanced is None:
            enhanced = self._resolve_reading(await self._read(image, True), record=False)
        consensus = await self._stroke_consensus(image, mask, raw, enhanced)
        if consensus is not None:
            return consensus
        raw, enhanced = self._prefer_kieuk(raw, enhanced)
        if raw.text.strip() and stroke_conflict(raw.text, enhanced.text):
            return OCRReading(raw.text, False, raw.boxes,
                              "ㄱ/ㅋ 또는 ㅈ/ㅊ 인식 충돌 · 낭독/자동 넘김 보류")
        if enhanced.text.strip() and words_cover_visible_text(mask, enhanced.boxes):
            return OCRReading(enhanced.text, True, enhanced.boxes)
        # Display a candidate, but do not let a partial reading trigger TTS/Space.
        best = max((raw, enhanced), key=lambda reading: len(reading.text.strip()))
        return OCRReading(best.text, False, best.boxes)

    async def _stroke_consensus(self, image, mask, raw, enhanced):
        if not getattr(self, "enable_stroke_fallback", False):
            return None
        pattern = r"[가-힣A-Za-z0-9]+"
        raw_words = re.findall(pattern, raw.text)
        enhanced_words = re.findall(pattern, enhanced.text)
        if raw_words == enhanced_words:
            return None
        soft = self._resolve_reading(await self._read(image, "strokes"), record=False)
        if not soft.text.strip() or not words_cover_visible_text(mask, soft.boxes):
            return None
        soft_words = re.findall(pattern, soft.text)
        # Never splice unmatched/missing word sequences or invent punctuation.
        if not raw_words or not len(raw_words) == len(enhanced_words) == len(soft_words):
            return None
        voted = []
        for options in zip(raw_words, enhanced_words, soft_words):
            winner = next((word for word in options if options.count(word) >= 2), None)
            if winner is None:
                return None
            voted.append(winner)
        base = raw if words_cover_visible_text(mask, raw.boxes) else soft
        matches = list(re.finditer(pattern, base.text))
        # Keep word lengths and coordinates consistent with the selected image.
        if any(len(match.group()) != len(word) for match, word in zip(matches, voted)):
            return None
        parts, start = [], 0
        for match, word in zip(matches, voted):
            parts.extend((base.text[start:match.start()], word))
            start = match.end()
        parts.append(base.text[start:])
        text = "".join(parts)
        for candidate in (raw, enhanced, soft):
            text = prefer_observed_kieuk(text, candidate.text)
        return OCRReading(text, True, base.boxes)

    @staticmethod
    def _prefer_kieuk(raw, enhanced):
        return (replace(raw, text=prefer_observed_kieuk(raw.text, enhanced.text)),
                replace(enhanced, text=prefer_observed_kieuk(enhanced.text, raw.text)))

    async def _read(self, image: Image.Image, enhance=True) -> OCRReading:
        from winsdk.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
        from winsdk.windows.storage.streams import DataWriter
        offset_x = offset_y = 0
        if enhance:
            preserve_strokes = enhance == "strokes"
            bounds = text_mask(image, preserve_strokes).getbbox()
            if bounds is not None:
                offset_x, offset_y = bounds[0] - 16, bounds[1] - 16
            image = prepare_text(image, preserve_strokes)
        scale = min(2.0, self.max_dimension / max(image.size))
        if scale != 1:
            image = image.resize((max(1, round(image.width * scale)),
                                  max(1, round(image.height * scale))), Image.Resampling.LANCZOS)
        image = image.convert("RGBA")
        writer = DataWriter()
        bitmap = None
        try:
            writer.write_bytes(image.tobytes("raw", "BGRA"))
            buffer = writer.detach_buffer()
            bitmap = SoftwareBitmap.create_copy_from_buffer(
                buffer, BitmapPixelFormat.BGRA8, image.width, image.height, BitmapAlphaMode.IGNORE)
            result = await self.engine.recognize_async(bitmap)
            lines, boxes = [], []
            for line in result.lines:
                lines.append(line.text)
                for word in line.words:
                    rect = word.bounding_rect
                    boxes.append((rect.x / scale + offset_x, rect.y / scale + offset_y,
                                  rect.width / scale, rect.height / scale))
            return OCRReading("\n".join(lines), True, tuple(boxes))
        finally:
            if bitmap is not None:
                bitmap.close()
            writer.close()


def self_test():
    from winsdk.windows.media.ocr import OcrEngine
    languages = [(lang.language_tag, lang.display_name) for lang in OcrEngine.available_recognizer_languages]
    print("OCR languages:", languages)
    engine = WindowsOCR()
    print("Korean OCR ready; max dimension:", engine.max_dimension)
    print("Blank image result:", repr(asyncio.run(engine.recognize(Image.new("RGB", (320, 80), "white")))))


if __name__ == "__main__":
    self_test()
