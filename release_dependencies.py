"""Read-only playback setup checks, and the explicit user FFmpeg selection."""

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile

from engine import CABLE_NAME, CAPTURE_NAME
from windows_audio import WindowsAudio

FFMPEG_URL = "https://ffmpeg.org/download.html#build-windows"
VB_CABLE_URL = "https://vb-audio.com/Cable/"


@dataclass(frozen=True)
class DependencyStatus:
    ffmpeg_issue: str
    cable_issue: str

    @property
    def ready(self):
        return not (self.ffmpeg_issue or self.cable_issue)

    def as_report(self):
        return {
            "ready": self.ready,
            "ffmpeg": {"directshow": not self.ffmpeg_issue, "issue": self.ffmpeg_issue},
            "vb_cable": {"ready": not self.cable_issue, "issue": self.cable_issue},
        }


def check_ffmpeg(path):
    if path.name.casefold() != "ffmpeg.exe" or not path.is_file():
        return "未找到 FFmpeg。请先下载并解压，然后选择 ffmpeg.exe。"
    try:
        result = subprocess.run(
            [str(path), "-hide_banner", "-devices"], cwd=path.parent,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return "无法启动 FFmpeg。请检查是否完整解压并选择了 Windows x64 版本。"
    if result.returncode:
        return "FFmpeg 检查失败。请保留下载包内的 DLL，并确认可以运行 ffmpeg.exe。"
    for line in result.stdout.splitlines():
        columns = line.split()
        if len(columns) >= 2 and columns[0].startswith("D") and columns[1] == "dshow":
            return ""
    return "所选 FFmpeg 不支持 DirectShow（dshow）。请选择包含此采集设备的 Windows 构建。"


def check_cable():
    try:
        with WindowsAudio() as win:
            inputs = sum(device.name.casefold() == CABLE_NAME.casefold()
                         for device in win.render_devices())
            outputs = sum(device.name.casefold() == CAPTURE_NAME.casefold()
                          for device in win.capture_devices())
    except OSError:
        return "无法检查 Windows 音频设备。请确认 Windows 音频服务已启动。"
    if inputs != 1 or outputs != 1:
        return "未找到可用的 VB-CABLE 输入和输出。请从 VB-Audio 官网安装、重启并启用两端。"
    return ""


def check_dependencies(ffmpeg):
    return DependencyStatus(check_ffmpeg(ffmpeg), check_cable())


def save_ffmpeg(config_path: Path, ffmpeg: Path):
    """Remember an explicitly selected binary without discarding other config keys."""
    try:
        data = json.loads(config_path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("设置文件不是有效的 JSON 对象。")
    data["ffmpeg"] = str(ffmpeg)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile("w", dir=config_path.parent, encoding="utf-8",
                                suffix=".tmp", delete=False) as target:
            temporary = Path(target.name)
            json.dump(data, target, ensure_ascii=False, indent=2)
            target.write("\n")
        temporary.replace(config_path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
