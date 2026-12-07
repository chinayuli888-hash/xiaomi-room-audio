"""Playback setup for the installed app."""

from dataclasses import replace
import logging
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from release_dependencies import (DependencyStatus, FFMPEG_URL, VB_CABLE_URL,
                                  check_dependencies, save_ffmpeg)


class DependencyPanel:
    def __init__(self, app, parent, config_path):
        self.app, self.config_path = app, config_path
        self.status = None
        self.checking = False
        self.allowed = True
        self.dialog = None
        self.summary = tk.StringVar(parent, "正在检查播放依赖…")
        self.details = tk.StringVar(parent)
        self.btn = ttk.Button(parent, text="播放依赖", command=self.show_dialog,
                              style="Search.TButton")
        self.btn.pack(side="right")
        ttk.Label(parent, textvariable=self.summary, style="Setup.TLabel").pack(side="left", fill="x", expand=True)

    @property
    def ready(self):
        return not self.checking and self.status is not None and self.status.ready

    def enable(self, allowed):
        self.allowed = allowed
        self.btn.state(["!disabled"] if allowed else ["disabled"])
        if self.dialog is not None and self.dialog.winfo_exists():
            enabled = allowed and not self.checking
            for button in self.dialog_buttons:
                button.state(["!disabled"] if enabled else ["disabled"])

    def check(self, selected=None):
        if not self.allowed or self.checking:
            return
        self.checking = True
        self.summary.set("正在检查播放依赖…")
        self.details.set("正在检查 FFmpeg 和 VB-CABLE…")
        self.enable(self.allowed)
        self.app.update_play_state()
        results = SimpleQueue()
        ffmpeg = selected or self.app.base_settings.ffmpeg

        def inspect():
            try:
                result = check_dependencies(ffmpeg)
                if selected is not None and not result.ffmpeg_issue:
                    try:
                        save_ffmpeg(self.config_path, ffmpeg)
                    except (OSError, ValueError):
                        logging.exception("Could not save installed FFmpeg selection")
                        result = replace(result, ffmpeg_issue="无法保存 FFmpeg 位置，请检查用户目录权限或设置文件。")
            except Exception:
                logging.exception("Playback dependency check failed")
                result = DependencyStatus("无法完成检查，请重试。", "")
            results.put(result)

        def accept():
            try:
                result = results.get_nowait()
            except Empty:
                self.app.root.after(50, accept)
                return
            self.checking = False
            self.status = result
            if selected is not None and not result.ffmpeg_issue:
                self.app.base_settings = replace(self.app.base_settings, ffmpeg=ffmpeg)
                self.app.settings = replace(self.app.settings, ffmpeg=ffmpeg)
            self.summary.set("播放依赖已就绪" if result.ready else "请配置播放依赖")
            self.details.set(f"FFmpeg：{result.ffmpeg_issue or '支持 DirectShow'}\n\n"
                             f"VB-CABLE：{result.cable_issue or '输入和输出已就绪'}")
            self.enable(self.allowed)
            self.app.update_play_state()

        threading.Thread(target=inspect, name="playback-preflight", daemon=True).start()
        self.app.root.after(50, accept)

    def choose_ffmpeg(self):
        chosen = filedialog.askopenfilename(parent=self.dialog, title="选择可信来源的 ffmpeg.exe",
                                            filetypes=[("FFmpeg 可执行文件", "ffmpeg.exe")])
        if chosen:
            self.check(Path(chosen).resolve())

    def show_dialog(self):
        if self.dialog is not None and self.dialog.winfo_exists():
            self.dialog.lift()
            return
        self.dialog = dialog = tk.Toplevel(self.app.root)
        dialog.title("播放依赖")
        dialog.transient(self.app.root)
        dialog.resizable(False, False)
        box = ttk.Frame(dialog, padding=18)
        box.pack(fill="both", expand=True)
        ttk.Label(box, textvariable=self.details, wraplength=420, justify="left").pack(anchor="w")
        links = ttk.Frame(box)
        links.pack(fill="x", pady=(14, 8))
        ttk.Button(links, text="FFmpeg 下载入口",
                   command=lambda: os.startfile(FFMPEG_URL)).pack(side="left", padx=(0, 8))
        ttk.Button(links, text="VB-Audio 官网",
                   command=lambda: os.startfile(VB_CABLE_URL)).pack(side="left")
        actions = ttk.Frame(box)
        actions.pack(fill="x")
        choose = ttk.Button(actions, text="选择 FFmpeg…", command=self.choose_ffmpeg)
        recheck = ttk.Button(actions, text="重新检查", command=self.check)
        choose.pack(side="left", padx=(0, 8))
        recheck.pack(side="left")
        ttk.Button(actions, text="关闭", command=dialog.destroy).pack(side="right", padx=(12, 0))
        self.dialog_buttons = (choose, recheck)
        self.enable(self.allowed)
