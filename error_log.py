"""Bounded diagnostics: never serialize exception messages, locals or requests."""
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import threading


LOG_PATH = (Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) /
            "BlueArchiveReader-Typecast" / "logs" / "errors.log")
_logger = None
_lock = threading.Lock()


def _get_logger():
    global _logger
    with _lock:
        if _logger is None:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(
                LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(message)s"))
            logger = logging.getLogger("bluearchive.typecast.errors")
            logger.setLevel(logging.ERROR)
            logger.propagate = False
            logger.addHandler(handler)
            _logger = logger
        return _logger


def record_error(event, exc=None, tb=None):
    """Only fixed event IDs, error type/status and code locations are recorded."""
    try:
        if event not in {"speech", "ocr", "read", "startup", "tk_callback",
                         "unhandled", "thread", "ocr_setup", "api_console"}:
            event = "unhandled"
        entry = {"time": datetime.now(timezone.utc).astimezone().isoformat(),
                 "event": event}
        if exc is not None:
            entry["error_type"] = type(exc).__name__
            status = getattr(exc, "status_code", None)
            if type(status) is int:
                entry["http_status"] = status
            if tb is None:
                tb = exc.__traceback__
        locations = []
        while tb is not None:
            locations.append({"file": Path(tb.tb_frame.f_code.co_filename).name,
                              "function": tb.tb_frame.f_code.co_name,
                              "line": tb.tb_lineno})
            tb = tb.tb_next
        entry["locations"] = locations[-20:]
        _get_logger().error(json.dumps(entry, ensure_ascii=False))
    except Exception:
        # A full disk or unwritable directory must not crash the reader.
        pass


def install_hooks():
    try:
        _get_logger()  # Create the log file on startup, even before an error.
    except Exception:
        pass
    sys.excepthook = lambda kind, exc, tb: record_error("unhandled", exc, tb)
    threading.excepthook = lambda args: record_error(
        "thread", args.exc_value, args.exc_traceback)
