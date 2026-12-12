"""真实 Tk 事件循环下的交互回归，使用临时照片和隐藏窗口。"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image


@unittest.skipUnless(sys.platform == "win32" or os.environ.get("DISPLAY"), "需要图形环境")
class GuiTests(unittest.TestCase):
    def test_drag_switch_and_batch(self):
        import ttkbootstrap as ttk
        from gui.main_window import MainWindow
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        Path("photos_in").mkdir()
        for name, size in (("a", (900,600)), ("b", (600,900))):
            Image.new("RGB", size, "blue").save(f"photos_in/{name}.jpg")

        root = ttk.Window(themename="darkly")
        root.withdraw()
        root.attributes("-alpha", 0)
        root.geometry("1366x700")
        self.addCleanup(root.destroy)
        errors = []
        root.report_callback_exception = lambda kind, error, stack: errors.append(error)
        for name in ("askyesno", "showwarning", "showerror", "showinfo"):
            mock = patch("tkinter.messagebox." + name, return_value=False)
            mock.start()
            self.addCleanup(mock.stop)
        panel = MainWindow(root).border_panel
        root.deiconify()

        def wait_for(predicate):
            deadline = time.monotonic() + 20
            while not predicate():
                root.update()
                if errors:
                    raise errors[0]
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.01)

        a, b = panel.controller.state.get_paths()
        panel.tabs[2].invoke()
        self.assertEqual(panel.share.settings(), dict(export_edge=4500, quality=95,
                                                     limit_size=True, keep_exif=True))
        panel.share.edge.current(0)
        panel.share.edge.event_generate("<<ComboboxSelected>>")
        panel.share.keep.set(False)
        panel.tabs[0].invoke()
        panel.target_ratio_var.set("4:5")
        wait_for(lambda: panel.composer.axes[1])
        self.assertTrue(panel.thumb_strip.winfo_ismapped())
        self.assertFalse(panel.composer.axes[0])
        canvas = panel.preview_canvas
        x, y = canvas.winfo_width()//2, canvas.winfo_height()//2
        for event, dy in (("<Button-1>",0), ("<B1-Motion>",25), ("<ButtonRelease-1>",25)):
            canvas.event_generate(event, x=x, y=y+dy)
        self.assertGreater(panel.v_offset_var.get(), 0)
        wait_for(lambda: not panel.preview_after_id and not panel._is_loading_preview)
        scale = panel.composer.controls[1][1]
        scale.event_generate("<ButtonPress-1>", x=scale.winfo_width()//2, y=10)
        scale.set(-63)
        scale.event_generate("<ButtonRelease-1>", x=40, y=10)
        first_margin = panel.bottom_px_var.get()
        panel.on_thumbnail_click(b)
        panel.rotate_right()
        panel.bottom_px_var.set("888")
        panel.on_thumbnail_click(a)
        self.assertEqual(panel.v_offset_var.get(), -63)
        self.assertEqual(panel.bottom_px_var.get(), first_margin)
        panel.output_folder_var.set("finished")
        panel.start_processing()
        wait_for(lambda: not panel.controller.is_processing() and not panel.progress.winfo_manager())
        self.assertEqual(panel.controller.get_image_config(b)["rotation"], 90)
        self.assertEqual(panel.controller.get_image_config(b)["bottom_px"], 888)
        self.assertEqual(len(list(Path("finished").glob("*.jpg"))), 2)
        with Image.open("finished/GT_a.jpg") as result:
            self.assertEqual(result.width * 5, result.height * 4)
            self.assertLess(result.width, 3000)
            self.assertFalse(result.getexif())
        with Image.open("finished/GT_b.jpg") as second:
            self.assertLess(second.width, 3000)
            self.assertFalse(second.getexif())
        self.assertFalse(errors)
