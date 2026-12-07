import ctypes
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import uuid

from app_commands import AppCommands, request_command


@unittest.skipUnless(os.name == "nt", "Native Windows events")
class AppCommandsTests(unittest.TestCase):
    def setUp(self):
        self.prefix = "Local\\RoomAudio.Tests." + uuid.uuid4().hex

    def test_missing_owner_returns_false_without_creating_an_event(self):
        for action in ("quit", "stop", "search", "play"):
            self.assertFalse(request_command(action, prefix=self.prefix))
        with AppCommands(self.prefix) as commands:
            self.assertIsNone(commands.drain())

    def test_each_event_is_nonblocking_and_auto_reset(self):
        with AppCommands(self.prefix) as commands:
            self.assertIsNone(commands.drain())
            for action in ("play", "search", "stop", "quit"):
                with self.subTest(action=action):
                    self.assertTrue(request_command(action, prefix=self.prefix))
                    self.assertEqual(commands.drain(), action)
                    self.assertIsNone(commands.drain())

    def test_priority_consumes_all_simultaneous_commands(self):
        with AppCommands(self.prefix) as commands:
            for lower in ("play", "search", "stop", "quit"):
                self.assertTrue(request_command(lower, prefix=self.prefix))
            self.assertEqual(commands.drain(), "quit")
            self.assertIsNone(commands.drain())
            for action in ("play", "search", "stop"):
                self.assertTrue(request_command(action, prefix=self.prefix))
            self.assertEqual(commands.drain(), "stop")
            self.assertIsNone(commands.drain(), "A co-pending play must not restart after stop.")
            self.assertTrue(request_command("search", prefix=self.prefix))
            self.assertTrue(request_command("play", prefix=self.prefix))
            self.assertEqual(commands.drain(), "search")
            self.assertIsNone(commands.drain())

    def test_repeated_requests_coalesce_without_replaying_stale_commands(self):
        with AppCommands(self.prefix) as commands:
            request_command("play", prefix=self.prefix)
            request_command("play", prefix=self.prefix)
            self.assertEqual(commands.drain(), "play")
            self.assertIsNone(commands.drain())

    def test_custom_prefixes_are_isolated_and_close_is_idempotent(self):
        other = self.prefix + ".other"
        with AppCommands(self.prefix) as commands:
            isolated = AppCommands(other)
            try:
                request_command("stop", prefix=self.prefix)
                self.assertIsNone(isolated.drain())
                self.assertEqual(commands.drain(), "stop")
            finally:
                isolated.close()
                isolated.close()
            self.assertIsNone(isolated.drain())
            self.assertFalse(request_command("stop", prefix=other))
        self.assertFalse(request_command("quit", prefix=self.prefix))

    def test_validation_rejects_arbitrary_actions_before_native_access(self):
        with patch("app_commands._kernel", side_effect=AssertionError("must not bind")):
            for action in ("", "QUIT", "shell", "quit & anything", None, 3, []):
                with self.subTest(action=action), self.assertRaises(ValueError):
                    request_command(action, prefix=self.prefix)
            for prefix in ("", "Global\\anything", "C:\\file", "bad/name", "a\0b"):
                with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                    AppCommands(prefix)

    def test_errors_other_than_missing_event_are_raised_and_request_handle_is_closed(self):
        def denied(*_):
            ctypes.set_last_error(5)
            return None
        with patch("app_commands._kernel", return_value=SimpleNamespace(OpenEventW=denied)):
            with self.assertRaises(OSError) as caught:
                request_command("stop", prefix=self.prefix)
            self.assertEqual(caught.exception.winerror, 5)

        closed = []
        def failed_signal(*_):
            ctypes.set_last_error(6)
            return False
        api = SimpleNamespace(OpenEventW=lambda *_: 123, SetEvent=failed_signal,
                              CloseHandle=lambda handle: closed.append(handle) or True)
        with patch("app_commands._kernel", return_value=api):
            with self.assertRaises(OSError) as caught:
                request_command("play", prefix=self.prefix)
            self.assertEqual(caught.exception.winerror, 6)
        self.assertEqual(closed, [123])

    def test_child_process_can_signal_only_our_private_test_events(self):
        project = Path(__file__).resolve().parents[1]
        with AppCommands(self.prefix) as commands:
            code = ("import sys; from app_commands import request_command; "
                    "assert request_command('play', prefix=sys.argv[1]); "
                    "assert request_command('stop', prefix=sys.argv[1])")
            child = subprocess.run([sys.executable, "-B", "-c", code, self.prefix],
                                   cwd=project, capture_output=True, text=True, timeout=8,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(child.returncode, 0, child.stderr)
            self.assertEqual(commands.drain(), "stop")
            self.assertIsNone(commands.drain())


if __name__ == "__main__":
    unittest.main()
