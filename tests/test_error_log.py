import json
import logging
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import error_log
from typecast_speech import APIError


class ErrorLogTests(unittest.TestCase):
    def test_diagnostics_do_not_include_exception_messages_or_locals(self):
        logger = Mock()
        with patch("error_log._get_logger", return_value=logger):
            try:
                secret_key = "secret-test-api-key"
                raise ValueError("request headers API-key=" + secret_key + " private dialogue")
            except ValueError as exc:
                error_log.record_error("ocr", exc)
        output = logger.error.call_args.args[0]
        entry = json.loads(output)
        self.assertEqual(entry["error_type"], "ValueError")
        self.assertTrue(entry["locations"])
        self.assertNotIn("secret-test-api-key", output)
        self.assertNotIn("private dialogue", output)
        self.assertNotIn("headers", output)

    def test_http_status_is_recorded_without_response_body(self):
        logger = Mock()
        with patch("error_log._get_logger", return_value=logger):
            error_log.record_error("speech", APIError(422))
        self.assertEqual(json.loads(logger.error.call_args.args[0])["http_status"], 422)

    def test_utf8_file_and_rotation_limits(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "errors.log"
            logger = logging.Logger("isolated-error-log-test")
            with patch("error_log.LOG_PATH", path), patch("error_log._logger", None), \
                 patch("error_log.logging.getLogger", return_value=logger):
                try:
                    error_log.record_error("ocr", ValueError("비밀"))
                    entry = json.loads(path.read_text(encoding="utf-8"))
                    self.assertEqual(entry["event"], "ocr")
                    handler = logger.handlers[0]
                    self.assertEqual(handler.maxBytes, 1_000_000)
                    self.assertEqual(handler.backupCount, 3)
                finally:
                    for handler in logger.handlers:
                        handler.close()

    def test_log_write_failure_does_not_escape(self):
        with patch("error_log._get_logger", side_effect=OSError("disk full")):
            error_log.record_error("ocr", ValueError("do not log this"))
