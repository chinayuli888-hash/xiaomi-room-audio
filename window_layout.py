"""Compact, resizable native panel; audio and selection logic live in Window."""
import logging
import tkinter as tk
from tkinter import ttk

from selection_toggle import SelectionToggle
from volume_slider import VolumeSlider

BG, CARD, ROW = "#10151B", "#1B242D", "#171D24"
INK, DIM, FAINT = "#F0F5F7", "#A8B5C0", "#758592"
GREEN, GREEN_INK = "#62E5AC", "#0A2D20"
LINE, SELECTED, MUTED, WARNING = "#2B3742", "#1B2C29", "#141A20", "#F0B89E"
FONT = "Microsoft YaHei UI"


def percent_text(scalar, *, fine=False):
    """Keep a quiet but nonzero signal distinct from an explicit 0% mute."""
    percent = scalar * 100
    if fine and 0 < percent < 10:
        return "<0.1%" if percent < 0.1 else f"{percent:.1f}%"
    return "<1%" if 0 < percent < 1 else f"{round(percent)}%"


def wifi_icon(parent):
    mark = tk.Canvas(parent, width=31, height=31, bg=CARD, highlightthickness=0)
    for box in [(2, 7, 29, 30), (7, 12, 24, 29), (12, 17, 19, 28)]:
        mark.create_arc(*box, start=46, extent=88, outline=GREEN, width=2, style=tk.ARC)
    mark.create_oval(14, 23, 17, 26, fill=GREEN, outline="")
    return mark


