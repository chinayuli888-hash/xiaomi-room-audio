"""A keyboard-operable volume slider with a generous, scroll-safe hit area."""
import math
import tkinter as tk


class VolumeSlider(tk.Canvas):
    """Keep the shared DoubleVar and ttk-style disabled state used by the panel."""
    def __init__(self, parent, *, variable, command, width=148, height=36,
                 background="#171D24", accent="#62E5AC",
                 track_background="#34414B", disabled_color="#52616D",
                 focus_color="#A7F3D0", thumb_color="#E2EEE8"):
        super().__init__(parent, width=width, height=height, background=background,
                         highlightthickness=0, borderwidth=0, takefocus=True,
                         cursor="hand2")
        self.variable, self.command = variable, command
        self.accent = accent
        self.track_background, self.disabled_color = track_background, disabled_color
        self.focus_color, self.thumb_color = focus_color, thumb_color
        self.disabled = False
        self._hovered = self._dragging = False
        self._drag_offset = 0.0
        self._trace = variable.trace_add("write", self._draw)
        self.bind("<Configure>", self._draw)
        self.bind("<FocusIn>", self._draw)
        self.bind("<FocusOut>", self._draw)
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<KeyPress>", self._key)
        self.bind("<Destroy>", self._destroy)

    def state(self, states=None):
        if states is None:
            return ("disabled",) if self.disabled else ()
        previous = self.disabled
        for flag in states:
            if flag in ("disabled", "!disabled"):
                self.disabled = flag == "disabled"
        if self.disabled:
            self._dragging = False
            self._drag_offset = 0.0
        self.configure(cursor="arrow" if self.disabled else "hand2",
                       takefocus=not self.disabled)
        self._draw()
        return (("disabled",) if previous else ("!disabled",)) if previous != self.disabled else ()

    def get(self):
        try:
            value = float(self.variable.get())
        except (ValueError, tk.TclError):
            return 0.0
        return min(100.0, max(0.0, value)) if math.isfinite(value) else 0.0

    def _track(self):
        # Leave room for the full focus ring even at 0% and 100%.
        margin = min(14, max(0, (self.winfo_width() - 2) / 2))
        return margin, max(margin + 1, self.winfo_width() - margin)

    def _draw(self, *_):
        if not self.winfo_exists():
            return
        self.delete("all")
        left, right = self._track()
        y = self.winfo_height() / 2
        x = left + (right - left) * self.get() / 100
        color = self.disabled_color if self.disabled else self.accent
        self.create_line(left, y, right, y, fill=self.track_background, width=5, capstyle=tk.ROUND)
        if x > left:
            self.create_line(left, y, x, y, fill=color, width=5, capstyle=tk.ROUND)
        if not self.disabled and self.focus_get() is self:
            self.create_oval(x - 12, y - 12, x + 12, y + 12,
                             outline=self.focus_color, width=2)
        elif not self.disabled and self._hovered:
            self.create_oval(x - 11, y - 11, x + 11, y + 11,
                             outline=self.track_background, width=2)
        thumb = (self.disabled_color if self.disabled else
                 "#FFFFFF" if self._dragging else self.thumb_color)
        self.create_oval(x - 8, y - 8, x + 8, y + 8, fill=thumb,
                         outline=self.track_background if self.disabled else self.accent, width=2)

    def _set_from_user(self, amount):
        if self.disabled:
            return
        amount = round(min(100.0, max(0.0, amount)))
        if amount != self.get():
            self.variable.set(amount)
            self.command(str(amount))

    def _press(self, event):
        if not self.disabled:
            self.focus_set()
            left, right = self._track()
            thumb = left + (right - left) * self.get() / 100
            self._dragging = True
            # Grabbing anywhere around the thumb must not jump the volume.
            self._drag_offset = event.x - thumb if abs(event.x - thumb) <= 12 else 0.0
            self._drag(event)
            self._draw()
        return "break"

    def _drag(self, event):
        if self.disabled:
            return "break"
        left, right = self._track()
        self._set_from_user(100 * (event.x - self._drag_offset - left) / (right - left))
        return "break"

    def _release(self, event):
        self._dragging = False
        self._drag_offset = 0.0
        self._draw()
        return "break"

    def _enter(self, event):
        self._hovered = True
        self._draw()

    def _leave(self, event):
        self._hovered = False
        self._draw()

    def _key(self, event):
        if self.disabled:
            return None
        steps = {"Left": -1, "Down": -1, "Right": 1, "Up": 1,
                 "Prior": 10, "Next": -10}
        if event.keysym in steps:
            self._set_from_user(self.get() + steps[event.keysym])
        elif event.keysym == "Home":
            self._set_from_user(0)
        elif event.keysym == "End":
            self._set_from_user(100)
        else:
            return None
        return "break"

    def _destroy(self, event):
        if event.widget is self:
            self.variable.trace_remove("write", self._trace)
