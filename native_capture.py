"""Event-driven WASAPI loopback to the shared, bounded PCM queue."""

import ctypes as C
from ctypes import wintypes as W
import threading

from windows_audio import Com, Guid, P, WindowsAudio


IAUDIO_CLIENT = Guid("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
IAUDIO_CAPTURE_CLIENT = Guid("C8ADBD64-E71E-48A0-A4DE-185C395CD317")

SHARED_MODE = 0
LOOPBACK = 0x00020000
EVENT_CALLBACK = 0x00040000
SRC_DEFAULT_QUALITY = 0x08000000
AUTO_CONVERT_PCM = 0x80000000
PACKET_SILENT = 0x02
WAIT_OBJECT = 0
WAIT_TIMEOUT = 258
WAIT_FAILED = 0xFFFFFFFF

SAMPLE_RATE = 44_100
CHANNELS = 2
BITS_PER_SAMPLE = 16
FRAME_BYTES = CHANNELS * (BITS_PER_SAMPLE // 8)

kernel = C.WinDLL("kernel32", use_last_error=True)
kernel.CreateEventW.argtypes = (P, W.BOOL, W.BOOL, W.LPCWSTR)
kernel.CreateEventW.restype = W.HANDLE
kernel.WaitForSingleObject.argtypes = (W.HANDLE, W.DWORD)
kernel.WaitForSingleObject.restype = W.DWORD
kernel.CloseHandle.argtypes = (W.HANDLE,)
kernel.CloseHandle.restype = W.BOOL


class WaveFormat(C.Structure):
    _pack_ = 1
    _fields_ = [
        ("tag", W.WORD),
        ("channels", W.WORD),
        ("sample_rate", W.DWORD),
        ("bytes_per_second", W.DWORD),
        ("block_align", W.WORD),
        ("bits_per_sample", W.WORD),
        ("extra_size", W.WORD),
    ]


class NativeCapture:
    """Capture the selected render endpoint without changing its controls.

    `buffer` supplies the existing CaptureBuffer feed/read/stats interface.
    The caller starts and closes this object once per playback session.
    """

    def __init__(self, endpoint_id, buffer):
        self.endpoint_id = endpoint_id
        self.buffer = buffer
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._error = None
        self._reader = threading.Thread(target=self._run, daemon=True, name="wasapi-loopback")

    def start(self):
        if self._stop.is_set() or self._reader.ident is not None:
            raise RuntimeError("WASAPI 采集已关闭或已经启动。")
        self._reader.start()
        if not self._ready.wait(timeout=5):
            self._stop.set()
            raise RuntimeError("等待 Windows 原生音频采集启动超时。")
        self._raise_error()

    def close(self):
        self._stop.set()
        if self._reader.ident is not None:
            self._reader.join(timeout=2)
            if self._reader.is_alive():
                raise RuntimeError("Windows 原生音频采集尚未退出。")

    def _raise_error(self):
        if self._error is not None:
            raise RuntimeError(f"Windows 原生音频采集失败：{self._error}") from self._error

    def read(self):
        self._raise_error()
        return self.buffer.read()

    @property
    def bytes_in(self):
        return self.buffer.bytes_in

    @property
    def bytes_dropped(self):
        return self.buffer.bytes_dropped

    def mark_stream_start(self):
        self.buffer.mark_stream_start()

    def stats(self):
        return self.buffer.stats()

    def _run(self):
        # Release the clients before closing the event they were signaled on.
        event = None
        try:
            event = kernel.CreateEventW(None, False, False, None)
            if not event:
                raise C.WinError(C.get_last_error())
            self._capture(event)
        except Exception as exc:
            self._error = exc
        finally:
            if event:
                kernel.CloseHandle(event)
            self._ready.set()

    def _capture(self, event):
        with WindowsAudio() as win, Com() as endpoint, Com() as client, Com() as capture:
            win.enumerator.invoke(
                5, "打开采集使用的播放设备", (W.LPCWSTR, C.POINTER(P)),
                self.endpoint_id, C.byref(endpoint.ptr),
            )
            endpoint.invoke(
                3, "打开 Windows 原生音频客户端", (C.POINTER(Guid), W.DWORD, P, C.POINTER(P)),
                C.byref(IAUDIO_CLIENT), 23, None, C.byref(client.ptr),
            )
            fmt = WaveFormat(
                1, CHANNELS, SAMPLE_RATE, SAMPLE_RATE * FRAME_BYTES, FRAME_BYTES,
                BITS_PER_SAMPLE, 0,
            )
            client.invoke(
                3, "初始化 44.1 kHz 双声道 PCM 回环",
                (C.c_int, W.DWORD, C.c_longlong, C.c_longlong, C.POINTER(WaveFormat), P),
                SHARED_MODE, LOOPBACK | EVENT_CALLBACK | AUTO_CONVERT_PCM | SRC_DEFAULT_QUALITY,
                0, 0, C.byref(fmt), None,
            )
            client.invoke(13, "注册回环采集事件", (W.HANDLE,), event)
            client.invoke(
                14, "打开回环采集服务", (C.POINTER(Guid), C.POINTER(P)),
                C.byref(IAUDIO_CAPTURE_CLIENT), C.byref(capture.ptr),
            )
            if self._stop.is_set():
                return
            client.invoke(10, "启动回环采集", ())
            try:
                self._ready.set()
                while not self._stop.is_set():
                    status = kernel.WaitForSingleObject(event, 10)
                    if status in (WAIT_OBJECT, WAIT_TIMEOUT):
                        self._drain(capture)
                    elif status == WAIT_FAILED:
                        raise C.WinError(C.get_last_error())
                    else:
                        raise RuntimeError(f"无法等待回环采集事件：{status:#x}")
            finally:
                client.invoke(11, "停止回环采集", ())

    def _drain(self, capture):
        available = W.UINT()
        packet, frames, flags = P(), W.UINT(), W.DWORD()
        while not self._stop.is_set():
            capture.invoke(5, "查询回环音频包", (C.POINTER(W.UINT),), C.byref(available))
            if not available.value:
                return
            capture.invoke(
                3, "读取回环音频包",
                (C.POINTER(P), C.POINTER(W.UINT), C.POINTER(W.DWORD), P, P),
                C.byref(packet), C.byref(frames), C.byref(flags), None, None,
            )
            if not frames.value:
                return
            try:
                size = frames.value * FRAME_BYTES
                if flags.value & PACKET_SILENT:
                    pcm = bytes(size)
                elif packet:
                    pcm = C.string_at(packet, size)
                else:
                    raise RuntimeError("Windows 返回了空的回环音频包。")
            finally:
                capture.invoke(4, "释放回环音频包", (W.UINT,), frames.value)
            self.buffer.feed(pcm)
