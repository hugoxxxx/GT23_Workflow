"""真实 Tk 事件循环下的交互回归，使用临时照片和隐藏窗口。"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image


class DisplayTests(unittest.TestCase):
    def test_resolution_and_windows_scale(self):
        from gui.display import text_pixels
        for height, dpi, expected in ((1080, 96, 17), (1080, 120, 20),
                                      (1440, 96, 21), (1440, 144, 24),
                                      (2160, 96, 28), (2160, 144, 28), (2160, 192, 32)):
            with self.subTest(height=height, dpi=dpi):
                self.assertEqual(text_pixels(height, dpi), expected)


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

        root = ttk.Window(themename="litera")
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
        window = MainWindow(root)
        panel = window.border_panel
        from gui import palette
        for canvas in (panel.preview_canvas, window.contact_panel.sheet):
            self.assertEqual(canvas.cget("background"), palette.CANVAS)
        self.assertEqual(ttk.Style().lookup("TNotebook.Tab", "background", ("selected",)),
                         palette.ACCENT)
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
        for i, page in enumerate((panel, window.contact_panel)):
            window.notebook.select(i)
            root.update()
            pane = page.main_container
            start = max(430, min(round(root.ui_scale * 390), pane.winfo_width() // 2))
            pane.sashpos(0, start)
            root.update()
            pane.event_generate("<ButtonPress-1>", x=start+1, y=80)
            for x in range(start+10, start+151, 8):
                pane.event_generate("<B1-Motion>", x=x, y=80)
                root.update_idletasks()
                self.assertEqual(pane.sashpos(0), start)
            pane.event_generate("<ButtonRelease-1>", x=start+151, y=80)
            self.assertEqual(pane.sashpos(0), start+150)
        window.notebook.select(0)
        root.update()
        panel.tabs[2].invoke()
        self.assertEqual(panel.share.settings(), dict(export_edge=4500, quality=95,
                                                     limit_size=True, keep_exif=True))
        panel.share.edge.current(0)
        panel.share.edge.event_generate("<<ComboboxSelected>>")
        panel.share.keep.set(False)
        panel.tabs[0].invoke()
        panel.target_ratio_var.set("4:5")
        wait_for(lambda: panel.composer.axes[1])
        bar = panel.composer.bar
        self.assertEqual([bar.itemcget(item, "fill") for item in bar.find_all()
                          if bar.type(item) == "line"], [palette.RATIO_MARK])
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
        panel.on_thumbnail_click(b)
        panel.rotation_var.set(0)
        panel.target_ratio_var.set("1:1")
        panel.composer.mode_buttons[1].invoke()
        panel.settings_group.margin_fields["left"].set("0")
        panel.on_params_changed()
        wait_for(lambda: (panel.composer.geometry_data or {}).get("crop")
                 and not panel.preview_after_id and not panel._is_loading_preview)
        before = panel.composer.geometry_data["crop"]
        self.assertEqual(panel.composer.geometry_data["actual"][:2], (0, 0))
        x, y = canvas.winfo_width()//2, canvas.winfo_height()//2
        for event, dy in (("<Button-1>", 0), ("<B1-Motion>", 25), ("<ButtonRelease-1>", 25)):
            canvas.event_generate(event, x=x, y=y+dy)
        wait_for(lambda: not panel.preview_after_id and not panel._is_loading_preview)
        self.assertLess(panel.composer.geometry_data["crop"][1], before[1])
        panel.tabs[1].invoke()
        ctrl = panel.controller
        ctrl.user_settings_path = str(Path(tmp.name) / "presets.json")
        ctrl.user_presets = ctrl._load_user_presets()
        with patch("tkinter.simpledialog.askstring", side_effect=["Film 23", "G2 kit"]):
            panel.film_controls.save.invoke()
            self.assertFalse(panel.auto_detect_var.get())
            self.assertIn(("Film 23", "Film 23"), window.contact_panel.film_list)
            panel.exif_model_var.set("G2")
            panel.exif_lens_var.set("Planar")
            panel.exif_shutter_var.set("1/60")
            panel.exif_group.btn_fav.invoke()
        panel.exif_model_var.set("other")
        panel.film_combo.set("CineStill 800T")
        panel.exif_global_var.set(True)
        panel.exif_group.fav_combo.event_generate("<<ComboboxSelected>>")
        root.update()
        self.assertEqual(panel.exif_model_var.get(), "G2")
        self.assertEqual(panel.film_combo.get(), "Film 23")
        self.assertEqual(panel.target_ratio_var.get(), "1:1")
        ctrl.add_metadata_preset("old", {"model": "T2"})
        panel.on_apply_metadata_preset("old")
        self.assertEqual(panel.exif_shutter_var.get(), "1/60")
        self.assertEqual(panel.exif_model_var.get(), "T2")
        with patch("tkinter.messagebox.askyesno", return_value=True):
            panel.exif_group.btn_delete.invoke()
            panel.film_controls.remove.invoke()
        self.assertNotIn("G2 kit", ctrl.get_metadata_presets())
        self.assertNotIn(("Film 23", "Film 23"), window.contact_panel.film_list)
        self.assertFalse(errors)
