"""Official Typecast REST API + user-supplied speaker voices + Smart Emotion."""
from collections import OrderedDict
from dataclasses import dataclass, field
import hashlib
import io
import math
import os
import queue
import threading
import time

import requests

from core import pause_only, readable, speech_text
from emotion import PAUSES
from speaker_voices import voice_for
from error_log import record_error

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
API_HOST = "https://api.typecast.ai"
MODEL = "ssfm-v31"
TEMPO = 1.15
MAX_AUDIO_BYTES = 16_000_000


class Cancelled(Exception):
    pass


class UserError(Exception):
    pass


class APIError(Exception):
    def __init__(self, status_code):
        self.status_code = status_code
        super().__init__(f"Typecast HTTP {status_code}")


class BoundedSession(requests.Session):
    """Bounded REST transport, no redirects or automatic retries."""
    def __init__(self, cancelled):
        super().__init__()
        self.cancelled = cancelled

    def request(self, method, url, **kwargs):
        if not url.startswith(API_HOST + "/"):
            raise UserError("허용되지 않은 API 주소입니다.")
        if self.cancelled():
            raise Cancelled()
        kwargs.update(timeout=(5, 10), allow_redirects=False, stream=True)
        deadline = time.monotonic() + 45
        response = super().request(method, url, **kwargs)
        try:
            chunks, total = [], 0
            for chunk in response.iter_content(65536):
                if self.cancelled():
                    raise Cancelled()
                if time.monotonic() > deadline:
                    raise UserError("타입캐스트 응답 시간이 초과됐습니다.")
                total += len(chunk)
                if total > MAX_AUDIO_BYTES:
                    raise UserError("API 응답이 너무 커 중단했습니다.")
                chunks.append(chunk)
            response._content = b"".join(chunks)
            response._content_consumed = True
            return response
        finally:
            response.close()


def safe_error(exc):
    # Never echo server response bodies, request objects, or credentials.
    status = getattr(exc, "status_code", None)
    messages = {
        400: "요청이 거절됐습니다. API 모델·설정을 확인하세요.",
        401: "API 키가 올바르지 않습니다.",
        402: "크레딧 또는 API 플랜이 부족합니다.",
        403: "API 접근이 거절됐습니다. 웹 구독이 아닌 최신 API 키·플랜을 확인하세요.",
        404: "선택한 음성 또는 모델을 사용할 수 없습니다.",
        422: "음성 합성 요청 형식이 거절됐습니다.",
        429: "호출 한도를 초과했습니다. 잠시 후 다시 시작하세요.",
        500: "타입캐스트 서버 오류입니다.",
    }
    if status is not None:
        return f"Typecast HTTP {status}: " + messages.get(status, "API 요청에 실패했습니다.")
    if isinstance(exc, requests.Timeout):
        return "타입캐스트 연결/응답 시간이 초과됐습니다."
    if isinstance(exc, requests.RequestException):
        return "타입캐스트에 연결하지 못했습니다. 인터넷 연결을 확인하세요."
    if isinstance(exc, UserError):
        return str(exc)
    return "음성 처리에 실패했습니다. API 권한과 Windows 오디오 출력 장치를 확인하세요."


@dataclass(frozen=True)
class SpeechRequest:
    generation: int
    text: str
    key: str = field(repr=False)
    smart: bool = True
    previous_text: str = ""
    speaker: str = ""
    playback_gain: float = 1.0


def tts_payload(req, voice_id, text=None):
    prompt = {"emotion_type": "smart"} if req.smart else {
        "emotion_type": "preset", "emotion_preset": "normal"}
    if req.smart and req.previous_text:
        prompt["previous_text"] = speech_text(req.previous_text)
    return {
        "voice_id": voice_id, "text": speech_text(req.text if text is None else text),
        "model": MODEL, "language": "kor", "prompt": prompt,
        "output": {"audio_format": "wav", "audio_pitch": voice_for(req.speaker).pitch,
                   "audio_tempo": voice_for(req.speaker).tempo(TEMPO)},
    }


