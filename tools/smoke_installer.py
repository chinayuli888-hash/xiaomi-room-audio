"""Install and uninstall an RC in fresh scratch paths with a stripped environment."""
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import winreg


KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\XiaomiRoomAudioNativeCandidate"
APP_MUTEX = r"Local\RoomAudio.Windows.MediaRoute"
PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from windows_audio import WindowsAudio  # available to the test driver, not the installed app


def current_registration():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            return winreg.QueryValueEx(key, "InstallLocation")[0]
    except FileNotFoundError:
        return None


def app_already_running():
    api = C.WinDLL("kernel32", use_last_error=True)
    api.OpenMutexW.argtypes = (W.DWORD, W.BOOL, W.LPCWSTR)
    api.OpenMutexW.restype = W.HANDLE
    api.CloseHandle.argtypes = (W.HANDLE,)
    handle = api.OpenMutexW(0x100000, False, APP_MUTEX)
    if handle:
        api.CloseHandle(handle)
        return True
    if C.get_last_error() != 2:
        raise C.WinError(C.get_last_error())
    return False


def wait_for(check, label, timeout=18):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if check():
            return
        time.sleep(.15)
    raise RuntimeError(f"Timed out waiting for {label}")


def app_window(pid):
    api = C.windll.user32
    callback_type = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    api.GetWindowThreadProcessId.argtypes = (W.HWND, C.POINTER(W.DWORD))
    api.GetWindowTextW.argtypes = (W.HWND, W.LPWSTR, C.c_int)
    api.IsWindowVisible.argtypes = (W.HWND,)
    api.EnumWindows.argtypes = (callback_type, W.LPARAM)
    found = []

    @callback_type
    def receive(hwnd, _):
        owner = W.DWORD()
        api.GetWindowThreadProcessId(hwnd, C.byref(owner))
        if owner.value == pid and api.IsWindowVisible(hwnd):
            title = C.create_unicode_buffer(120)
            api.GetWindowTextW(hwnd, title, len(title))
            if title.value == "小米全屋播放":
                found.append(hwnd)
        return True

    api.EnumWindows(receive, 0)
    return bool(found)


def audio_state():
    with WindowsAudio() as win:
        endpoints = []
        for flow in (0, 1):
            for role in (0, 1, 2):
                try:
                    endpoints.append(win.default(role, flow))
                except OSError as exc:
                    if "0x80070490" not in str(exc):  # E_NOTFOUND: no default endpoint
                        raise
                    endpoints.append(None)
        return tuple(endpoints)


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    installer = Path(sys.argv[1]).resolve(strict=True)
    scratch = Path(sys.argv[2]).resolve()
    if scratch.exists() or current_registration() or app_already_running():
        raise SystemExit("Use a fresh directory and a user session with no installed/running candidate.")
    active_state = Path(os.environ["LOCALAPPDATA"]) / "RoomAudio"
    if any((active_state / name).exists() for name in ("restore.json", "native-restore.json")):
        raise SystemExit("A playback recovery record is present. Skipping active audio changes.")

    scratch.mkdir(parents=True)
    dest = scratch / "小米 音响 安装目录"
    local = scratch / "隔离 用户数据"
    roaming = scratch / "Roaming"
    temp = scratch / "Temp"
    for path in (local, roaming, temp):
        path.mkdir()
    # Supply only system and scratch paths. In particular, the app cannot find
    # a host Python via the command search path or an inherited PYTHONPATH.
    windows = Path(os.environ["SystemRoot"])
    env = {"SystemRoot": str(windows), "WINDIR": str(windows),
           "PATH": f"{windows / 'System32'};{windows}", "COMSPEC": str(windows / "System32" / "cmd.exe"),
           "TEMP": str(temp), "TMP": str(temp), "LOCALAPPDATA": str(local), "APPDATA": str(roaming)}
    audio_before = audio_state()
    results = {"normal_user": not bool(C.windll.shell32.IsUserAnAdmin()),
               "python_in_subprocess_path": False}
    assert not subprocess.run([windows / "System32" / "where.exe", "python.exe"],
                              cwd=scratch, env=env, capture_output=True).returncode == 0
    subprocess.run(f'"{installer}" /S /D={dest}', cwd=scratch, env=env, check=True, timeout=90)
    exe, uninstall = dest / "RoomAudio.exe", dest / "Uninstall.exe"
    assert exe.is_file() and uninstall.is_file() and Path(current_registration()) == dest
    results["installed_runtime"] = (dest / "_internal" / "python312.dll").is_file()
    assert results["installed_runtime"]

    def report(name, *args):
        target = scratch / (name + ".json")
        subprocess.run([exe, *args, "--report", target], cwd=scratch,
                       env=env, check=True, timeout=20)
        return json.loads(target.read_text(encoding="utf-8"))

    try:
        check = report("native-audio-check", "--check")
        assert check["ready"] and check["backend"] == "Windows WASAPI"
        assert not check["vb_cable_required"] and not check["ffmpeg_required"]
        assert not (local / "RoomAudio").exists()
        results["native_audio"] = check

        app = subprocess.Popen([exe], cwd=scratch, env=env)
        try:
            wait_for(lambda: app_window(app.pid) or app.poll() is not None, "installed app window")
            assert app.poll() is None and app_window(app.pid)
            results["first_launch"] = True
        finally:
            if app.poll() is None:
                wait_for(app_already_running, "application command queue")
                for attempt in range(10):
                    try:
                        reply = report(f"quit-{attempt}", "--command", "quit")
                        assert reply["request_sent"]
                        break
                    except subprocess.CalledProcessError:
                        if app.poll() is not None:
                            break
                        time.sleep(.15)
                app.wait(timeout=15)
        results["normal_exit"] = not app_already_running()

        prefs = local / "RoomAudio"
        fixtures = {"settings.json": {"ffmpeg": "", "test_marker": "uninstall-retention"},
                    "speaker_profiles.json": {"test-speaker": {"ratio": 1.25, "selected": False}}}
        for name, payload in fixtures.items():
            (prefs / name).write_text(json.dumps(payload), encoding="utf-8")
        hashes = {name: file_hash(prefs / name) for name in fixtures}
    finally:
        if not app_already_running() and uninstall.is_file():
            subprocess.run([uninstall, "/S"], cwd=scratch, env=env, check=True, timeout=45)
            wait_for(lambda: current_registration() is None and not uninstall.exists(), "uninstall")
    assert not exe.exists()
    results["uninstalled"] = True
    results["configuration_preserved"] = all(file_hash(prefs / name) == digest for name, digest in hashes.items())
    results["audio_defaults_unchanged"] = audio_before == audio_state()
    assert results["configuration_preserved"] and results["audio_defaults_unchanged"] and results["normal_exit"]
    (scratch / "smoke-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=True))


if __name__ == "__main__":
    main()
