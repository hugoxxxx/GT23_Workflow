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
    def test_prepared_preview_after_resize(self):
        from gui.components.preview_image import fit_preview
        source = Image.new("RGB", (600, 400), "green")
        small = fit_preview(source, (300, 300))
        self.assertEqual(small.size, (300, 200))
        self.assertIs(fit_preview(source, (300, 220), small), small)
        resized = fit_preview(source, (300, 120), small)
        self.assertEqual(resized.size, (180, 120))
        self.assertIs(fit_preview(source, (1200, 900), small), source)

    def test_free_direction_snap(self):
        from gui.components.free_frame import drag_axis, adjust_margins
        for scale in (1, 2):
            threshold = 3*scale
            self.assertEqual(drag_axis(40*scale, 7*scale, None, threshold), "x")
            self.assertEqual(drag_axis(-7*scale, -40*scale, None, threshold), "y")
            self.assertEqual(drag_axis(40*scale, 10*scale, "x", threshold), "x")
            self.assertIsNone(drag_axis(40*scale, 25*scale, "x", threshold))
            self.assertEqual(drag_axis(10*scale, 50*scale, "x", threshold, shift=True), "x")
            self.assertIsNone(drag_axis(7*scale, 7*scale, None, threshold))
        base = (100, 200, 300, 400)
        self.assertEqual(adjust_margins(base, "move", 48, -298, 4500, 3, False),
                         (150, 150, 0, 700))
        self.assertEqual(adjust_margins(base, "nw", -99, -98, 4500, 3, False),
                         (200, 200, 400, 400))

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
        panel.settings_group.camera_logo_toggle.invoke()
        self.assertFalse(panel.controller.get_image_config(a)["camera_logo"])
        self.assertTrue(panel.use_lens_branding_var.get())
        panel.on_thumbnail_click(b)
        self.assertTrue(panel.camera_logo_var.get())
        panel.on_thumbnail_click(a)
        self.assertFalse(panel.camera_logo_var.get())
        self.check_title_drag(panel, wait_for, a, b)
        self.check_free_frame(panel, wait_for, a, b)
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
        panel.tabs[0].invoke()
        panel.settings_group.camera_logo_toggle.invoke()
        with patch("tkinter.simpledialog.askstring", return_value="Text only"):
            panel.on_save_border_preset()
        panel.settings_group.camera_logo_toggle.invoke()
        self.assertTrue(panel.camera_logo_var.get())
        ctrl.user_presets = ctrl._load_user_presets()
        panel.on_apply_border_preset("Text only")
        self.assertFalse(panel.camera_logo_var.get())
        panel.tabs[1].invoke()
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
        def click_preview(x, y, tick):
            canvas.event_generate("<Motion>", x=x, y=y)
            canvas.event_generate("<Button-1>", x=x, y=y, time=tick)
            canvas.event_generate("<ButtonRelease-1>", x=x, y=y, time=tick+20)
            root.update()

        with patch("tkinter.filedialog.askopenfilenames", side_effect=[(), (a, b)]) as choose:
            click_preview(5, 5, 9000)
            choose.assert_not_called()
            for path in list(panel.controller.state.get_paths()):
                panel.on_thumbnail_delete(path)
            root.update()
            click_preview(canvas.winfo_width()//2, canvas.winfo_height()//2, 10000)
            choose.assert_called_once()
            self.assertEqual(str(canvas.cget("cursor")), "hand2")
            self.assertIsNone(panel.current_image_path)
            click_preview(15, 15, 11000)
            self.assertEqual(choose.call_count, 2)
            self.assertEqual(list(panel.controller.state.get_paths()), [a, b])
            wait_for(lambda: panel._current_preview_pil is not None)
            self.assertNotEqual(str(canvas.cget("cursor")), "hand2")
            self.assertFalse(errors)

    def check_title_drag(self, panel, wait_for, a, b):
        titles = panel.composer.titles
        canvas = panel.preview_canvas
        panel.exif_make_var.set("CONTAX")
        panel.exif_model_var.set("G2")
        panel.exif_lens_var.set("Planar 45mm F2")
        panel.on_params_changed()

        def ready():
            wait_for(lambda: len(titles.layers) == 2 and not panel.preview_after_id
                     and not panel._is_loading_preview and canvas.bbox("photo"))
            titles.transform()

        def center(key):
            l, t, r, bottom = titles.rects[key]
            return round((l+r)/2), round((t+bottom)/2)

        ready()
        margins = panel.composer.geometry_data["actual"]
        for tick, key, dx in ((10000, "main", -45), (11000, "sub", 45)):
            x, y = center(key)
            canvas.event_generate("<Button-1>", x=x, y=y, time=tick)
            self.assertEqual(titles.active, key)
            canvas.event_generate("<B1-Motion>", x=x+dx, y=y+2)
            self.assertFalse(panel.preview_after_id)
            canvas.event_generate("<ButtonRelease-1>", x=x+dx, y=y+2, time=tick+100)
            ready()
            self.assertAlmostEqual(center(key)[0], x+dx, delta=2)
            self.assertEqual(panel.title_offsets[key][1], 0)
            self.assertEqual(margins, panel.composer.geometry_data["actual"])
        saved = dict(panel.title_offsets)
        panel.on_thumbnail_click(b)
        self.assertFalse(panel.title_offsets)
        panel.on_thumbnail_click(a)
        ready()
        self.assertEqual(saved, panel.title_offsets)
        x, y = center("main")
        canvas.event_generate("<Button-1>", x=x, y=y, time=12000)
        canvas.event_generate("<B1-Motion>", x=x, y=y-30)
        titles.cancel()
        self.assertEqual(saved, panel.title_offsets)
        self.assertFalse(canvas.find_withtag("title_layer"))
        for tick in (13000, 13100):
            canvas.event_generate("<Button-1>", x=x, y=y, time=tick)
            canvas.event_generate("<ButtonRelease-1>", x=x, y=y, time=tick+10)
        ready()
        self.assertEqual(panel.title_offsets, {"sub": saved["sub"]})
        panel.reset_titles.invoke()
        ready()
        self.assertFalse(panel.title_offsets)

    def check_free_frame(self, panel, wait_for, a, b):
        canvas, composer = panel.preview_canvas, panel.composer

        def ready():
            wait_for(lambda: composer.free.enabled and not panel.preview_after_id
                     and not panel._is_loading_preview and canvas.bbox("photo"))
            return composer.geometry_data

        times = iter(range(1000, 7000, 1000))

        def drag(x, y, dx, dy, handle, cancel=False):
            tick = next(times)
            canvas.event_generate("<Motion>", x=x, y=y)
            if handle != "move":
                self.assertTrue(canvas.find_withtag("handles"))
            canvas.event_generate("<Button-1>", x=x, y=y, time=tick)
            self.assertEqual(composer.free.handle, handle)
            with patch.object(panel, "on_params_changed", wraps=panel.on_params_changed) as redraw:
                canvas.event_generate("<B1-Motion>", x=x+dx, y=y+dy)
                self.assertEqual(redraw.call_count, 0)
                self.assertTrue(canvas.find_withtag("alignment"))
                values = tuple(int(v.get()) for v in panel.settings_group.margin_fields.values())
                self.assertEqual(values, composer.free.values)
                if cancel:
                    composer.free.cancel()
                canvas.event_generate("<ButtonRelease-1>", x=x+dx, y=y+dy, time=tick+300)
                self.assertFalse(canvas.find_withtag("alignment"))
                self.assertEqual(redraw.call_count, 0 if cancel else 1)
            return ready()

        start = ready()
        self.assertEqual(start["edge"], 2048)
        l, t, r, bot = canvas.bbox("photo")
        resized = drag(l, t, -16, -14, "nw")
        self.assertGreater(resized["actual"][0], start["actual"][0])
        self.assertEqual(resized["actual"][0], resized["actual"][1])
        self.assertGreater(resized["actual"][2], start["actual"][2])
        l, t, r, bot = canvas.bbox("photo")
        x, y = (l+r)//2, (t+bot)//2
        # Deliberate cross-axis drift above the ordinary movement threshold.
        vertical = drag(x, y, 7, 38, "move")
        self.assertEqual(vertical["actual"][:2], resized["actual"][:2])
        self.assertTrue(panel.sync_lr_var.get())
        horizontal = drag(x, y, 38, -7, "move")
        self.assertEqual(horizontal["actual"][2:], vertical["actual"][2:])
        moved = drag(x, y, -10, -12, "move")
        self.assertFalse(panel.sync_lr_var.get())
        self.assertEqual(moved["output"], resized["output"])
        self.assertLess(moved["actual"][0], horizontal["actual"][0])
        self.assertLess(moved["actual"][2], horizontal["actual"][2])
        self.assertEqual(drag(r, y, -100, 0, "e", cancel=True)["actual"], moved["actual"])
        zero = drag(r, y, -500, 0, "e")
        self.assertEqual(zero["actual"][1], 0)
        self.assertEqual(zero["actual"][0], moved["actual"][0])
        panel.on_thumbnail_click(b)
        panel.on_thumbnail_click(a)
        self.assertEqual(ready()["actual"], zero["actual"])
        out = Path("free")
        out.mkdir()
        cfg = dict(panel.controller.get_image_config(a), export_edge=2048)
        name, _ = panel.controller._render(a, cfg, out, panel.film_list, 0, 1, (0, 1))
        with Image.open(out / name) as result:
            self.assertEqual(result.size, zero["output"])
            self.assertGreater(result.getpixel((result.width-1, result.height//2))[2], 200)
            self.assertLess(result.getpixel((result.width-1, result.height//2))[0], 50)
        for tick in (7000, 7150):
            canvas.event_generate("<Button-1>", x=x, y=y, time=tick)
            canvas.event_generate("<ButtonRelease-1>", x=x, y=y, time=tick+20)
        l, r, t, bot = ready()["actual"]
        self.assertLessEqual(abs(l-r), 1)
        self.assertLessEqual(abs(t-bot), 1)