class PanelLayout:
    def build_panel(self):
        root = self.root
        self.configure_styles()
        main = tk.Frame(root, bg=BG, padx=20, pady=18)
        main.pack(fill="both", expand=True)
        network = tk.Frame(main, bg=CARD, padx=14, pady=13)
        network.pack(fill="x", pady=(0, 12))
        network.columnconfigure(1, weight=1)
        wifi_icon(network).grid(row=0, column=0, rowspan=2, padx=(0, 10))
        self.network_label = tk.Label(network, textvariable=self.network, bg=CARD, fg=INK,
                                      font=(FONT, 11, "bold"), anchor="w", justify="left", wraplength=245)
        self.network_label.grid(row=0, column=1, sticky="ew")
        tk.Label(network, textvariable=self.count, bg=CARD, fg=DIM, font=(FONT, 9),
                 anchor="w").grid(row=1, column=1, sticky="w", pady=(4, 0))
        self.scan = ttk.Button(network, text="搜索音箱", command=self.search, style="Search.TButton")
        self.scan.grid(row=0, column=2, rowspan=2, padx=(12, 0))
        self.scan.state(["disabled"])

        status_area = tk.Frame(main, bg=BG)
        status_area.pack(fill="x", pady=(0, 14))
        self.phase_badge = tk.Label(status_area, text="准备中", bg=CARD, fg=DIM,
                                    font=(FONT, 9, "bold"), padx=9, pady=4)
        self.phase_badge.pack(side="left", anchor="n", padx=(0, 9))
        self.status_label = tk.Label(status_area, textvariable=self.status, bg=BG, fg=DIM,
                                    anchor="w", justify="left", font=(FONT, 9), wraplength=385)
        self.status_label.pack(side="left", fill="x", expand=True)
        section = tk.Frame(main, bg=BG)
        section.pack(fill="x", pady=(0, 7))
        tk.Label(section, text="参与播放的音箱", bg=BG, fg=INK,
                 font=(FONT, 10, "bold")).pack(side="left")
        self.selection_hint = tk.Label(section, text="勾选 1–8 台", bg=BG, fg=FAINT, font=(FONT, 9))
        self.selection_hint.pack(side="right")

        # Pack fixed controls before the expanding list, keeping them visible
        # when the user makes the window shorter or discovers many receivers.
        footer = tk.Frame(main, bg=BG)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        tk.Frame(footer, bg=LINE, height=1).pack(fill="x", pady=(0, 10))
        tk.Label(footer, textvariable=self.system_hint, bg=BG, fg=DIM,
                 font=(FONT, 9), anchor="w").pack(fill="x", pady=(0, 9))
        if self.release_config is not None:
            from dependency_panel import DependencyPanel
            setup_row = ttk.Frame(footer, style="Setup.TFrame")
            setup_row.pack(fill="x", pady=(0, 9))
            self.dependencies = DependencyPanel(self, setup_row, self.release_config)
        actions = tk.Frame(footer, bg=BG)
        actions.pack(fill="x")
        self.play = ttk.Button(actions, text="开始播放", command=self.primary_action, style="Play.TButton")
        self.play.pack(side="left", fill="x", expand=True, padx=(0, 9))
        self.exit = ttk.Button(actions, text="退出", width=10, command=self.exit_app, style="Exit.TButton")
        self.exit.pack(side="right")
        tk.Label(footer, text="× 收起到托盘 · 退出结束程序并恢复电脑声音", bg=BG, fg=FAINT,
                 font=(FONT, 8), anchor="center").pack(fill="x", pady=(11, 0))

        list_area = tk.Frame(main, bg=BG)
        list_area.pack(fill="both", expand=True)
        list_area.columnconfigure(0, weight=1)
        list_area.rowconfigure(0, weight=1)
        self.list_canvas = tk.Canvas(list_area, bg=BG, height=80, width=460, highlightthickness=0)
        self.list_canvas.grid(row=0, column=0, sticky="nsew")
        self.list_scroll = ttk.Scrollbar(list_area, orient="vertical", command=self.list_canvas.yview,
                                         style="Room.Vertical.TScrollbar")
        self.list_canvas.configure(yscrollcommand=self.list_scroll.set)
        self.speaker_list = tk.Frame(self.list_canvas, bg=BG)
        self.list_window = self.list_canvas.create_window((0, 0), window=self.speaker_list, anchor="nw")
        self.speaker_list.bind("<Configure>", lambda _: self.list_canvas.configure(scrollregion=self.list_canvas.bbox("all")))
        self.list_canvas.bind("<Configure>", self.resize_list)
        self.render_devices()
        self.show_count()
        self.refresh_levels()
        self.update_play_state()
        self.watch_network()
        root.update_idletasks()
        root.geometry(f"{max(520, root.winfo_reqwidth())}x{max(430, root.winfo_reqheight())}")
        root.minsize(480, 430)
        root.bind("<Configure>", self.resize_labels)
        root.after(25, self.poll)

    def render_devices(self):
        self.rows.clear()
        self.choice_vars.clear()
        self.card_widgets.clear()
        self._card_states = {}
        for widget in self.speaker_list.winfo_children():
            widget.destroy()
        for speaker in self.catalog.devices:
            host = speaker.host
            row = tk.Frame(self.speaker_list, bg=ROW, padx=12, pady=9,
                           highlightthickness=1, highlightbackground=LINE)
            row.pack(fill="x", pady=(0, 8))
            row.columnconfigure(1, weight=1)
            choice = tk.BooleanVar(value=self.selection.get(speaker.identifier, False))
            check = SelectionToggle(row, variable=choice, background=ROW,
                                    command=lambda identity=speaker.identifier: self.choice_changed(identity))
            check.grid(row=0, column=0, sticky="w", padx=(0, 8))
            self.choice_vars[speaker.identifier] = (choice, check)
            profile = self.profiles.get(speaker.identifier, {})
            name = profile.get("name") if isinstance(profile, dict) else None
            name = name if isinstance(name, str) and name.strip() else speaker.name
            name_label = tk.Label(row, text=name, bg=ROW, fg=INK, font=(FONT, 10, "bold"),
                                  anchor="w", justify="left", wraplength=310)
            name_label.grid(row=0, column=1, sticky="ew", padx=(0, 9))
            state_label = tk.Label(row, text="已选择", bg=ROW, fg=GREEN, font=(FONT, 8))
            state_label.grid(row=0, column=2, sticky="e")
            value = tk.DoubleVar()
            label = tk.StringVar(value="—")
            slider = VolumeSlider(row, variable=value, background=ROW,
                                  command=lambda amount, host=host: self.adjust(host, amount))
            slider.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(4, 0))
            value_label = tk.Label(row, textvariable=label, bg=ROW, fg=INK,
                                   font=("Segoe UI", 12, "bold"), anchor="e", width=5)
            value_label.grid(row=1, column=2, sticky="e", padx=(10, 0), pady=(4, 0))
            self.rows[host] = (label, value, slider)
            self.card_widgets[host] = (row, name_label, state_label, value_label, check, speaker.identifier)
            name_label.bind("<Button-1>", lambda event, toggle=check: toggle._toggle(event))
            for widget in row.winfo_children():
                widget.bind("<MouseWheel>", self.scroll_devices)
            row.bind("<MouseWheel>", self.scroll_devices)
        if not self.rows:
            tk.Label(self.speaker_list, text="还没有可选音箱\n确认音箱与电脑在同一网络，再点击“搜索音箱”",
                     bg=ROW, fg=DIM, font=(FONT, 10), justify="center", padx=12, pady=24).pack(fill="x")
        self.root.update_idletasks()
        content_height = self.speaker_list.winfo_reqheight()
        children = self.speaker_list.winfo_children()
        first_four = (children[3].winfo_y() + children[3].winfo_height() + 8
                      if len(self.rows) > 4 else content_height)
        visible_height = min(400, max(80, first_four))
        self.list_canvas.configure(height=visible_height)
        if content_height > visible_height:
            self.list_scroll.grid(row=0, column=1, sticky="ns")
        else:
            self.list_scroll.grid_remove()
        self.root.update_idletasks()
        # Grow for the first search result; do not undo a user's larger window.
        width = max(520, self.root.winfo_width(), self.root.winfo_reqwidth())
        height = max(430, self.root.winfo_height())
        if self.rows and not getattr(self, "_sized_for_devices", False):
            height = max(height, self.root.winfo_reqheight())
            self._sized_for_devices = True
        self.root.geometry(f"{width}x{height}")
        logging.info("Panel rendered: rows=%d selected=%d", len(self.rows), len(self.selected_speakers()))

    def resize_list(self, event):
        self.list_canvas.itemconfigure(self.list_window, width=event.width)
        if self.speaker_list.winfo_reqheight() > event.height + 1:
            if not self.list_scroll.winfo_ismapped():
                self.list_scroll.grid(row=0, column=1, sticky="ns")
        elif self.list_scroll.winfo_ismapped():
            self.list_scroll.grid_remove()

    def resize_labels(self, event):
        if event.widget is not self.root:
            return
        width = max(320, event.width - 42)
        self.status_label.configure(wraplength=max(225, width - 95))
        self.network_label.configure(wraplength=max(145, width - 170))
        for row, name, state, value, check, identity in self.card_widgets.values():
            name.configure(wraplength=max(170, width - 150))

    def scroll_devices(self, event):
        if self.speaker_list.winfo_reqheight() > self.list_canvas.winfo_height():
            self.list_canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def configure_styles(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Setup.TFrame", background=BG)
        style.configure("Setup.TLabel", foreground=DIM, background=BG, font=(FONT, 9))
        style.configure("Room.Vertical.TScrollbar", background=LINE, troughcolor=BG,
                        bordercolor=BG, lightcolor=LINE, darkcolor=LINE,
                        arrowcolor=DIM, arrowsize=12)
        style.map("Room.Vertical.TScrollbar", background=[("active", "#425B58")])
        style.configure("Play.TButton", font=(FONT, 10, "bold"), foreground=GREEN_INK,
                        background=GREEN, bordercolor=GREEN, darkcolor=GREEN,
                        lightcolor=GREEN, padding=(14, 10))
        style.map("Play.TButton", foreground=[("disabled", "#81978B")],
                  background=[("disabled", "#24332C"), ("active", "#85EEC0")],
                  bordercolor=[("disabled", "#24332C")])
        style.configure("Stop.TButton", font=(FONT, 10, "bold"), foreground=GREEN,
                        background="#20372D", bordercolor="#3B7560", darkcolor="#20372D",
                        lightcolor="#20372D", padding=(14, 10))
        style.map("Stop.TButton", background=[("active", "#2B493C"), ("disabled", "#24332C")])
        style.configure("Exit.TButton", font=(FONT, 10), foreground=INK,
                        background=CARD, bordercolor="#3B4854", darkcolor=CARD,
                        lightcolor=CARD, padding=(11, 10))
        style.map("Exit.TButton", foreground=[("disabled", FAINT)], background=[("active", "#293640")])
        style.configure("Search.TButton", font=(FONT, 9), foreground=INK,
                        background=CARD, bordercolor="#42515E", darkcolor=CARD,
                        lightcolor=CARD, padding=(11, 8))
        style.map("Search.TButton", foreground=[("disabled", FAINT)], background=[("active", "#293640")])
