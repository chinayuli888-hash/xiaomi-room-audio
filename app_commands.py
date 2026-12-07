"""Four named Windows kernel events; no GUI, focus, clipboard, or input APIs.

One AppCommands instance owns the receive handles. Requesters only open existing
events for EVENT_MODIFY_STATE, signal once, and close their temporary handle.
"""
from __future__ import annotations

import ctypes as C
from ctypes import wintypes as W
import os
import re

DEFAULT_PREFIX = r"Local\RoomAudio.Commands.v1"
ACTIONS = ("quit", "stop", "search", "play")
EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258
WAIT_FAILED = 0xFFFFFFFF
_API = None


def _prefix(value):
    # Local-session object names, never filesystem paths or global namespaces.
    if (not isinstance(value, str) or len(value) > 220
            or not re.fullmatch(r"(?:Local\\)?[A-Za-z0-9_.:-]+", value)):
        raise ValueError("命令事件前缀必须为本地命名事件名称。")
    return value


def _action(value):
    if not isinstance(value, str) or value not in ACTIONS:
        raise ValueError("命令仅支持 quit、stop、search、play。")
    return value


def _kernel():
    global _API
    if _API is not None:
        return _API
    if os.name != "nt":
        raise OSError("Named app commands require Windows.")
    api = C.WinDLL("kernel32", use_last_error=True)
    api.CreateEventW.argtypes = (C.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR)
    api.CreateEventW.restype = W.HANDLE
    api.OpenEventW.argtypes = (W.DWORD, W.BOOL, W.LPCWSTR)
    api.OpenEventW.restype = W.HANDLE
    api.SetEvent.argtypes = (W.HANDLE,)
    api.SetEvent.restype = W.BOOL
    api.WaitForSingleObject.argtypes = (W.HANDLE, W.DWORD)
    api.WaitForSingleObject.restype = W.DWORD
    api.CloseHandle.argtypes = (W.HANDLE,)
    api.CloseHandle.restype = W.BOOL
    _API = api
    return api


class AppCommands:
    def __init__(self, prefix=DEFAULT_PREFIX):
        self.prefix = _prefix(prefix)
        self._api = _kernel()
        self._handles = {}
        try:
            for action in ACTIONS:
                C.set_last_error(0)
                handle = self._api.CreateEventW(None, False, False, f"{self.prefix}.{action}")
                if not handle:
                    raise C.WinError(C.get_last_error())
                self._handles[action] = handle
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        if not self._handles:
            raise RuntimeError("App command events are already closed.")
        return self

    def __exit__(self, *_):
        self.close()

    def drain(self) -> str | None:
        """Read one priority command and consume all co-pending lower commands."""
        selected = None
        for action in ACTIONS:
            handle = self._handles.get(action)
            if handle is None:
                continue
            C.set_last_error(0)
            status = self._api.WaitForSingleObject(handle, 0)
            if status == WAIT_OBJECT_0:
                if selected is None:
                    selected = action
            elif status == WAIT_FAILED:
                raise C.WinError(C.get_last_error())
            elif status != WAIT_TIMEOUT:
                raise RuntimeError(f"Unexpected named-event wait result: {status}")
        return selected

    def close(self):
        handles, self._handles = self._handles, {}
        failure = None
        for handle in handles.values():
            C.set_last_error(0)
            if not self._api.CloseHandle(handle) and failure is None:
                failure = C.WinError(C.get_last_error())
        if failure is not None:
            raise failure


def request_command(action, prefix=DEFAULT_PREFIX) -> bool:
    action, prefix = _action(action), _prefix(prefix)
    api = _kernel()
    C.set_last_error(0)
    handle = api.OpenEventW(EVENT_MODIFY_STATE, False, f"{prefix}.{action}")
    if not handle:
        error = C.get_last_error()
        if error == 2:  # ERROR_FILE_NOT_FOUND: no running owner of this event.
            return False
        raise C.WinError(error)
    try:
        C.set_last_error(0)
        if not api.SetEvent(handle):
            raise C.WinError(C.get_last_error())
    finally:
        C.set_last_error(0)
        if not api.CloseHandle(handle):
            raise C.WinError(C.get_last_error())
    return True
