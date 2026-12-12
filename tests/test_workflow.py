import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from apps.contact_sheet import ContactSheetPro
from gui.controllers.border_controller import BorderController
from core.io.saver import save_jpeg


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
