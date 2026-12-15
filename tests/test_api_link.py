import unittest
from unittest.mock import Mock, patch

from app import API_CONSOLE_URL, ReaderApp


class APILinkTests(unittest.TestCase):
    def test_opens_only_official_console_without_key(self):
        app = ReaderApp.__new__(ReaderApp)
        app.key = Mock()
        with patch("app.webbrowser.open_new_tab", return_value=True) as browser:
            app.open_api_console()
        browser.assert_called_once_with("https://studio.typecast.ai/developers/api/api-key")
        app.key.get.assert_not_called()

    def test_browser_failure_shows_manual_url(self):
        app = ReaderApp.__new__(ReaderApp)
        app.root = Mock()
        with patch("app.webbrowser.open_new_tab", return_value=False), \
             patch("app.messagebox.showerror") as dialog, \
             patch("app.record_error") as log:
            app.open_api_console()
        self.assertIn(API_CONSOLE_URL, dialog.call_args.args[1])
        log.assert_called_once()
