"""A visible, keyboard-operable speaker participation checkbox."""
import tkinter as tk


class SelectionToggle(tk.Canvas):
    def __init__(self, parent, *, variable, command, width=26, height=28,
                 background="#171D24"):
        super().__init__(parent, width=width, height=height, background=background,
                         highlightthickness=0, borderwidth=0, takefocus=True,
                         cursor="hand2")
        self.variable, self.command = variable, command
        self.disabled = False
        self._trace = variable.trace_add("write", self._draw)
        self.bind("<Configure>", self._draw)
        self.bind("<FocusIn>", self._draw)
        self.bind("<FocusOut>", self._draw)
        self.bind("<Button-1>", self._toggle)
        self.bind("<KeyPress-space>", self._toggle)
        self.bind("<KeyPress-Return>", self._toggle)
        self.bind("<Destroy>", self._destroy)

    def _selected(self):
        try:
            return bool(self.variable.get())
        except (ValueError, tk.TclError):
            return False

    def state(self, states=None):
        if states is None:
            return tuple(flag for flag, active in (
                ("disabled", self.disabled), ("selected", self._selected()),
                ("focus", self.focus_get() is self)) if active)
        previous = self.disabled
        for flag in states:
            if flag in ("disabled", "!disabled"):
                self.disabled = flag == "disabled"
        self.configure(cursor="arrow" if self.disabled else "hand2",
                       takefocus=not self.disabled)
        self._draw()
        return (("disabled",) if previous else ("!disabled",)) if previous != self.disabled else ()

    def set_surface(self, background):
        self.configure(background=background)
        self._draw()

    def _draw(self, *_):
        if not self.winfo_exists():
            return
        self.delete("all")
        x = self.winfo_width() / 2
        y = self.winfo_height() / 2
        selected = self._selected()
        fill = ("#3E6757" if self.disabled else "#5BE2A8") if selected else ""
        outline = fill if selected else ("#46515C" if self.disabled else "#71808E")
        self.create_rectangle(x - 8, y - 8, x + 8, y + 8,
                              fill=fill, outline=outline, width=1.5)
        if selected:
            self.create_line(x - 4.5, y, x - 1, y + 3.5, x + 5, y - 4,
                             fill="#B6CCC0" if self.disabled else "#092B20",
                             width=2.25, capstyle=tk.ROUND, joinstyle=tk.ROUND)
        if not self.disabled and self.focus_get() is self:
            self.create_rectangle(x - 11, y - 11, x + 11, y + 11,
                                  outline="#5BE2A8", width=1)

    def _toggle(self, _event=None):
        if not self.disabled:
            self.focus_set()
            self.variable.set(not self._selected())
            if self.command is not None:
                self.command()
        return "break"

    def _destroy(self, event):
        if event.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except tk.TclError:
                pass
