"""Automatic game/window/story-text detection with page cancellation."""
from __future__ import annotations

import asyncio
import os
import queue
import threading
import time

import win32gui

from capture import AdvanceInput, find_game, grab_game
from core import PageGate, StableDialogue, normalize_dialogue, pause_only
from ocr import WindowsOCR
from vision import detect_dialogue_region, detect_speaker_region, is_ellipsis_mask, mask_loss, text_mask
from speaker_voices import PageSpeaker, canonical_speaker, known_speaker
from error_log import record_error

NAME_RETRY_INTERVAL = .2
NAME_RETRY_TIMEOUT = .8


async def recognize_speaker(engine, crop):
    enhanced = canonical_speaker(await engine.recognize(crop, enhance=True))
    if known_speaker(enhanced):
        return enhanced
    raw = canonical_speaker(await engine.recognize(crop, enhance=False))
    # Prefer a known exact name, never a substring or a similar-looking name.
    if known_speaker(raw):
        return raw
    if getattr(engine, "enable_stroke_fallback", False) is True:
        preserved = canonical_speaker(await engine.recognize(crop, enhance="strokes"))
        if known_speaker(preserved):
            return preserved
        short = await engine.recognize_short_speaker(crop)
        if known_speaker(short):
            return short
        contextual = await engine.recognize_context_speaker(crop)
        if known_speaker(contextual):
            return contextual
    return enhanced or raw


