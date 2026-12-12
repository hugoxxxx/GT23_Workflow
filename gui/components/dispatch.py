"""让后台任务只交付数据，所有 Tk 操作都留在主线程。"""
from queue import SimpleQueue
import sys


class Dispatcher:
    def __init__(self, widget):
        self.widget = widget
        self.queue = SimpleQueue()
        self.running = True
        widget.bind("<Destroy>", self.close, add="+")
        self.timer = widget.after(32, self.poll)

    def close(self, event):
        if event.widget == self.widget:
            self.running = False
            self.widget.after_cancel(self.timer)

    def post(self, callback, *args):
        if self.running:
            self.queue.put((callback, args))

    def poll(self):
        for _ in range(32):
            if not self.running or self.queue.empty():
                break
            callback, args = self.queue.get()
            try:
                callback(*args)
            except Exception:
                self.widget._root().report_callback_exception(*sys.exc_info())
        if self.running:
            self.timer = self.widget.after(32, self.poll)
