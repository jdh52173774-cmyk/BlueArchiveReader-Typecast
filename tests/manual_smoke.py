"""Check the Typecast UI without any API traffic or real credentials."""
import ctypes
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
import win32gui
import win32ui
from app import ReaderApp, enable_dpi


def main():
    enable_dpi()
    root = tk.Tk()
    errors = []
    root.report_callback_exception = lambda *args: errors.append(str(args[1]))
    with patch("requests.Session.request", side_effect=AssertionError("Unexpected network request")):
        app = ReaderApp(root)
        def check():
            try:
                assert app.key.get() == ""
                assert app.key_entry.cget("show") == "•"
                assert app.emotion.get() is True
                assert app.auto_next.get() is False
                assert app.volume.get() == 100
                app.change_volume("35")
                assert app.volume_label.get() == "35%"
                assert app.speech.get_volume() == .35
                app.change_volume("100")
                assert app.ocr_ready
                sample = "[준코] " + "복사 가능한 긴 대사입니다. " * 25
                app.last_text.set(sample)
                assert app.last_text_box.get("1.0", "end-1c") == sample
                assert app.last_text_box.cget("state") == "disabled"
                app.select_dialogue_text()
                selection = tuple(map(str, app.last_text_box.tag_ranges("sel")))
                app.last_text.set(sample)
                assert tuple(map(str, app.last_text_box.tag_ranges("sel"))) == selection
                app.last_text.set("아직 읽은 대사가 없습니다.")
                def entries(widget):
                    return sum(isinstance(child, ttk.Entry) + entries(child)
                               for child in widget.winfo_children())
                assert entries(root) == 1
                root.update_idletasks()
                hwnd = win32gui.GetParent(root.winfo_id()) or root.winfo_id()
                _, _, width, height = win32gui.GetClientRect(hwnd)
                dc = win32gui.GetWindowDC(hwnd)
                source = win32ui.CreateDCFromHandle(dc)
                target = source.CreateCompatibleDC()
                bitmap = win32ui.CreateBitmap()
                bitmap.CreateCompatibleBitmap(source, width, height)
                previous = target.SelectObject(bitmap)
                try:
                    if ctypes.windll.user32.PrintWindow(hwnd, target.GetSafeHdc(), 1):
                        output = Path("test-output")
                        output.mkdir(exist_ok=True)
                        Image.frombuffer("RGB", (width, height), bitmap.GetBitmapBits(True),
                                         "raw", "BGRX", 0, 1).save(output / "typecast-ui.png")
                finally:
                    target.SelectObject(previous)
                    win32gui.DeleteObject(bitmap.GetHandle())
                    target.DeleteDC()
                    source.DeleteDC()
                    win32gui.ReleaseDC(hwnd, dc)
                print("UI: one masked API field, Smart Emotion on, OCR ready; no API calls.")
            except Exception as exc:
                errors.append(str(exc))
            finally:
                app.close()
        root.after(1500, check)
        root.mainloop()
    if errors:
        raise AssertionError(errors)


if __name__ == "__main__":
    main()
