"""Room Audio, the Windows panel for Wi-Fi speakers."""
import argparse
import ctypes
import json
import logging
import math
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox

from tray import APP_NAME, TrayIcon, show_existing
from speaker_preferences import MAX_RATIO, PreferencesError
from window_layout import (BG, CARD, INK, DIM, FAINT, GREEN, LINE,
                           SELECTED, MUTED, WARNING, PanelLayout, percent_text)

ROOT = Path(__file__).resolve().parent
ICON = ROOT / "room_audio.ico"


def wifi_name():
    command = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "netsh.exe"
    try:
        result = subprocess.run(
            [command, "wlan", "show", "interfaces"], capture_output=True,
            encoding="oem", errors="replace", timeout=3, check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    match = re.search(r"^[ \t]*SSID[ \t]*:[ \t]*(\S[^\r\n]*)", result.stdout, re.MULTILINE)
    return match.group(1).strip() if match else ""

class Window(PanelLayout):
    def __init__(self, root, settings, state_dir, release_config=None):
        from engine import SpeakerMix
        from device_catalog import DeviceCatalog
        from speaker_preferences import SpeakerPreferences

        self.root, self.base_settings, self.state_dir = root, settings, state_dir
        self.release_config, self.dependencies = release_config, None
        self.settings = settings.for_speakers(())
        self.catalog = DeviceCatalog()
        self.network_info = None
        self.scan_stop = threading.Event()
        self.monitor_stop = threading.Event()
        self.scanning = self.stopping = False
        self.pending_scan = None
        self.balances = {}
        self.preferences = SpeakerPreferences(state_dir / "speaker_profiles.json")
        self.profiles = self.preferences.profiles
        self.selection, self.choice_vars = {}, {}
        self.requested_ids = None
        self.save_after = None
        self.preferences_failed = False
        self.balance_save_failed = False
        self.preferences_issue = ""
        self.mix_devices = ()
        self.events = SimpleQueue()
        self.player = self.thread = None
        self.tray = None
        self.commands = None
        self.closing = self.playing = False
        self.refreshing_levels = False
        self.mix = SpeakerMix(())
        self.rows, self.card_widgets = {}, {}
        self.playback_issue = self.discovery_issue = ""
        self.restore_pending = False
        self.network = tk.StringVar(value="正在识别当前网络…")
        self.count = tk.StringVar()
        self.status = tk.StringVar(value="正在识别当前网络…")
        self.system_hint = tk.StringVar(value="总音量跟随电脑系统")
        root.title(APP_NAME)
        root.iconbitmap(default=str(ICON))
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.hide_window)
        root.bind("<Control-q>", lambda event: self.exit_app())
        root.report_callback_exception = self.report_ui_error

        self.build_panel()
        if self.dependencies is not None:
            self.dependencies.check()

    def watch_network(self):
        stop = self.monitor_stop
        def watch():
            from discovery import current_network
            previous = object()
            while not stop.is_set():
                try:
                    network = current_network()
                    key = network.fingerprint
                    event = ("network", network)
                except Exception as exc:
                    key = ("error", str(exc))
                    event = ("network-error", str(exc))
                if key != previous:
                    self.events.put(event)
                    previous = key
                stop.wait(2)
        threading.Thread(target=watch, name="network-monitor", daemon=True).start()

    def report_ui_error(self, kind, error, traceback):
        logging.error("Panel callback failed", exc_info=(kind, error, traceback))
        self.discovery_issue = str(error)
        if not self.closing:
            self.status.set(f"界面操作未完成：{error}")
            self.update_play_state()

    def remember_balance(self):
        try:
            ratios = self.mix.ratios()
            updates = {speaker.identifier: ratios[speaker.host] for speaker in self.mix_devices
                       if speaker.host in ratios}
            # Validate the whole snapshot before mutating any saved device record.
            if any(isinstance(ratio, bool) or not math.isfinite(ratio) or not 0 <= ratio <= MAX_RATIO
                   for ratio in updates.values()):
                raise ValueError(f"当前比例超出可保存范围 0–{MAX_RATIO:g}，请降低单台比例后重试。")
            for identity in updates:
                if not isinstance(self.profiles.get(identity, {}), dict):
                    raise PreferencesError("设备档案格式无法安全修改，原有内容已保留。")
            for identity, ratio in updates.items():
                self.balances[identity] = ratio
                self.preferences.set_ratio(identity, ratio)
            self.balance_save_failed = False
            return True
        except (ValueError, TypeError, PreferencesError) as exc:
            self.balance_save_failed = True
            self.preference_failure(exc)
            return False

    def preference_failure(self, error):
        self.preferences_failed = True
        self.preferences_issue = str(error)
        logging.error("Could not save speaker preferences: %s", error)
        self.status.set(f"设置未保存：{error}")
        self.update_play_state()

    def save_preferences(self):
        if self.save_after is not None:
            try:
                self.root.after_cancel(self.save_after)
            except tk.TclError:
                pass
            self.save_after = None
        if getattr(self, "balance_save_failed", False):
            return False
        try:
            self.preferences.save()
            self.preferences_failed = False
            self.preferences_issue = ""
            return True
        except (OSError, ValueError, PreferencesError) as exc:
            self.preference_failure(exc)
            return False

    def schedule_preferences_save(self):
        if self.save_after is not None:
            self.root.after_cancel(self.save_after)
        self.save_after = self.root.after(400, self.save_preferences)

    def selected_speakers(self):
        return tuple(speaker for speaker in self.catalog.devices if self.selection.get(speaker.identifier, False))

    def update_play_state(self):
        busy = self.player is not None or self.thread is not None
        dependencies = getattr(self, "dependencies", None)
        if dependencies is not None:
            dependencies.enable(not (self.closing or self.stopping or self.scanning or busy))
        selected = len(self.selected_speakers())
        available = (not self.preferences_failed and not getattr(self, "restore_pending", False)
                     and (dependencies is None or dependencies.ready)
                     and self.catalog.can_play(self.network_info) and 1 <= selected <= 8)
        error = self.preferences_failed or bool(getattr(self, "playback_issue", "")) or bool(getattr(self, "discovery_issue", ""))
        style = "Play.TButton"
        if self.closing:
            phase, text, enabled = "正在退出", "正在退出…", False
        elif self.stopping:
            phase, text, enabled = "正在停止", "正在停止…", False
        elif self.scanning:
            phase, text, enabled = "正在搜索", "正在搜索…", False
        elif busy:
            phase, text, enabled = (("播放中", "停止播放", True) if self.playing
                                     else ("正在连接", "取消连接", True))
            style = "Stop.TButton"
        else:
            phase = ("需要处理" if error else "等待选择" if not 1 <= selected <= 8
                     else "就绪")
            text, enabled = "重试播放" if getattr(self, "playback_issue", "") else "开始播放", available
        scan_disabled = self.closing or self.stopping or self.scanning or (busy and not self.playing)
        hint = "停止后可调整选择" if busy or self.stopping else "勾选 1–8 台"
        scan_text = "停止并搜索" if busy and self.playing else "搜索中…" if self.scanning else "搜索音箱"
        if self.preferences_failed:
            message = "设置未保存：" + getattr(self, "preferences_issue", "请检查设备档案。")
            if self.status.get() != message:
                self.status.set(message)
        presentation = (phase, text, enabled, style, scan_disabled, scan_text, hint, error)
        if getattr(self, "_presentation", None) == presentation:
            return
        self._presentation = presentation
        self.play.configure(text=text, style=style)
        self.play.state(["!disabled"] if enabled else ["disabled"])
        self.scan.configure(text=scan_text)
        self.scan.state(["disabled"] if scan_disabled else ["!disabled"])
        if hasattr(self, "phase_badge"):
            self.phase_badge.configure(text=phase, fg=WARNING if error else GREEN if self.playing else DIM,
                                       bg="#30241F" if error else "#20372D" if self.playing else CARD)
            self.status_label.configure(fg=WARNING if error else DIM)
            self.selection_hint.configure(text=hint)

    def primary_action(self):
        if self.closing or self.stopping or self.scanning:
            return
        if self.player is not None or self.thread is not None:
            self.stop_playback()
        else:
            self.start()

    def stop_playback(self):
        if self.closing or self.stopping or (self.player is None and self.thread is None):
            return
        self.remember_balance()
        self.save_preferences()
        self.pending_scan = None
        self.requested_ids = None
        self.stopping = True
        self.status.set("正在停止投放，恢复电脑声音…")
        if self.player is not None:
            self.player.stop.set()
        self.update_play_state()
        self.refresh_levels()

    def apply_selection(self):
        from engine import SpeakerMix
        devices = self.selected_speakers()
        if len(devices) > 8:
            devices = ()
        self.settings = self.base_settings.for_speakers(devices, self.profiles)
        self.mix_devices = tuple(devices)
        self.mix = SpeakerMix(self.settings.hosts)
        self.mix.restore_ratios({speaker.host: self.preferences.ratio(speaker.identifier) for speaker in devices})
        self.balance_save_failed = False
        self.update_play_state()

    def choice_changed(self, identifier, selected=None):
        if self.closing or self.stopping or self.scanning or self.thread is not None or self.player is not None:
            return
        if identifier not in {speaker.identifier for speaker in self.catalog.devices}:
            return
        if selected is None:
            selected = self.choice_vars[identifier][0].get()
        self.selection[identifier] = bool(selected)
        self.preferences.set_selected(identifier, bool(selected))
        self.apply_selection()
        if self.save_preferences():
            self.update_play_state()
        self.show_count()
        self.refresh_levels()
        if not self.preferences_failed:
            count = len(self.selected_speakers())
            self.status.set("请勾选参与播放的音箱。" if not count else
                            "一次最多选择 8 台，请取消多余勾选。" if count > 8 else
                            f"已选择 {count} 台，点击“开始播放”投放电脑声音。")

    def clear_devices(self, network):
        self.remember_balance()
        self.save_preferences()
        self.scan_stop.set()
        self.catalog.invalidate(network)
        self.scanning = False
        self.settings = self.base_settings.for_speakers(())
        self.selection.clear()
        self.render_devices()
        self.show_count()
        self.play.state(["disabled"])

    def network_changed(self, network):
        if self.closing:
            return
        if (network is not None and self.network_info is not None
                and network.fingerprint == self.network_info.fingerprint):
            return
        self.network_info = network
        self.discovery_issue = ""
        self.requested_ids = None
        logging.info("Network changed: active_interfaces=%d; old discovery invalidated",
                     len(network.addresses) if network else 0)
        self.network.set(f"Wi-Fi · {network.ssid}" if network and network.ssid else "当前局域网")
        self.clear_devices(network)
        self.status.set("网络已变化，正在重新搜索…" if network and network.addresses else "网络未连接，请连接音箱所在的局域网。")
        self.queue_scan(network, False)

    def queue_scan(self, network, auto_start):
        if self.closing:
            return
        self.pending_scan = (network, auto_start) if network and network.addresses else None
        if self.thread is not None or self.player is not None:
            self.stopping = True
            self.scan.state(["disabled"])
            if self.player is not None:
                self.player.stop.set()
            self.status.set("正在正常停止旧连接并恢复电脑声音…")
            self.update_play_state()
            self.refresh_levels()
            return
        if self.stopping:
            return
        self.scan.state(["!disabled"])
        if self.pending_scan is not None:
            network, auto_start = self.pending_scan
            self.pending_scan = None
            self.launch_scan(network, auto_start)

    def search(self, auto_start=False):
        if self.closing:
            return
        self.discovery_issue = ""
        if not auto_start:
            self.requested_ids = None
        self.clear_devices(self.network_info)
        self.queue_scan(self.network_info, auto_start)

    def launch_scan(self, network, auto_start):
        self.scanning = True
        token = self.catalog.begin(network)
        self.scan_stop = stop = threading.Event()
        self.scan.state(["disabled"])
        self.status.set("正在确认所选音箱，请稍候…" if auto_start else "正在搜索当前网络中的音箱…")
        self.count.set("发现中…")
        self.update_play_state()
        logging.info("Searching local receivers: generation=%d", token)
        def run():
            from discovery import discover_speakers
            try:
                devices, error = discover_speakers(network, stop), None
            except Exception as exc:
                devices, error = (), str(exc)
            self.events.put(("scan-result", (token, network, devices, error, auto_start)))
        threading.Thread(target=run, name="speaker-discovery", daemon=True).start()

    def scan_result(self, result):
        token, network, devices, error, auto_start = result
        if self.closing or token != self.catalog.generation:
            return
        self.scanning = False
        self.scan.state(["!disabled"])
        try:
            if error:
                raise RuntimeError(error)
            if self.network_info is None or network.fingerprint != self.network_info.fingerprint:
                raise RuntimeError("网络已变化，请重新搜索。")
            if not self.catalog.apply(token, network, devices):
                return
            self.selection = {speaker.identifier: (speaker.identifier in (self.requested_ids or ()) if auto_start
                              else self.preferences.selected(speaker.identifier)) for speaker in self.catalog.devices}
            for identity, selected in self.selection.items():
                self.preferences.set_selected(identity, selected)
            self.apply_selection()
            logging.info("Discovery complete: generation=%d receivers=%d selected=%d",
                         token, len(self.catalog.devices), len(self.selected_speakers()))
            self.render_devices()
            self.show_count()
            self.refresh_levels()
            selected = len(self.selected_speakers())
            self.status.set("未发现本地音箱，请确认处于同一局域网且已开启 AirPlay。" if not self.rows else
                            "请勾选参与播放的音箱。" if not selected else
                            "一次最多选择 8 台，请取消多余勾选。" if selected > 8 else
                            f"已选择 {selected} 台，点击“开始播放”投放电脑声音。")
            if self.save_preferences():
                self.update_play_state()
                if auto_start and 1 <= selected <= 8:
                    self.begin_playback(network)
        except Exception as exc:
            logging.warning("Discovery rejected: %s", exc)
            self.catalog.fail(token)
            self.settings = self.base_settings.for_speakers(())
            self.render_devices()
            self.show_count()
            self.play.state(["disabled"])
            self.status.set(f"搜索未完成：{exc}")
            self.discovery_issue = str(exc)
            self.update_play_state()

    def show_count(self, online=None):
        total, selected = len(self.rows), len(self.selected_speakers())
        self.count.set(f"发现 {total} 台 · 已选 {selected} 台" if online is None else f"发现 {total} 台 · 正在播放 {online} 台")

    def refresh_levels(self):
        master, gains = self.mix.snapshot()
        playing = self.playing and not self.closing
        adjustable = playing and not self.stopping and not master.muted and master.scalar > 0
        selection_locked = self.closing or self.scanning or self.stopping or self.thread is not None or self.player is not None
        for choice, check in self.choice_vars.values():
            check.state(["disabled"] if selection_locked else ["!disabled"])
        self.refreshing_levels = True
        try:
            for host, (label, value, slider) in self.rows.items():
                amount = gains.get(host, 0) * 100 if playing else 0
                if abs(float(value.get() or 0) - amount) > 1e-6:
                    value.set(amount)
                text = percent_text(amount / 100, fine=True) if playing and host in gains else "—"
                if label.get() != text:
                    label.set(text)
                slider.state(["!disabled"] if adjustable and host in gains else ["disabled"])
            self.refresh_card_surfaces(playing, gains)
            if hasattr(self, "system_hint"):
                hint = ("系统已静音 · 取消静音后保留各台比例" if master.muted else
                        f"系统音量 {percent_text(master.scalar)} · 所有音箱按比例同步") if playing else "开始播放后可调节音量 · 比例自动保存"
                if self.system_hint.get() != hint:
                    self.system_hint.set(hint)
        finally:
            self.refreshing_levels = False

    def refresh_card_surfaces(self, playing, gains):
        if not hasattr(self, "card_widgets"):
            return
        if not hasattr(self, "_card_states"):
            self._card_states = {}
        for host, (row, name, badge, value, check, identity) in self.card_widgets.items():
            selected = self.selection.get(identity, False)
            state = ("停止中" if self.stopping else "播放中") if playing and host in gains else "已选择" if selected else "未参与"
            surface = SELECTED if selected else MUTED
            key = (id(row), selected, state)
            if self._card_states.get(host) == key:
                continue
            self._card_states[host] = key
            row.configure(bg=surface, highlightbackground="#35564D" if selected else LINE)
            name.configure(bg=surface, fg=INK if selected else FAINT)
            badge.configure(bg=surface, fg=GREEN if selected else FAINT, text=state)
            value.configure(bg=surface, fg=INK if selected else FAINT)
            check.set_surface(surface)
            self.rows[host][2].configure(bg=surface)

    def adjust(self, host, amount):
        if not self.playing or self.closing or self.stopping or self.refreshing_levels:
            return
        self.mix.set_speaker_percent(host, float(amount))
        self.remember_balance()
        self.schedule_preferences_save()
        self.refresh_levels()

    def start(self):
        if self.closing or self.scanning or self.stopping or self.thread is not None or self.player is not None:
            return
        if self.preferences_failed or getattr(self, "restore_pending", False):
            return
        dependencies = getattr(self, "dependencies", None)
        if dependencies is not None and not dependencies.ready:
            return
        devices = self.selected_speakers()
        if not 1 <= len(devices) <= 8:
            return
        self.requested_ids = frozenset(speaker.identifier for speaker in devices)
        self.playback_issue = ""
        # Reconfirm every endpoint before connecting, even on the same SSID.
        self.search(auto_start=True)

    def begin_playback(self, network):
        from engine import Player

        if (self.closing or self.stopping or self.scanning
                or self.thread is not None or self.player is not None
                or not self.catalog.can_play(network)
                or not self.catalog.can_play(self.network_info)
                or self.preferences_failed or getattr(self, "restore_pending", False)
                or not 1 <= len(self.settings.hosts) <= 8):
            return
        self.status.set("正在连接本次搜索到的音箱…")
        self.player = Player(self.settings, self.state_dir, self.emit, self.mix, network)
        self.thread = threading.Thread(target=self.player.run, name="playback")
        self.thread.start()
        self.update_play_state()
        self.refresh_levels()

    def emit(self, event, value):
        self.events.put((event, value))

    def show_window(self):
        if not self.closing:
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()

    def hide_window(self):
        if self.closing:
            return
        if self.tray is not None and self.tray.ensure_icon():
            self.root.withdraw()
        else:
            self.root.iconify()

    def exit_app(self):
        if self.closing:
            return
        self.remember_balance()
        self.save_preferences()
        self.closing = True
        self.pending_scan = None
        self.scan_stop.set()
        self.monitor_stop.set()
        self.catalog.invalidate()
        if not self.thread or not self.thread.is_alive():
            self.warn_unsaved()
            self.root.destroy()
            return
        self.refresh_levels()
        self.play.state(["disabled"])
        self.exit.configure(text="正在退出…")
        self.exit.state(["disabled"])
        self.player.stop.set()

    def warn_unsaved(self):
        if self.preferences_failed:
            messagebox.showwarning(APP_NAME, "本次音箱设置未能保存；已有档案已保留。\n" +
                                   getattr(self, "preferences_issue", ""), parent=self.root)

    def finish_stop(self, issue):
        # Player emits stopped just before returning; never overlap two senders.
        if self.thread and self.thread.is_alive():
            self.root.after(50, lambda: self.finish_stop(issue))
            return
        self.stopping = False
        self.player = self.thread = None
        self.show_count()
        self.refresh_levels()
        if self.closing and not issue and not (self.state_dir / "native-restore.json").exists():
            self.warn_unsaved()
            self.root.destroy()
            return True
        was_closing = self.closing
        self.closing = False
        self.exit.configure(text="退出")
        self.exit.state(["!disabled"])
        self.scan.state(["!disabled"])
        self.restore_pending = (self.state_dir / "native-restore.json").exists()
        self.playback_issue = issue or ("电脑声音尚未恢复，请检查系统输出设备。" if self.restore_pending else "")
        if was_closing:
            self.monitor_stop = threading.Event()
            self.watch_network()
        if issue:
            self.pending_scan = None
            self.status.set(f"播放已停止：{issue}")
            logging.error("Playback requires attention: %s", issue)
        elif self.pending_scan is not None and not self.restore_pending:
            network, auto_start = self.pending_scan
            self.pending_scan = None
            self.queue_scan(network, auto_start)
        elif self.restore_pending:
            self.status.set(self.playback_issue)
        else:
            self.status.set("声音已回到电脑。可调整音箱选择，或再次开始播放。")
        self.update_play_state()

    def poll(self):
        changed = False
        commands = getattr(self, "commands", None)
        action = commands.drain() if commands is not None else None
        if action:
            changed = True
            logging.info("Windows command received: %s", action)
            if action == "quit":
                self.exit_app()
                if not self.thread or not self.thread.is_alive():
                    return
            elif action == "stop":
                self.stop_playback()
            elif action == "play":
                self.start()
            elif action == "search" and not (self.closing or self.stopping or self.scanning):
                self.search()
        while True:
            try:
                event, value = self.events.get_nowait()
                changed = True
            except Empty:
                break
            if event == "network":
                self.network_changed(value)
            elif event == "network-error":
                self.network_changed(None)
                self.status.set(f"无法读取当前网络：{value}")
            elif event == "scan-result":
                self.scan_result(value)
            elif event == "system-volume":
                self.refresh_levels()
            elif event == "playing":
                if (self.closing or self.stopping or not self.catalog.can_play(self.network_info)
                        or self.player is None or self.player.stop.is_set()):
                    if self.player is not None:
                        self.player.stop.set()
                else:
                    self.playing = True
                    self.status.set("电脑声音正在投放，调节系统音量可按比例控制全部音箱。")
                    self.show_count(value)
                    self.refresh_levels()
            elif event == "stopped":
                self.remember_balance()
                self.save_preferences()
                self.playing = False
                self.stopping = True
                self.play.state(["disabled"])
                if self.finish_stop(value):
                    return
        if changed:
            self.update_play_state()
        self.root.after(25, self.poll)
        if self.tray is not None:
            self.tray.dispatch()


