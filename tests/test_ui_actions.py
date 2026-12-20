"""Primary-button and stop actions using an in-memory Window harness only."""
from types import SimpleNamespace
import threading
import unittest
from unittest.mock import Mock, patch

import test_selection_lifecycle as support


class UiActionTests(unittest.TestCase):
    def setUp(self):
        self.harness = support.SelectionLifecycleTests()
        self.harness.setUp()
        self.addCleanup(self.harness.doCleanups)
        self.app = self.harness.app
        self.harness.accept()

    def live_player(self, playing=True):
        self.app.player = SimpleNamespace(stop=threading.Event())
        self.app.thread = SimpleNamespace(alive=True)
        self.app.thread.is_alive = lambda: self.app.thread.alive
        self.app.playing = playing

    def test_idle_primary_action_starts_through_existing_fresh_scan_path(self):
        self.app.start, self.app.stop_playback = Mock(), Mock()
        self.app.primary_action()
        self.app.start.assert_called_once_with()
        self.app.stop_playback.assert_not_called()

    def test_primary_action_stops_if_either_player_or_worker_still_exists(self):
        for has_player, has_thread in ((True, False), (False, True), (True, True)):
            with self.subTest(player=has_player, thread=has_thread):
                self.app.player = SimpleNamespace(stop=threading.Event()) if has_player else None
                self.app.thread = SimpleNamespace(is_alive=lambda: False) if has_thread else None
                self.app.start, self.app.stop_playback = Mock(), Mock()
                self.app.primary_action()
                self.app.stop_playback.assert_called_once_with()
                self.app.start.assert_not_called()

    def test_primary_action_ignores_busy_states(self):
        for busy in ("closing", "stopping", "scanning"):
            with self.subTest(busy=busy):
                self.app.closing = busy == "closing"
                self.app.stopping = busy == "stopping"
                self.app.scanning = busy == "scanning"
                self.app.start, self.app.stop_playback = Mock(), Mock()
                self.app.primary_action()
                self.app.start.assert_not_called()
                self.app.stop_playback.assert_not_called()

    def test_stop_keeps_window_monitor_and_selection_but_cancels_auto_start(self):
        self.live_player()
        app = self.app
        app.pending_scan = (support.HOME, True)
        app.requested_ids = frozenset((support.BLACK.identifier,))
        selected_before = dict(app.selection)
        app.stop_playback()
        self.assertTrue(app.stopping)
        self.assertTrue(app.player.stop.is_set())
        self.assertFalse(app.closing)
        self.assertFalse(app.root.destroyed)
        self.assertFalse(app.monitor_stop.is_set())
        self.assertIsNone(app.pending_scan)
        self.assertIsNone(app.requested_ids)
        self.assertEqual(app.selection, selected_before)
        self.assertTrue(app.catalog.ready)

    def test_repeated_stop_does_not_repeat_save_or_stop_request(self):
        self.live_player()
        app = self.app
        original_set = app.player.stop.set
        app.player.stop.set = Mock(wraps=original_set)
        app.remember_balance = Mock(return_value=True)
        app.save_preferences = Mock(return_value=True)
        app.stop_playback()
        app.stop_playback()
        app.remember_balance.assert_called_once_with()
        app.save_preferences.assert_called_once_with()
        app.player.stop.set.assert_called_once_with()

    def test_preferences_error_does_not_disable_stop_or_cancel_connection(self):
        for playing, label in ((True, "停止播放"), (False, "取消连接")):
            with self.subTest(playing=playing):
                self.live_player(playing)
                self.app.preferences_failed = True
                self.app.update_play_state()
                self.assertFalse(self.app.play.disabled)
                self.assertEqual(self.app.play.options.get("text"), label)
        self.app.remember_balance = Mock(return_value=False)
        self.app.save_preferences = Mock(return_value=False)
        self.app.primary_action()
        self.assertTrue(self.app.player.stop.is_set())
        self.assertTrue(self.app.stopping)

    def test_repeated_preference_failure_callback_keeps_stop_available(self):
        self.live_player()
        self.app.update_play_state()
        for _ in range(2):
            with self.assertLogs(level="ERROR"):
                self.app.preference_failure(OSError("simulated save failure"))
            self.assertFalse(self.app.play.disabled)
            self.assertEqual(self.app.play.options.get("text"), "停止播放")

    def test_manual_stop_finishes_to_idle_without_exiting_or_searching(self):
        self.live_player()
        app = self.app
        app.launch_scan = Mock()
        app.stop_playback()
        app.playing = False  # The normal stopped event updates this before finish_stop.
        app.thread.alive = False
        app.finish_stop(None)
        self.assertFalse(app.closing)
        self.assertFalse(app.stopping)
        self.assertFalse(app.root.destroyed)
        self.assertFalse(app.monitor_stop.is_set())
        self.assertIsNone(app.player)
        self.assertIsNone(app.thread)
        self.assertFalse(app.play.disabled)
        self.assertEqual(app.play.options.get("text"), "开始播放")
        app.launch_scan.assert_not_called()

    def test_idle_release_keeps_window_and_selection_ready_for_manual_start(self):
        self.live_player()
        app = self.app
        app.player.idle_stopped = True
        selection = dict(app.selection)
        app.thread.alive = False
        app.playing = False
        app.finish_stop(None)
        self.assertIn("已释放音箱", app.status.get())
        self.assertEqual(app.selection, selection)
        self.assertFalse(app.root.destroyed)
        self.assertFalse(app.play.disabled)

    def test_exit_cannot_discard_pending_release_warning_after_worker_returns(self):
        self.live_player()
        app = self.app
        app.player.idle_stopped = True
        app.thread.alive = False
        app.events.put(("stopped", "未确认清理完成"))
        app.commands = Mock()
        app.commands.drain.return_value = "quit"
        with self.assertLogs("root", level="ERROR"):
            app.poll()
        self.assertFalse(app.root.destroyed)
        self.assertIn("未确认清理完成", app.status.get())
        self.assertNotIn("已释放音箱", app.status.get())

    def test_stopped_event_waits_for_actual_worker_return_before_restart(self):
        self.live_player()
        app = self.app
        app.stop_playback()
        app.events.put(("stopped", None))
        app.poll()
        self.assertTrue(app.stopping)
        self.assertTrue(app.play.disabled)
        app.start = Mock()
        app.primary_action()
        app.start.assert_not_called()
        callbacks = [callback for delay, callback in app.root.callbacks.values() if delay == 50]
        self.assertEqual(len(callbacks), 1)
        app.thread.alive = False
        callbacks[0]()
        self.assertFalse(app.stopping)
        self.assertIsNone(app.thread)
        self.assertEqual(app.play.options.get("text"), "开始播放")

    def test_dead_unconsumed_worker_blocks_direct_start_and_player_creation(self):
        self.app.thread = SimpleNamespace(is_alive=lambda: False)
        self.app.search = Mock()
        with patch("engine.Player") as player, patch("room_audio.threading.Thread") as worker:
            self.app.start()
            self.app.begin_playback(support.HOME)
        self.app.search.assert_not_called()
        player.assert_not_called()
        worker.assert_not_called()

    def test_close_corner_hides_to_tray_without_requesting_stop(self):
        self.live_player()
        self.app.root.withdraw = Mock()
        self.app.root.iconify = Mock()
        self.app.tray = SimpleNamespace(ensure_icon=lambda: True)
        self.app.hide_window()
        self.app.root.withdraw.assert_called_once_with()
        self.app.root.iconify.assert_not_called()
        self.assertFalse(self.app.player.stop.is_set())
        self.assertFalse(self.app.closing)
        self.assertFalse(self.app.root.destroyed)


if __name__ == "__main__":
    unittest.main()
