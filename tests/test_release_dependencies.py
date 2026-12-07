"""Missing dependencies must never require switching audio endpoints."""

import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from engine import CABLE_NAME, CAPTURE_NAME, Settings
from release_dependencies import check_cable, check_dependencies, check_ffmpeg, save_ffmpeg


class ReleaseDependencyTests(unittest.TestCase):
    def test_installed_defaults_can_open_without_ffmpeg_or_path_lookup(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "settings.json"
            with patch("engine.shutil.which") as which:
                settings = Settings.load(config, require_ffmpeg=False, search_path=False)
                which.assert_not_called()
            self.assertFalse(settings.ffmpeg.is_file())
            self.assertEqual(settings.hosts, [])
            with patch("release_dependencies.check_cable", return_value="driver missing"):
                report = check_dependencies(settings.ffmpeg).as_report()
            self.assertFalse(report["ready"])
            self.assertFalse(report["ffmpeg"]["directshow"])
            self.assertFalse(report["vb_cable"]["ready"])

    def test_only_directshow_demuxing_passes(self):
        with tempfile.TemporaryDirectory(prefix="首次启动 with spaces ") as directory:
            path = Path(directory) / "ffmpeg.exe"
            path.touch()
            with patch("release_dependencies.subprocess.run") as run:
                run.return_value = subprocess.CompletedProcess([], 0, " D  dshow    DirectShow capture\n")
                self.assertEqual(check_ffmpeg(path), "")
                self.assertEqual(run.call_args.args[0][0], str(path))
                run.return_value = subprocess.CompletedProcess([], 0, " .E dshow    unrelated output\n")
                self.assertIn("不支持 DirectShow", check_ffmpeg(path))
                run.side_effect = FileNotFoundError()
                self.assertIn("无法启动 FFmpeg", check_ffmpeg(path))

    @patch("release_dependencies.WindowsAudio")
    def test_both_distinct_active_cable_endpoints_are_required(self, windows):
        win = windows.return_value.__enter__.return_value
        native_endpoint = SimpleNamespace(name="speakers")
        win.render_devices.return_value = [native_endpoint, SimpleNamespace(name=CABLE_NAME)]
        win.capture_devices.return_value = [native_endpoint]
        self.assertIn("未找到可用的 VB-CABLE", check_cable())
        win.capture_devices.return_value.append(SimpleNamespace(name=CAPTURE_NAME))
        self.assertEqual(check_cable(), "")
        win.set_default_render.assert_not_called()
        win.set_level.assert_not_called()

    def test_picker_saves_path_without_replacing_other_config_keys(self):
        with tempfile.TemporaryDirectory(prefix="测试 安装版 ") as directory:
            folder = Path(directory)
            config = folder / "settings.json"
            ffmpeg = folder / "解压目录 A" / "ffmpeg.exe"
            config.write_text('{"hosts": [], "preserve": "值"}', encoding="utf-8")
            save_ffmpeg(config, ffmpeg)
            saved = json.loads(config.read_text(encoding="utf-8"))
            self.assertEqual(saved["ffmpeg"], str(ffmpeg))
            self.assertEqual(saved["preserve"], "值")
            self.assertEqual(list(folder.glob("*.tmp")), [])