class OCRWorker:
    def __init__(self, events: queue.Queue, cancel_speech):
        self.events = events
        self.cancel_speech = cancel_speech
        self.gate = PageGate(delay=0.5)
        self.stop_event = threading.Event()
        self.hwnd = None
        self.thread = threading.Thread(target=self.run, daemon=True, name="automatic-story-ocr")

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_event.set()

    def advance(self, reason):
        if self.stop_event.is_set():
            return
        epoch = self.gate.advance(time.monotonic())
        self.cancel_speech()
        self.events.put(("page_changed", (self, epoch, reason)))

    def run(self):
        from winsdk._winrt import MTA, init_apartment, uninit_apartment
        loop = asyncio.new_event_loop()
        initialized, observer = False, None
        engine = None
        hwnd, last_status = None, None
        anchor, loss_frames, seen_epoch = None, 0, None
        previous_size, previous_region = None, None
        has_dialogue = False
        tracker = StableDialogue(stable_seconds=.3, blank_seconds=.5, allow_pause_only=True)
        page_speaker = PageSpeaker()
        name_retry_since, fallback_name = None, None

        def status(text):
            nonlocal last_status
            if text != last_status:
                self.events.put(("worker_status", (self, text)))
                last_status = text

        try:
            init_apartment(MTA)
            initialized = True
            if os.environ.get("BA_OCR_ENGINE") == "paddle":
                from paddle_ocr import KoreanPaddleOCR
                status("PaddleOCR 한국어 모델 준비 중 · 첫 실행은 다운로드가 필요합니다.")
                engine = KoreanPaddleOCR()
            else:
                engine = WindowsOCR()
            while not self.stop_event.is_set():
                started = time.monotonic()
                try:
                    detected = find_game()
                except RuntimeError:
                    detected = None
                if detected != hwnd:
                    if observer:
                        observer.close()
                        observer = None
                    hwnd = detected
                    self.hwnd = hwnd
                    tracker.reset()
                    previous_size, previous_region = None, None
                    has_dialogue = False
                    self.advance("게임 창 연결 변경")
                    if hwnd:
                        observer = AdvanceInput(hwnd, self.advance)
                        observer.start()
                if not hwnd:
                    status("블루 아카이브 실행 대기 중 · 게임을 실행하면 자동으로 찾습니다.")
                    self.stop_event.wait(.4)
                    continue
                if win32gui.IsIconic(hwnd):
                    if last_status != "게임 최소화 — 복원 대기 중":
                        self.advance("게임 최소화")
                    status("게임 최소화 — 복원 대기 중")
                    self.stop_event.wait(.2)
                    continue
                epoch, ready_at = self.gate.snapshot()
                if epoch != seen_epoch:
                    engine.reset_page(epoch)
                    name_retry_since, fallback_name = None, None
                    anchor, loss_frames = None, 0
                    tracker.candidate, tracker.samples = None, 0
                    seen_epoch = epoch
                if started < ready_at:
                    self.stop_event.wait(min(.05, ready_at - started))
                    continue
                frame = grab_game(hwnd)
                if previous_size is not None and frame.size != previous_size:
                    self.advance("게임 크기 변경 — 자동 재탐색")
                    previous_size, previous_region = frame.size, None
                    continue
                previous_size = frame.size
                region = detect_dialogue_region(frame)
                if region is None:
                    tracker.observe("", "", time.monotonic())
                    if has_dialogue:
                        self.advance("대사창 사라짐")
                        has_dialogue = False
                    previous_region = None
                    status("게임 연결됨 · 스토리 대사창을 기다리는 중")
                    self.stop_event.wait(.15)
                    continue
                has_dialogue = True
                if previous_region is not None:
                    if abs(region.top - previous_region.top) <= 3 and region.width == previous_region.width:
                        region = previous_region  # Avoid a 1px line-antialias jitter.
                    elif region != previous_region:
                        previous_region = region
                        self.advance("대사 영역 위치 변경")
                        continue
                previous_region = region
                crop = frame.crop((region.left, region.top, region.left + region.width, region.top + region.height))
                mask = text_mask(crop)
                name_region = detect_speaker_region(frame, region)
                name_crop = (frame.crop((name_region.left, name_region.top,
                                        name_region.left + name_region.width,
                                        name_region.top + name_region.height))
                             if name_region is not None else None)
                name_mask = text_mask(name_crop) if name_crop is not None else None
                if anchor is not None:
                    changed = mask_loss(anchor[0], mask) > .28
                    if anchor[1] is not None and name_mask is not None:
                        changed = changed or mask_loss(anchor[1], name_mask) > .28
                    loss_frames = loss_frames + 1 if changed else 0
                    if loss_frames >= 2:
                        self.advance("새 대사 감지")
                        continue
                reading = loop.run_until_complete(engine.recognize_dialogue(crop))
                text = normalize_dialogue(reading.text)
                complete = reading.complete
                if not text and is_ellipsis_mask(mask):
                    text, complete = "...", True
                if pause_only(text):
                    text = "..."  # Stabilize dots/ellipsis/bullet OCR variants.
                speaker = (fallback_name if fallback_name is not None
                           else page_speaker.resolve(epoch, ""))
                if fallback_name is None and not known_speaker(speaker):
                    speaker = (loop.run_until_complete(recognize_speaker(engine, name_crop))
                               if name_crop is not None else "")
                if self.stop_event.is_set():
                    break
                if not self.gate.accepts(epoch, time.monotonic()):
                    continue
                speaker = page_speaker.resolve(epoch, speaker)
                if known_speaker(speaker):
                    # Freeze a recognized registered name immediately, even
                    # while the dialogue itself is still being verified.
                    page_speaker.confirm(epoch, speaker)
                self.events.put(("ocr", (self, epoch, speaker, text)))
                if not known_speaker(speaker) and fallback_name is None:
                    now = time.monotonic()
                    if name_retry_since is None:
                        name_retry_since = now
                    if now - name_retry_since < NAME_RETRY_TIMEOUT:
                        tracker.candidate, tracker.samples = None, 0
                        status(f"이름 재인식 중 · {speaker or '이름 미인식'} · 0.2초 간격, 0.8초 후 기본 음성")
                        self.stop_event.wait(NAME_RETRY_INTERVAL)
                        continue
                    # Keep the unknown label (or empty name): voice_for() maps
                    # it to the default voice, never another student's voice.
                    fallback_name = speaker
                    status("이름 확인 시간 초과 · 이번 페이지는 기본 음성 사용")
                if not complete:
                    tracker.candidate, tracker.samples = None, 0
                    status(reading.reason or
                           "대사 끝 글자 재확인 중 · 불완전한 인식으로 자동 넘기지 않습니다.")
                    self.stop_event.wait(.15)
                    continue
                ready = tracker.observe(speaker, text, time.monotonic())
                # A confirmed page is submitted only once. OCR punctuation/word
                # jitter must not replace (and cancel) its in-flight narration.
                # A real page advance clears anchor through the epoch check.
                if ready and anchor is None:
                    page_speaker.confirm(epoch, ready[0])
                    anchor = (mask.copy(), name_mask.copy() if name_mask is not None else None)
                    self.events.put(("stable", (self, epoch, ready[0], ready[1])))
                status("대사 자동 감시 중 · F8 중지 / F9 현재 음성 중단")
                self.stop_event.wait(max(0, .12 - (time.monotonic() - started)))
        except Exception as exc:
            record_error("ocr", exc)
            self.events.put(("ocr_error", (self, str(exc))))
        finally:
            if observer:
                observer.close()
            # Release WinRT objects while this thread's apartment still exists.
            engine = None
            loop.close()
            if initialized:
                uninit_apartment()
            self.events.put(("worker_done", self))