def checked(response):
    if response.status_code != 200:
        raise APIError(response.status_code)
    return response


def synthesize_request(session, req, voice_id):
    """One paid POST for the whole dialogue, even with explicit pause segments."""
    if not PAUSES.search(req.text):
        return checked(session.post(API_HOST + "/v1/text-to-speech",
                                    json=tts_payload(req, voice_id))).content
    segments = []
    start = 0
    for match in PAUSES.finditer(req.text):
        if readable(speech_text(req.text[start:match.start()])):
            segments.append({"type": "tts", **tts_payload(
                req, voice_id, req.text[start:match.start()].replace("<|", "〈|"))})
        segments.append({"type": "pause", "duration_seconds": .5})
        start = match.end()
    if readable(speech_text(req.text[start:])):
        segments.append({"type": "tts", **tts_payload(
            req, voice_id, req.text[start:].replace("<|", "〈|"))})
    return checked(session.post(API_HOST + "/v1/text-to-speech/compose",
                                json={"segments": segments})).content


class SpeechService:
    def __init__(self, events):
        self.events = events
        self.pending = queue.Queue()
        self.lock = threading.Lock()
        self.generation = 0
        self.playback_volume = 1.0
        self.closed = threading.Event()
        self.voice_cache = OrderedDict()
        self.audio_cache = OrderedDict()
        self.request_times = []
        self.requested_chars = 0
        self.thread = threading.Thread(target=self._run, daemon=True, name="typecast-speech")
        self.thread.start()

    def set_volume(self, value):
        value = float(value)
        if not math.isfinite(value):
            raise ValueError("음량은 유한한 숫자여야 합니다.")
        with self.lock:
            self.playback_volume = max(0.0, min(1.0, value))

    def get_volume(self):
        with self.lock:
            return self.playback_volume

    def stop(self):
        with self.lock:
            self.generation += 1
        while True:
            try:
                self.pending.get_nowait()
            except queue.Empty:
                break

    def say(self, text, *, key, emotion=True, previous_text="", speaker=""):
        # -10 dB is about a 0.316 amplitude multiplier. Apply locally per utterance,
        # without changing API parameters, cached audio, or the volume slider.
        playback_gain = 10 ** (-10 / 20) if text.lstrip().startswith(
            tuple("(<[{〈《【〔「『（［｛＜")) else 1.0
        text = speech_text(text)
        key = key.strip()
        if not key or any(c.isspace() or ord(c) < 32 for c in key):
            raise ValueError("타입캐스트 API 키를 입력하세요. 키 중간에 공백이나 줄바꿈이 있으면 안 됩니다.")
        if not text.strip() or len(text) > 2000:
            raise ValueError("한 번에 읽는 텍스트는 1~2000자여야 합니다.")
        self.stop()
        with self.lock:
            generation = self.generation
        self.pending.put(SpeechRequest(generation, text, key, bool(emotion),
                                        speech_text(previous_text)[-2000:], speaker,
                                        playback_gain))
        return generation

    def is_current(self, generation):
        with self.lock:
            return not self.closed.is_set() and generation == self.generation

    def close(self):
        self.closed.set()
        self.stop()
        self.thread.join(timeout=2)

    def _reserve(self, text):
        now = time.monotonic()
        self.request_times = [t for t in self.request_times if now - t < 60]
        if len(self.request_times) >= 20 or self.requested_chars + len(text) > 15000:
            raise UserError("사용량 안전 제한(분당 20회/이번 실행 15,000자)에 도달했습니다. 계정 사용량을 확인하세요.")
        self.request_times.append(now)
        self.requested_chars += len(text)
        self.events.put(("usage", self.requested_chars))

    def _audio(self, req):
        cancelled = lambda: not self.is_current(req.generation)
        if cancelled():
            raise Cancelled()
        fingerprint = hashlib.sha256(req.key.encode()).hexdigest()
        rule = voice_for(req.speaker)
        voice_id, tempo = rule.voice_id, rule.tempo(TEMPO)
        voice_key = (fingerprint, voice_id)
        with BoundedSession(cancelled) as session:
            session.headers.update({"X-API-KEY": req.key, "Content-Type": "application/json"})
            if voice_key not in self.voice_cache:
                voice = checked(session.get(API_HOST + "/v3/voices/" + voice_id)).json()
                if (not isinstance(voice, dict) or voice.get("voice_id") != voice_id
                        or not any(isinstance(m, dict) and m.get("version") == MODEL
                                   for m in voice.get("models", []))):
                    raise UserError(f"지정 음성 {voice_id}의 SSFM 3.1 지원을 확인하지 못했습니다. 음성 설정을 확인하세요.")
                names = voice.get("voice_name") or {}
                name = (names.get("kor") or names.get("eng") or voice_id
                        if isinstance(names, dict) else str(names))
                self.voice_cache[voice_key] = name
                while len(self.voice_cache) > 32:
                    self.voice_cache.popitem(last=False)
            name = self.voice_cache[voice_key]
            if cancelled():
                raise Cancelled()
            self.events.put(("voice", {"name": name, "speaker": req.speaker,
                                       "voice_id": voice_id, "tempo": tempo, "pitch": rule.pitch}))
            cache_key = (fingerprint, voice_id, tempo, rule.pitch,
                         req.smart, req.text, req.previous_text)
            if cache_key in self.audio_cache:
                self.audio_cache.move_to_end(cache_key)
                return self.audio_cache[cache_key]
            self._reserve(req.text)
            if cancelled():
                raise Cancelled()
            audio = synthesize_request(session, req, voice_id)
        if cancelled():
            raise Cancelled()
        if not audio or len(audio) > MAX_AUDIO_BYTES or audio[:4] != b"RIFF":
            raise UserError("API가 올바른 WAV 음성을 반환하지 않았습니다.")
        self.audio_cache[cache_key] = audio
        while len(self.audio_cache) > 20 or sum(map(len, self.audio_cache.values())) > 20_000_000:
            self.audio_cache.popitem(last=False)
        return audio

    def _run(self):
        import pygame
        try:
            while not self.closed.is_set():
                try:
                    req = self.pending.get(timeout=.1)
                except queue.Empty:
                    continue
                if not self.is_current(req.generation):
                    continue
                try:
                    if pause_only(req.text) or not readable(req.text):
                        self.events.put(("speech", "말줄임표 대사 · 0.5초 쉬는 중(API 호출 없음)"))
                        deadline = time.monotonic() + .5
                        while self.is_current(req.generation):
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                break
                            self.closed.wait(min(.02, remaining))
                    else:
                        self.events.put(("speech", "타입캐스트 스마트 이모션 생성 중" if req.smart else "타입캐스트 음성 생성 중"))
                        audio = self._audio(req)
                        if not self.is_current(req.generation):
                            continue
                        if not pygame.mixer.get_init():
                            pygame.mixer.init()
                        with io.BytesIO(audio) as data:
                            pygame.mixer.music.load(data, "wav")
                            pygame.mixer.music.set_volume(self.get_volume() * req.playback_gain)
                            pygame.mixer.music.play()
                            self.events.put(("speech", "타입캐스트 화자별 음성 재생 중"))
                            while pygame.mixer.music.get_busy():
                                if not self.is_current(req.generation):
                                    pygame.mixer.music.stop()
                                    break
                                pygame.mixer.music.set_volume(self.get_volume() * req.playback_gain)
                                self.closed.wait(.02)
                            pygame.mixer.music.unload()
                    if self.is_current(req.generation):
                        self.events.put(("speech", "재생 완료"))
                        self.events.put(("speech_finished", req.generation))
                except Cancelled:
                    pass
                except Exception as exc:
                    record_error("speech", exc)
                    if self.is_current(req.generation):
                        self.events.put(("speech_error", safe_error(exc)))
                finally:
                    req = None
        finally:
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
                pygame.mixer.quit()
            self.audio_cache.clear()
            self.voice_cache.clear()
