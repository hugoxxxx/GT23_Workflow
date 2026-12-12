"""拖动时仅移动定位线，松手时一次性重排面板。"""
from gui import palette
from gui.display import px
import tkinter as tk
import ttkbootstrap as ttk


class SplitView(ttk.Panedwindow):
    def __init__(self, parent):
        super().__init__(parent, orient=tk.HORIZONTAL)
        self.guide = tk.Frame(self, width=px(self, 3), cursor="sb_h_double_arrow")
        self.guide.configure(background=palette.ACCENT)
        self.anchor = None
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Unmap>", self._cancel)
        self.bind("<Escape>", self._cancel)

    def _press(self, event):
        if str(self.identify(event.x, event.y)) != "0":
            return
        self.focus_set()
        self.anchor = event.x - self.sashpos(0)
        self.guide.lift()
        return self._motion(event)

    def _position(self, x):
        width = self.winfo_width()
        return max(min(px(self, 390), width // 2), min(x - self.anchor, width - min(px(self, 300), width // 3)))

    def _motion(self, event):
        if self.anchor is not None:
            self.guide.place(x=self._position(event.x), y=0, relheight=1)
            return "break"

    def _release(self, event):
        if self.anchor is not None:
            self.sashpos(0, self._position(event.x))
            self._cancel()
            return "break"

    def _cancel(self, event=None):
        self.anchor = None
        self.guide.place_forget()


class ResizeTimer:
    def __init__(self, widget, redraw):
        self.widget = widget
        self.redraw = redraw
        self.timer = None
        widget.bind("<Destroy>", self.cancel, add="+")

    def cancel(self, event=None):
        if self.timer:
            self.widget.after_cancel(self.timer)
            self.timer = None

    def schedule(self, event=None):
        self.cancel()
        self.timer = self.widget.after(65, self._finish)

    def _finish(self):
        self.timer = None
        self.redraw()