def state_path():
    return Path(os.environ["LOCALAPPDATA"]) / "RoomAudio"


def state_dir():
    folder = state_path()
    folder.mkdir(parents=True, exist_ok=True)
    log = RotatingFileHandler(folder / "room-audio.log", maxBytes=256_000,
                              backupCount=1, encoding="utf-8")
    logging.basicConfig(handlers=[log], format="%(asctime)s %(levelname)s %(message)s",
                        level=logging.INFO)
    return folder


def main():
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--report", type=Path, help="write a JSON result for a command-line operation")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="read-only endpoint and dependency check")
    mode.add_argument("--restore", action="store_true", help="restore playback endpoints after an interrupted run")
    mode.add_argument("--discover", action="store_true", help="read-only discovery on the current local network")
    mode.add_argument("--command", choices=("play", "stop", "search", "quit"),
                      help="send a Windows named-event command to the running app; no pointer or focus control")
    opts = parser.parse_args()
    if opts.report is not None and not (opts.check or opts.restore or opts.discover or opts.command):
        parser.error("--report requires --check, --restore, --discover or --command")

    def report(result):
        content = json.dumps(result, ensure_ascii=False, indent=2)
        if opts.report is not None:
            opts.report.write_text(content + "\n", encoding="utf-8")
        elif sys.stdout is not None:
            print(content)

    if opts.command:
        from app_commands import request_command
        if not request_command(opts.command):
            report({"command": opts.command, "request_sent": False})
            raise RuntimeError("小米全屋播放尚未运行，或当前实例不支持命令控制。")
        report({"command": opts.command, "request_sent": True})
        return
    if opts.discover:
        from dataclasses import asdict
        from discovery import current_network, discover_speakers
        network = current_network()
        devices = discover_speakers(network, threading.Event())
        report({"network": asdict(network), "speakers": [asdict(s) for s in devices]})
        return
    from engine import CaptureBuffer, Settings, recover
    from native_capture import NativeCapture
    from native_route import recover_native
    from windows_audio import AlreadyRunning, SingleInstance, WindowsAudio
    frozen = getattr(sys, "frozen", False)
    config = opts.config or (state_path() if frozen else ROOT) / "settings.json"

    if frozen:
        # Load the bundled native modules before restoring normal DLL search
        # paths for system programs and the user-selected FFmpeg.
        import zeroconf
        ctypes.windll.kernel32.SetDllDirectoryW(None)

    if opts.check:
        with WindowsAudio() as win:
            capture = NativeCapture(win.default().id, CaptureBuffer())
            try:
                capture.start()
            finally:
                capture.close()
            report({"ready": True, "backend": "Windows WASAPI",
                    "vb_cable_required": False, "ffmpeg_required": False})
        return

    try:
        with SingleInstance():
            folder = state_dir()
            journal = folder / "native-restore.json"
            old_journal = folder / "restore.json"
            if journal.is_file() or old_journal.is_file():
                with WindowsAudio() as win:
                    recover(win, old_journal)
                    recover_native(win, journal)
            if opts.restore:
                if opts.report is not None:
                    report({"restore_pending": journal.exists()})
                elif sys.stdout is not None:
                    print("播放输出恢复检查完成。")
                return
            settings = Settings.load(config, require_ffmpeg=False, search_path=False)
            root = tk.Tk()
            app = Window(root, settings, folder)
            from app_commands import AppCommands
            app.commands = AppCommands()
            try:
                app.tray = TrayIcon(app.show_window, app.exit_app, ICON)
            except OSError:
                logging.exception("Could not create the Windows tray icon")
            try:
                root.mainloop()
            finally:
                try:
                    app.monitor_stop.set()
                    app.scan_stop.set()
                    if app.thread and app.thread.is_alive():
                        app.player.stop.set()
                        app.thread.join()
                finally:
                    if app.tray is not None:
                        app.tray.close()
                    if app.commands is not None:
                        app.commands.close()
    except AlreadyRunning:
        if opts.restore or not show_existing():
            raise


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        logging.exception("RoomAudio failed")
        if any(arg in ("--check", "--restore", "--discover", "--command") for arg in sys.argv):
            raise SystemExit(str(error)) from None
        ctypes.windll.user32.MessageBoxW(None, str(error), APP_NAME, 0x10)
        raise SystemExit(1) from None

