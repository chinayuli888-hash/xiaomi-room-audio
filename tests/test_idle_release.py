from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

import numpy as np

from engine import FRAME_BYTES, IDLE_RELEASE_SECONDS, Level, PlaybackIdle, Player, Settings, SpeakerMix


class Clock:
    now = 0

    def __call__(self):
        return self.now


class PlaybackIdleTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.idle = PlaybackIdle(self.clock)
        self.silence = np.zeros(FRAME_BYTES // 2, dtype=np.int16)

    def test_no_audio_at_start_has_a_deadline(self):
        self.clock.now = IDLE_RELEASE_SECONDS - .001
        self.assertFalse(self.idle.expired(None))
        self.clock.now = IDLE_RELEASE_SECONDS
        self.assertTrue(self.idle.expired(None))

    def test_zero_dither_and_incomplete_frames_do_not_keep_session_open(self):
        self.clock.now = 10
        self.assertFalse(self.idle.expired(self.silence))
        self.clock.now = 20
        self.assertFalse(self.idle.expired(np.full_like(self.silence, -1)))
        self.clock.now = 30
        self.assertFalse(self.idle.expired(np.array([32767], dtype=np.int16)))
        self.clock.now = IDLE_RELEASE_SECONDS
        self.assertTrue(self.idle.expired(self.silence))

    def test_resuming_during_a_short_pause_resets_deadline(self):
        pcm = self.silence.copy()
        pcm[0] = -32768
        self.clock.now = IDLE_RELEASE_SECONDS - 1
        self.assertFalse(self.idle.expired(pcm))
        self.clock.now += IDLE_RELEASE_SECONDS - 1
        self.assertFalse(self.idle.expired(None))
        self.clock.now += 1
        self.assertTrue(self.idle.expired(self.silence))


class PlayerReleaseTests(unittest.TestCase):
    def run_player(self, *, restore_failure=None, teardown_failure=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        clock = Clock()
        events = []
        host = "192.0.2.1"
        player = Player(Settings([host], Path("never-executed.exe")), Path(temp.name),
                        lambda *event: events.append(event), SpeakerMix([host]))

        group = Mock(members=[SimpleNamespace(cipher=object())], live_stats={})
        group.teardown_all.side_effect = teardown_failure
        route = Mock(endpoint=SimpleNamespace(id="render"))
        route.begin.return_value = Level(.08, True)
        capture = Mock()
        capture.stats.return_value = {"bytes_in": 0, "bytes_dropped": 0}
        pcm = np.full(FRAME_BYTES // 2, 512, dtype=np.int16)
        capture.read.side_effect = [pcm, None, None]
        windows = MagicMock()
        windows.__enter__.return_value.level.return_value = Level(0, True)
        control = Mock(level=Level(0, True))
        control.stats.return_value = {}
        restore = Mock(side_effect=[None, restore_failure])

        def stream(provider, stop, **_):
            self.assertEqual(player.mix.gains()[host], 0.0)
            clock.now = IDLE_RELEASE_SECONDS - 1
            self.assertIs(provider(), pcm)
            clock.now += IDLE_RELEASE_SECONDS - 1
            self.assertIsNone(provider())
            self.assertFalse(stop.is_set())
            clock.now += 1
            self.assertIsNone(provider())
            self.assertTrue(stop.is_set())

        group.stream_live.side_effect = stream
        with (patch("engine.WindowsAudio", return_value=windows),
              patch("engine.AirPlay2Group", return_value=group),
              patch("engine.AudioControl", return_value=control),
              patch("engine.PlaybackIdle", return_value=PlaybackIdle(clock)),
              patch("native_capture.NativeCapture", return_value=capture),
              patch("native_preflight.confirm_muted_capture"),
              patch("native_route.NativeRoute", return_value=route),
              patch("native_route.recover_native", restore)):
            player.run()

        self.assertEqual(events[0], ("playing", 1))
        self.assertTrue(player.idle_stopped)
        self.assertEqual(restore.call_count, 2)
        control.close.assert_called_once()
        group.teardown_all.assert_called_once()
        self.assertEqual(capture.close.call_count, 2)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[-1][0], "stopped")
        return events[-1][1]

    def test_idle_release_runs_normal_cleanup_even_with_all_outputs_muted(self):
        self.assertIsNone(self.run_player())

    def test_unconfirmed_release_is_reported_even_if_restore_also_fails(self):
        with self.assertLogs("engine", level="ERROR"):
            issue = self.run_player(restore_failure=RuntimeError("电脑声音未恢复"),
                                    teardown_failure=RuntimeError("音箱未应答"))
        self.assertIn("电脑声音未恢复", issue)
        self.assertIn("未能确认所有音箱已释放", issue)
        self.assertIn("音箱未应答", issue)
