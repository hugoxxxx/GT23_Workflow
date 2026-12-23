import os
import tempfile
import unittest
from concurrent.futures import CancelledError, ThreadPoolExecutor
from threading import Event
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from apps.contact_preview import ContactPreview
from apps.contact_sheet import ContactSheetPro
from gui.panels.contact_panel import ContactPanel
from core.io.saver import save_jpeg
from gui.controllers.border_controller import BorderController


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "测试"
        self.src.mkdir()
        self.output = self.root / "out"
        self.results = []
        self.ctrl = BorderController(complete_callback=self.results.append)
        self.addCleanup(self.ctrl.preview_pool.shutdown)

    def add(self, name, orientation=1, size=(90, 60)):
        ex = Image.Exif()
        ex[274] = orientation
        path = self.src / name
        Image.new("RGB", size, "blue").save(path, exif=ex)
        self.ctrl.add_to_batch([str(path)])
        return str(path)

    def test_film_choices_and_exif_aliases(self):
        meta = self.ctrl.metadata_handler
        choices = dict(self.ctrl.load_film_library())
        for alias, expected in (("红凤凰", "HARMAN Phoenix 200"), ("蓝凤凰", "HARMAN Phoenix II 200"),
                                ("Phoenix II", "HARMAN Phoenix II 200"),
                                ("CineStill800T", "CineStill 800T"), ("400Dynamic", "CineStill 400D"),
                                ("CineStill 50D", "CineStill 50D"), ("CineStill BwXX", "CineStill BwXX")):
            self.assertIn(expected, choices.values())
            self.assertEqual(meta.match_film(alias), expected)
        self.assertEqual(meta.match_film("VISION3 50D"), "Vision3 50D")
        self.assertEqual(choices["HARMAN Phoenix II 200 · 蓝凤凰"], "HARMAN Phoenix II 200")

    def test_preset_save_error_keeps_existing_file(self):
        c = self.ctrl
        path = self.root / "presets.json"
        c.user_settings_path = str(path)
        c.user_presets = c._load_user_presets()
        c.save_film("A")
        original = path.read_bytes()
        with patch("os.replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                c.save_film("B")
        self.assertEqual(original, path.read_bytes())
        self.assertNotIn("B", c.user_presets["films"])
        path.write_bytes(b"{")
        c.user_presets = c._load_user_presets()
        with self.assertRaises(OSError):
            c.save_film("C")
        self.assertEqual(path.read_bytes(), b"{")

    def test_broken_exif_fields_are_isolated(self):
        from types import SimpleNamespace

        path = self.add("exif.jpg")
        tags = {"EXIF FNumber": SimpleNamespace(values=[]),
                "EXIF FocalLength": SimpleNamespace(values=["1/0"]),
                "EXIF ISOSpeedRatings": SimpleNamespace(values=[200])}
        with patch("core.metadata.exifread.process_file", return_value=tags):
            data = self.ctrl.metadata_handler.get_data(path)
        self.assertEqual(data["ISO"], "200")
        self.assertIsNone(data["FNumber"])

    def test_concurrent_presets_and_stale_delete(self):
        first = self.ctrl
        second = BorderController()
        self.addCleanup(second.preview_pool.shutdown)
        for ctrl in (first, second):
            ctrl.user_settings_path = str(self.root / "shared.json")
            ctrl.user_presets = ctrl._load_user_presets()
        with ThreadPoolExecutor(max_workers=2) as workers:
            futures = [workers.submit(c.save_film, name)
                       for c, name in ((first, "Film A"), (second, "Film B"))]
            for future in futures:
                future.result()
        self.assertEqual(set(first._load_user_presets()["films"]), {"Film A", "Film B"})
        first.save_border_preset("p", {"left_px": 0})
        second.user_presets = second._load_user_presets()
        first.save_border_preset("p", {"left_px": 20})
        with self.assertRaises(OSError):
            second.delete_border_preset("p")
        self.assertEqual(first._load_user_presets()["border"]["p"]["left_px"], 20)

    def test_invalid_nested_preset(self):
        ctrl = self.ctrl
        path = self.add("title.jpg")
        ctrl.user_settings_path = str(self.root / "presets.json")
        ctrl.user_presets = ctrl._load_user_presets()
        raw = dict(title_offsets={"main": [1], "sub": [0.1, 0]}, left_px="nan",
                   right_px=0, camera_logo={}, exif=None)
        ctrl.save_border_preset("bad", raw)
        self.assertEqual(ctrl.load_border_preset("bad"),
                         {"title_offsets": {"sub": (0.1, 0)}, "right_px": 0})
        for broken in (None, {"main": [1]}, {"sub": ["x", 0]}, {"main": [float("inf"), 0]}):
            cfg = {"title_offsets": broken, "exif": {"Make": "Contax", "Model": "G2"}}
            preview, _ = ctrl._render(path, cfg, None, [], 0, 1, (0, 1))
            preview.close()
        ctrl.add_metadata_preset("bad", {"exif": {"Shutter": "1/0"}})
        self.assertIsNone(ctrl.load_metadata_preset("bad"))

    def test_sheet_bad_header_and_truncated_pixels(self):
        (self.src / "00.jpg").write_bytes(b"bad")
        sheet = ContactSheetPro()
        args = dict(input_dir=self.src, output_dir=self.output, format="6x6", emulsion_number="123")
        result = sheet.generate(**args)
        self.assertFalse(result["partial"])
        self.assertFalse(result["success"])
        self.assertEqual(result["output_paths"], [])
        broken = Path(self.add("01.jpg", size=(512, 512)))
        broken.write_bytes(broken.read_bytes()[:-500])
        self.add("02.jpg")
        self.assertEqual(sheet.meta.detect_batch_layout(sorted(self.src.iterdir())), "6x6")
        result = sheet.generate(**args)
        self.assertTrue(result["partial"], result)
        self.assertFalse(result["success"])
        self.assertEqual(result["frames_count"], 1)
        self.assertTrue(Path(result["output_path"]).is_file())
        self.assertIn("00.jpg", result["message"])
        self.assertIn("01.jpg", result["message"])

    def test_sheet_later_save_failure(self):
        for i in range(13):
            self.add(f"{i:02}.jpg", size=(64, 64))

        def fail_second(canvas, dest):
            if dest.endswith("002.jpg"):
                raise PermissionError("second page")
            return save_jpeg(canvas, dest)

        with patch("apps.contact_sheet.save_jpeg", side_effect=fail_second):
            result = ContactSheetPro().generate(self.src, self.output, format="6x6", emulsion_number="123")
        self.assertTrue(result["partial"], result)
        self.assertEqual(result["frames_count"], 12)
        self.assertEqual(result["output_paths"], [result["output_path"]])
        self.assertTrue(Path(result["output_path"]).is_file())
        self.assertIn("second page", result["message"])

    def test_camera_title_text(self):
        from core.branding.lens_parser import LensParser
        for make, model, expected in (("Canon", "EOS R5", "CANON EOS R5"),
                                      ("Canon", "Canon EOS R5", "CANON EOS R5"),
                                      ("Contax", "G2", "CONTAX G2"),
                                      ("Nikon", "", "NIKON")):
            data = {"Make": make, "Model": model}
            self.assertEqual(LensParser.format_display_strings(data)[0], expected)
            self.assertEqual(LensParser.format_display_strings(dict(data, show_model=0))[0],
                             make.upper())

    def test_title_offset_preview_and_export(self):
        from core.branding.logo_finder import LogoFinder
        path = self.add("titles.jpg", size=(900, 600))
        logo = self.root / "badge.png"
        Image.new("RGBA", (140, 40), "black").save(logo)
        self.output.mkdir()
        cfg = dict(export_edge=2048, exif=dict(Make="Contax", Model="G2", Lens="Planar"),
                   title_offsets={"main": [-0.2, 0], "sub": [0.2, 0]})
        with patch.object(LogoFinder, "find_logo_path", return_value=str(logo)):
            preview, info = self.ctrl._render(path, cfg, None, [], 0, 1, (0, 1))
            filename, _ = self.ctrl._render(path, cfg, self.output, [], 0, 1, (0, 1))
        g = info["geometry"]
        with Image.open(self.output / filename) as result:
            self.assertEqual(result.size, g["output"])
            scale = result.width / preview.width
            for key, side in (("main", -1), ("sub", 1)):
                layer = g["titles"][key]
                x, y = layer["xy"]
                self.assertGreater((x-layer["origin"][0])*side, 0)
                w, h = layer["image"].size
                def darkest(at):
                    return result.crop(tuple(round(v*scale) for v in (at, y, at+w, y+h))).convert("L").getextrema()[0]
                self.assertLess(darkest(x), 180)
                self.assertGreater(darkest(layer["origin"][0]), 210)
        _, pure = self.ctrl._render(path, dict(cfg, mode="pure"), None, [], 0, 1, (0, 1))
        self.assertNotIn("titles", pure["geometry"])

    def test_camera_logo_switch(self):
        from core.branding.logo_finder import LogoFinder
        path = self.add("camera.jpg")
        logo = self.root / "logo.png"
        Image.new("RGBA", (160, 40), "black").save(logo)
        self.output.mkdir()
        cfg = dict(export_edge=2048, exif={"Make": "Contax", "Model": "G2"})
        def render(dest=None):
            return self.ctrl._render(path, cfg, dest, [], 0, 1, (0, 1))[0]

        with patch.object(LogoFinder, "find_logo_path", return_value=str(logo)) as find:
            icon = render()
            icon_path = render(self.output)
            self.assertEqual(find.call_count, 2)
            find.reset_mock()
            cfg["camera_logo"] = False
            text = render()
            text_path = render(self.output)
            find.assert_not_called()
            self.assertNotEqual(icon.tobytes(), text.tobytes())
            cfg["camera_logo"] = True
            find.return_value = None
            self.assertEqual(render().tobytes(), text.tobytes())
        with Image.open(self.output / icon_path) as first, Image.open(self.output / text_path) as second:
            self.assertEqual(first.size, second.size)
            self.assertNotEqual(first.tobytes(), second.tobytes())
            self.assertEqual(second.getexif()[272], "G2")

    def test_preset_reload_and_export(self):
        c = self.ctrl
        c.user_settings_path = str(self.root / "user_presets.json")
        c.user_presets = c._load_user_presets()
        c.save_film("My Film 250")
        with self.assertRaises(ValueError):
            c.save_film("my film 250")
        c.add_metadata_preset("legacy", dict(make="Contax", model="T2", lens="Sonnar"))
        cfg = dict(mode="film", auto_detect=False, film_combo="My Film 250",
                   exif=dict(Make="Contax", Model="G2", Lens="Planar", Shutter="1/125",
                             Aperture="2.8", ISO="250", show_lens=0))
        c.save_metadata_preset("test", dict(cfg, rotation=90, left_px=156))
        c.user_presets = c._load_user_presets()
        self.assertIn(("My Film 250", "My Film 250"), c.load_film_library())
        self.assertEqual(c.load_metadata_preset("legacy")["exif"]["Lens"], "Sonnar")
        restored = c.load_metadata_preset("test")
        self.assertEqual(restored, cfg)
        with self.assertRaises(ValueError):
            c.save_metadata_preset("test", {"exif": {"Shutter": "1/0"}})
        self.output.mkdir()
        path = self.add("preset.jpg")
        name, _ = c._render(path, dict(restored, export_edge=2048), self.output, c.load_film_library(), 0, 1, (0, 1))
        with Image.open(self.output / name) as photo:
            self.assertEqual(photo.getexif()[272], "G2")
            tags = photo.getexif().get_ifd(34665)
            self.assertEqual(tags[42036], "Planar")
            self.assertEqual(tags[34855], 250)
        c.delete_film("My Film 250")
        c.delete_metadata_preset("test")
        c.user_presets = c._load_user_presets()
        self.assertNotIn("My Film 250", dict(c.load_film_library()))
        self.assertIsNone(c.load_metadata_preset("test"))

    def test_individual_settings_and_bad_image(self):
        a = self.add("a.jpg")
        bad = self.add("bad.jpg")
        b = self.add("c.jpg")
        Path(bad).write_bytes(b"invalid")
        self.ctrl.update_image_config(a, dict(rotation=90, bottom_px=888, auto_detect=True,
                                              film_combo="-- Select Film --"))
        self.ctrl.update_image_config(b, dict(rotation=0, bottom_px=675, auto_detect=False, film_combo="Film"))
        with patch.object(self.ctrl.renderer, "process_image", return_value=("ok.jpg", {})) as render:
            self.ctrl.start_batch_processing_from_dict(self.output, {"rotation": 180}, [("Film", "P400")])
            self.ctrl._worker_thread.join(10)
        first, last = render.call_args_list
        self.assertEqual([first.kwargs["manual_rotation"], last.kwargs["manual_rotation"]], [90, 0])
        self.assertEqual(first.args[1]["layout"]["bottom"], 888/4500)
        self.assertEqual(first.args[1]["Film"], "")
        self.assertEqual(last.args[1]["Film"], "P400")
        self.assertFalse(self.results[0]["success"])
        self.assertEqual(self.results[0]["processed"], 2)
        self.assertEqual(len(self.results[0]["errors"]), 1)

    def test_failure_and_cancel(self):
        self.add("a.jpg")
        self.add("b.jpg")
        with patch.object(self.ctrl.renderer, "process_image", side_effect=OSError("full")):
            self.ctrl.run_batch(self.output, {}, [])
        self.assertEqual(self.results[-1]["processed"], 0)
        self.assertFalse(self.results[-1]["success"])
        self.ctrl.request_stop()
        self.ctrl.run_batch(self.output, {}, [])
        self.assertTrue(self.results[-1]["cancelled"])

    def test_collision(self):
        path = str(self.root / "same.jpg")
        first = save_jpeg(Image.new("RGB", (20, 20)), path)
        old = Path(path).read_bytes()
        second = save_jpeg(Image.new("RGB", (20, 20), "red"), path)
        self.assertNotEqual(first[0], second[0])
        self.assertEqual(Path(path).read_bytes(), old)

    def test_orientation_and_metadata(self):
        path = self.add("a.jpg", 6)
        self.assertLess(self.ctrl.read_aspect(path), 1)
        self.ctrl.run_batch(self.output, dict(theme="dark", exif={"Model": "TestCam"}), [])
        self.assertTrue(self.results[0]["success"], self.results)
        with Image.open(self.output / "GT_a.jpg") as image:
            self.assertGreater(image.height, image.width)
            self.assertEqual(image.getexif()[274], 1)
            self.assertEqual(image.getexif()[272], "TestCam")

    def test_135_long_roll_single_sheet(self):
        sheet = ContactSheetPro()
        renderer = sheet.renderers["135"]
        for count in (36, 37, 40, 41, 42, 43, 46, 47, 72):
            with self.subTest(count=count):
                for i in range(len(list(self.src.glob("*.jpg"))), count):
                    Image.new("RGB", (90, 60), (20 + i * 3, 80, 160)).save(self.src / f"{i:03}.jpg")
                result = sheet.generate(self.src, self.output, emulsion_number="",
                                        show_date=False, show_exif=False)
                self.assertTrue(result["success"], result)
                self.assertEqual(result["frames_count"], count)
                self.assertEqual(len(result["output_paths"]), 1)
                with Image.open(result["output_path"]) as image:
                    self.assertEqual(image.info.get("dpi"), (600, 600))
                    self.assertEqual(image.getpixel((0, 0)), (235, 235, 235))
                    if count == 36:
                        self.assertEqual(image.size, (4800, 6000))
                        # Original 6 x 6 sheet, last photo at bottom right.
                        self.assertAlmostEqual(image.getpixel((4250, 4800))[0], 125, delta=6)
                        continue
                    layout = renderer.long_roll_layout(count, sheet.meta.get_contact_layout("135"))
                    cols, rows, pitch = layout.cols, layout.rows, layout.pitch
                    left, top, gap = layout.left, layout.top, layout.gap
                    self.assertEqual(image.size, (layout.width, layout.height))
                    if count <= 46:
                        self.assertEqual(image.size, (6000, 4800))
                        self.assertEqual(cols, 7 if count <= 40 else 8)
                    h = int(35 * (pitch / 38))
                    self.assertEqual(rows, (count + cols - 1) // cols)
                    for i in range(count):
                        row, col = divmod(i, cols)
                        x = left + col * pitch + pitch // 2
                        y = top + row * (h + gap) + h // 2
                        self.assertAlmostEqual(image.getpixel((x, y))[0], 20 + 3 * i, delta=6)
                    last = (count - 1) % cols + 1
                    start = left + last * pitch
                    base = top + (rows - 1) * (h + gap)
                    self.assertLess(image.getpixel((start + pitch // 2, base + h // 2))[0], 20)
                    tail = start + pitch + pitch * 3 // 4
                    self.assertLess(image.getpixel((tail, base + h // 4))[0], 20)
                    self.assertGreater(image.getpixel((tail, base + h * 3 // 4))[0], 220)
                    self.assertGreater(image.getpixel((start + 2 * pitch + 20, base + h // 4))[0], 220)

    def test_135_layout_bounds(self):
        sheet = ContactSheetPro()
        cfg = sheet.meta.get_contact_layout("135")
        for count in range(37, 301):
            with self.subTest(count=count):
                layout = sheet.renderers["135"].long_roll_layout(count, cfg)
                last = count - (layout.rows - 1) * layout.cols
                self.assertGreater(last, 0)
                self.assertLessEqual(last + 2, layout.cols)
                self.assertEqual(sorted((layout.width, layout.height)), [4800, 6000])
                self.assertGreaterEqual(min(layout.left, layout.top), 150)
                h = int(35 * (layout.pitch / 38))
                bottom = layout.top + layout.rows * h + (layout.rows - 1) * layout.gap
                self.assertLessEqual(bottom, layout.height - 150)
                self.assertLessEqual(layout.left + layout.cols * layout.pitch, layout.width - 150)

    def test_135_reflow_after_decode_failure(self):
        broken = Path(self.add("00.jpg", size=(768, 512)))
        broken.write_bytes(broken.read_bytes()[:-500])
        for i in range(1, 37):
            self.add(f"{i:02}.jpg")
        result = ContactSheetPro().generate(self.src, self.output, format="135", emulsion_number="")
        self.assertTrue(result["partial"], result)
        self.assertEqual(result["frames_count"], 36)
        with Image.open(result["output_path"]) as image:
            self.assertEqual(image.size, (4800, 6000))
            self.assertEqual(image.info.get("dpi"), (600, 600))

    def preview_sheet(self, fmt, page=0, **kwargs):
        contact = ContactSheetPro(preview=ContactPreview(page, Event()))
        result = contact.generate(self.src, self.output, format=fmt, emulsion_number="", **kwargs)
        self.assertFalse(self.output.exists())
        self.addCleanup(result["image"].close)
        return result

    def test_preview_page_order_and_cache(self):
        for i in range(13):
            Image.new("RGB", (90, 90), (18 * i, 80, 120)).save(self.src / f"{i:02}.jpg")
        first = self.preview_sheet("6x6")
        self.assertEqual(first["count"], 2)
        second = self.preview_sheet("6x6", 1)
        reverse = self.preview_sheet("6x6", reverse=True)
        for result, expected in ((first, 0), (second, 216), (reverse, 216)):
            self.assertAlmostEqual(result["image"].getpixel((380, 350))[0], expected, delta=4)

    def test_preview_formats_and_long_roll(self):
        self.add("00.jpg")
        for fmt, direction, size in (("135HF", "L", (1600, 2000)), ("135HF", "P", (1600, 2000)),
                                     ("645", "L", (2000, 1600)), ("645", "P", (1600, 2000)),
                                     ("67", "L", (2000, 1600)), ("135", "L", (1600, 2000))):
            with self.subTest(fmt=fmt, direction=direction):
                self.assertEqual(self.preview_sheet(fmt, orientation=direction)["image"].size, size)
        for i in range(1, 37):
            Image.new("RGB", (90, 60), "blue").save(self.src / f"{i}.jpg")
        self.assertEqual(self.preview_sheet("135")["image"].size, (2000, 1600))

    def test_cancel_and_ignore_late_preview(self):
        self.add("01.jpg")
        stop = Event()
        stop.set()
        with self.assertRaises(CancelledError):
            ContactSheetPro(preview=ContactPreview(0, stop)).generate(self.src, None)
        panel = Mock(_waiting_page=None)
        ContactPanel._finish_preview(panel, stop, {}, "")
        panel._redraw_sheet.assert_not_called()
        panel._start_preview.assert_not_called()
        self.assertFalse(panel._preview_busy)

    def test_busy_preview_runs_only_latest_requested_page(self):
        panel = Mock(_preview_busy=True, _waiting_page=None)
        ContactPanel._start_preview(panel, 1)
        ContactPanel._start_preview(panel, 0)
        self.assertIsNone(panel._preview_timer)
        panel.parent.after.assert_not_called()
        cancelled = Event()
        cancelled.set()
        ContactPanel._finish_preview(panel, cancelled, {}, "")
        panel._start_preview.assert_called_once_with(0)
        panel._redraw_sheet.assert_not_called()
        self.assertIsNone(panel._waiting_page)

    def test_sheet_warmup_matches_sequential_with_broken_jpeg(self):
        for i in range(6):
            Image.new("RGB", (90, 60), (30 * i, 70, 20)).save(self.src / f"{i}.jpg")
        broken = self.src / "2.jpg"
        broken.write_bytes(broken.read_bytes()[:-20])
        with patch.object(ContactPreview, "prepare_page", return_value=None):
            sequential = self.preview_sheet("135", reverse=True)
        parallel = self.preview_sheet("135", reverse=True)
        self.assertEqual(len(parallel["errors"]), 1)
        self.assertEqual(parallel["errors"], sequential["errors"])
        self.assertEqual(parallel["image"].tobytes(), sequential["image"].tobytes())

    def test_sheet_warmup_respects_cancel_and_cache_limit(self):
        stop = Event()
        preview = ContactPreview(0, stop)
        with patch.object(preview, "_cached_photo") as load:
            preview.prepare_page([f"{i}.jpg" for i in range(73)])
            load.assert_not_called()
        stop.set()
        with self.assertRaises(CancelledError):
            preview.prepare_page([f"{i}.jpg" for i in range(5)])

    def test_leave_half_frame_restores_detected_format(self):
        panel = Mock(_original_format="6x6")
        panel.half_frame_var.get.return_value = False
        ContactPanel.on_hf_toggle(panel)
        panel._set_format.assert_called_once_with("6x6")

    def test_pagination(self):
        for i in range(13):
            self.add(f"{i:02}.jpg", size=(64, 64))
        result = ContactSheetPro().generate(str(self.src), str(self.output), emulsion_number="123")
        self.assertTrue(result["success"], result)
        self.assertEqual(len(result["output_paths"]), 2)
        self.assertTrue(all(Path(p).is_file() for p in result["output_paths"]))

    def test_snapshot(self):
        path = self.add("test.jpg")
        cfg = {"exif": {"Make": "original"}}
        self.ctrl.update_image_config(path, cfg)
        cfg["exif"]["Make"] = "changed"
        self.ctrl.state.get_config(path)["exif"].clear()
        self.assertEqual(self.ctrl.get_image_config(path)["exif"]["Make"], "original")


    def test_ratios_and_position(self):
        from core.layout.calculator import LayoutCalculator
        for w, h in [(4500, 3000), (3000, 4500), (4500, 4500)]:
            for ratio in ("1:1", "4:5", "3:2", "4:3", "9:16", "16:9", "5:7", "2:3"):
                x, y = map(int, ratio.split(":"))
                data = dict(target_ratio=ratio, _shadow=80)
                previous = (-1, -1)
                for offset in (-120, -100, -50, 0, 50, 100, 120):
                    layout = LayoutCalculator.calculate_layout(w, h, data, {}, offset, offset)
                    geometry = layout["geometry"]
                    width, height = geometry["output"]
                    self.assertEqual(width*y, height*x)
                    pos = geometry["position"]
                    for i in range(2):
                        self.assertGreaterEqual(pos[i], previous[i])
                        self.assertLessEqual(pos[i], geometry["origin"][i] + geometry["travel"][i])
                    self.assertEqual(layout["side_pad_left"] + w + layout["side_pad_right"], width-80)
                    self.assertEqual(layout["top_pad"] + h + layout["bottom_splice"], height-80)
                    previous = pos

    def test_free_margin_precision_at_original_size(self):
        path = self.add("wide.jpg", size=(6000, 1000))
        cfg = dict(export_edge=0, left_px=101*4500/6000, right_px=103*4500/6000)
        _, info = self.ctrl._render(path, cfg, None, [], 0, 1, (0, 1))
        self.assertEqual(info["geometry"]["actual"][:2], (101, 103))
        self.assertEqual(info["geometry"]["output"][0], 6204)

    def test_square_zero_sides(self):
        self.output.mkdir()
        for mode, size, width in (("fit", (900, 600), 4500), ("fill", (600, 900), 3000)):
            path = self.add(mode + ".jpg", size=size)
            cfg = dict(target_ratio="1:1", framing=mode, left_px=0, right_px=0,
                       top_px=270, bottom_px=630, mode="pure")
            filename, _ = self.ctrl._render(path, cfg, self.output, [], 0, 1, (0, 1))
            with Image.open(self.output / filename) as result:
                self.assertEqual(result.size, (width, width))
                for x in (0, width-1):
                    red, _, blue = result.getpixel((x, width//2))
                    self.assertGreater(blue - red, 180)
        cfg["framing"] = "fit"
        _, info = self.ctrl._render(path, cfg, None, [], 0, 1, (0, 1))
        self.assertEqual(info["geometry"]["actual"], (1200, 1200, 270, 630))

    def test_fill_ratios(self):
        from core.layout.calculator import LayoutCalculator
        for ratio in ("1:1", "4:5", "3:2", "16:9", "9:16"):
            a, b = map(int, ratio.split(":"))
            for offset in (-100, 0, 100):
                data = dict(target_ratio=ratio, framing="fill", _shadow=80)
                g = LayoutCalculator.calculate_layout(3000, 4500, data, dict(side=0), offset, offset)["geometry"]
                w, h = g["output"]
                self.assertEqual(w*b, h*a)
                self.assertEqual(g["photo"][0], w)
                x, y, right, bottom = g["crop"]
                self.assertTrue(0 <= x < right <= 3000 and 0 <= y < bottom <= 4500)

    def test_preview_matches_file(self):
        path = self.add("ratio.jpg", size=(307,203))
        cfg = dict(target_ratio="4:5", v_offset=51, theme="light", rotation=90)
        preview, info = self.ctrl._render(path, cfg, None, [], 0, 1, (0, 1))
        self.output.mkdir()
        filename, _ = self.ctrl._render(path, cfg, self.output, [], 0, 1, (0, 1))
        with Image.open(self.output / filename) as result:
            self.assertEqual(result.size, info["geometry"]["output"])
            self.assertEqual(result.width * 5, result.height * 4)
            self.assertAlmostEqual(preview.width/preview.height, 0.8, places=3)

    def test_all_themes_and_font_offset(self):
        path = self.add("theme.jpg")
        cfg = dict(exif={"Model":"SLR", "Lens":"50mm"})
        for theme in ("dark", "frosted", "slate_teal", "macaron", "sakura", "rainbow", "light"):
            cfg["theme"] = theme
            preview, _ = self.ctrl._render(path, cfg, None, [], 0, 1, (0, 1))
            self.assertGreater(preview.width, 1000)
        cfg["font_v_offset"] = 120
        shifted, _ = self.ctrl._render(path, cfg, None, [], 0, 1, (0, 1))
        self.assertNotEqual(preview.tobytes(), shifted.tobytes())

    def test_sheet_formats(self):
        self.add("test.jpg")
        cs = ContactSheetPro()
        for key in ("6x7_4x5", "645_6x8_43", "135_6x9", "135HF"):
            result = cs.generate(str(self.src), str(self.output), format=key, emulsion_number="123")
            self.assertTrue(result["success"], result)
            self.assertTrue(Path(result["output_path"]).exists())

    def test_repeated_export_and_bad_manual_values(self):
        self.add("sample.jpg")
        for value in ("1/0", "-2", "oops"):
            self.ctrl.run_batch(self.output, {"exif": {"Shutter": value}}, [])
            self.assertFalse(self.results[-1]["success"])
            self.assertIn("Shutter", self.results[-1]["errors"][0])

    def test_config_fallback(self):
        from core.metadata import MetadataHandler
        broken = self.root / "layouts.json"
        broken.write_text("{", encoding="utf-8")
        with self.assertLogs(level="WARNING"):
            self.assertIn("default", MetadataHandler._read_config(str(broken)))

    def test_aspect_reset_and_group_sync(self):
        a = self.add("a.jpg")
        b = self.add("b.jpg")
        c = self.add("c.jpg", 6)
        for p in (a,b,c):
            self.ctrl.read_aspect(p)
            self.ctrl.update_image_config(p, {"_auto_layout": True, "exif": {"Make": "Keep"}})
        count = self.ctrl.sync_config_to_similar(a, {"target_ratio": "4:5", "left_px": 20, "camera_logo": False})
        self.assertEqual(count, 1)
        self.assertEqual(self.ctrl.get_image_config(b)["exif"]["Make"], "Keep")
        self.assertFalse(self.ctrl.get_image_config(b)["camera_logo"])
        self.assertNotIn("_auto_layout", self.ctrl.get_image_config(b))
        self.assertNotIn("left_px", self.ctrl.get_image_config(c))
