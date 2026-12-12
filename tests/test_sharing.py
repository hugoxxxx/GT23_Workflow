import os
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageCms
from core.io.photos import EXTENSIONS, open_photo, share_rgb
from core.io.saver import save_jpeg
from apps.contact_sheet import ContactSheetPro
from gui.controllers.border_controller import BorderController


class ShareTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name) / "多格式"
        self.src.mkdir()
        self.dest = self.src.parent / "输出"
        self.dest.mkdir()
        self.controller = BorderController()
        self.addCleanup(self.controller.preview_pool.shutdown)

    def test_all_inputs(self):
        exif = Image.Exif()
        exif[272] = "TestCam"
        for i, extension in enumerate(EXTENSIONS):
            with self.subTest(extension=extension):
                path = str(self.src / f"{i}{extension.upper()}")
                Image.new("RGB", (400, 300), "green").save(path, exif=exif.tobytes())
                if extension != ".bmp":
                    self.assertEqual(self.controller.metadata_handler.get_data(path)["Model"], "TestCam")
                cfg = dict(export_edge=0, target_ratio="4:5")
                _, report = self.controller._render(path, cfg, None, [], 0, 1, (0, 1))
                name, info = self.controller._render(path, cfg, self.dest, [], 0, 1, (0, 1))
                self.assertEqual(info["geometry"]["photo"], (400, 300))
                with Image.open(self.dest / name) as output:
                    self.assertEqual(output.format, "JPEG")
                    self.assertEqual(output.size, report["geometry"]["output"])
                    self.assertIn("icc_profile", output.info)
                    if extension != ".bmp":
                        self.assertEqual(output.getexif()[272], "TestCam")
        self.assertEqual(self.controller.scan_folder(str(self.src)), 10)
        result = ContactSheetPro().generate(str(self.src), str(self.dest), format="66", emulsion_number="123")
        self.assertTrue(result["success"], result)
        self.assertEqual(result["frames_count"], 10)

    def test_sizes_and_privacy(self):
        path = str(self.src / "test.heic")
        exif = Image.Exif()
        exif[272] = "TestCam"
        Image.new("RGB", (400, 300), "green").save(path, exif=exif.tobytes())
        for edge in (2048, 3000, 4500, 0):
            cfg = dict(export_edge=edge, keep_exif=False, theme="dark", quality=85)
            _, preview = self.controller._render(path, cfg, None, [], 0, 1, (0, 1))
            name, result = self.controller._render(path, cfg, self.dest, [], 0, 1, (0, 1))
            self.assertEqual(result["geometry"]["photo"][0], edge or 400)
            with Image.open(self.dest / name) as output:
                self.assertFalse(output.getexif())
                self.assertEqual(output.size, preview["geometry"]["output"])

    def test_alpha_and_color(self):
        path = self.src / "alpha.png"
        Image.new("RGBA", (20, 10), (0, 0, 0, 0)).save(path)
        with open_photo(path) as output:
            self.assertEqual(output.getpixel((0, 0)), (255, 255, 255))
        gray = Image.new("I;16", (20, 10), 32768)
        self.assertIn(share_rgb(gray).getpixel((0, 0))[0], (127, 128))
        src = Image.new("LAB", (20, 10), (128, 128, 128))
        src.info["icc_profile"] = ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB")).tobytes()
        with self.assertNoLogs(level="WARNING"):
            converted = share_rgb(src)
        self.assertEqual(converted.mode, "RGB")
        self.assertTrue(all(116 <= value <= 122 for value in converted.getpixel((0, 0))))

    def test_size_limit(self):
        image = Image.frombytes("RGB", (2100, 2100), os.urandom(2100*2100*3))
        path = str(self.dest / "noise.jpg")
        save_jpeg(image, path, quality=100, limit=False)
        self.assertGreater(os.stat(path).st_size, 10_000_000)
        name, _ = save_jpeg(image, path, quality=100, limit=True)
        self.assertLessEqual((self.dest / name).stat().st_size, 10_000_000)
        with Image.open(self.dest / name) as output:
            self.assertEqual(output.size, image.size)
