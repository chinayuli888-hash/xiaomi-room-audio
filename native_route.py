"""Mute the original playback endpoint temporarily for WASAPI-only casting."""

import json
import math
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from windows_audio import Level, MEDIA_ROLES


SCHEMA = "wasapi-native-route-v1"
SCALAR_TOLERANCE = 1e-6


def _valid_scalar(value):
    return (type(value) in (float, int) and 0.0 <= value <= 1.0
            and math.isfinite(value))


def _save_journal(path, endpoint_id, level):
    record = {
        "schema": SCHEMA,
        "endpoint_id": endpoint_id,
        "scalar": level.scalar,
        "muted": level.muted,
    }
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=path.name + ".",
                                suffix=".tmp", mode="w", encoding="utf-8",
                                delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(record, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def recover_native(win, path):
    """Restore the recorded endpoint even if Windows has selected a new default."""
    path = Path(path)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (UnicodeError, ValueError) as exc:
        raise RuntimeError("无法读取原生音频恢复记录。请检查电脑扬声器的音量和静音状态。") from exc

    if (not isinstance(record, dict) or record.get("schema") != SCHEMA
            or not isinstance(record.get("endpoint_id"), str)
            or not record["endpoint_id"].strip()
            or not _valid_scalar(record.get("scalar"))
            or type(record.get("muted")) is not bool):
        raise RuntimeError("原生音频恢复记录无效。请检查电脑扬声器的音量和静音状态。")

    # Only the recorded device was muted. If it is unavailable, leave the
    # journal for a later recovery attempt rather than touching the new output.
    with win.volume(record["endpoint_id"]) as volume:
        current = volume.read()
        if not math.isclose(current.scalar, record["scalar"], rel_tol=0, abs_tol=SCALAR_TOLERANCE):
            volume.set_scalar(record["scalar"])
        restored = volume.read()
        if not math.isclose(restored.scalar, record["scalar"], rel_tol=0, abs_tol=SCALAR_TOLERANCE):
            raise RuntimeError("原播放设备的音量未恢复。请检查该设备的音量。")
        # Never re-mute an endpoint. Unmuting the computer is also a user's
        # request to end casting, including when it was muted before casting.
        if not record["muted"] and restored.muted:
            volume.set_muted(False)
            if volume.read().muted:
                raise RuntimeError("原播放设备仍处于静音。请检查该设备的静音状态。")

    path.unlink()
    return True


class NativeRoute:
    """Temporarily take over endpoint mute and level, without switching devices."""

    def __init__(self, win, path):
        self.win = win
        self.path = Path(path)
        self.endpoint = win.default(MEDIA_ROLES[0])
        self._check_device()

    def _check_device(self):
        if any(self.win.default(role).id != self.endpoint.id for role in MEDIA_ROLES):
            raise RuntimeError("系统播放设备已变化，或默认媒体输出不一致。请确认电脑播放设备后重试。")

    def check(self):
        self._check_device()
        if not self.win.level(self.endpoint.id).muted:
            raise RuntimeError("电脑扬声器已取消静音，投放已停止。")

    def begin(self, startup):
        """Apply the caller's safe startup level and return the actual readback."""
        if not isinstance(startup, Level) or not _valid_scalar(startup.scalar):
            raise ValueError("投放起始音量无效。")
        if self.path.exists():
            raise RuntimeError("有未恢复的原生音频设置。请先恢复后再开始投放。")

        self._check_device()
        with self.win.volume(self.endpoint.id) as volume:
            before = volume.read()
            _save_journal(self.path, self.endpoint.id, before)
            # Change the scalar only after physical mute has taken effect.
            if not before.muted:
                volume.set_muted(True)
            if not volume.read().muted:
                raise RuntimeError("电脑扬声器未能静音，无法开始投放。")
            volume.set_scalar(startup.scalar)
            current = volume.read()
            if not current.muted:
                raise RuntimeError("电脑扬声器已取消静音，无法开始投放。")
            if current.scalar > startup.scalar + SCALAR_TOLERANCE:
                raise RuntimeError("播放设备读回的音量超出了安全起播音量。")
        self._check_device()
        return current
