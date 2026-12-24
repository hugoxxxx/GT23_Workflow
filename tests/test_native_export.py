"""Run with or without the optional DLL. Product-level JPEG parity when available."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from core.io import native_export, saver
from gui.controllers.border_controller import BorderController


class HybridExportTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.reports = []
        self.ctrl = BorderController(complete_callback=self.reports.append)
        self.addCleanup(self.ctrl.preview_pool.shutdown)
        self.path = self.root / "胶片 01.jpeg"
        Image.new("RGB", (4600, 800), (90, 121, 23)).save(self.path, icc_profile=saver.SRGB)

    def export(self, folder, cfg, paths=None, settings=None):
        dest = self.root / folder
        self.ctrl.run_batch(dest, cfg, [], (paths or [self.path], settings or {}))
        report = self.reports[-1]
        self.assertFalse(report["errors"], report)
        return sorted(dest.iterdir()), report["accelerated"]

    def test_disable(self):
        with patch.dict(os.environ, GT23_DISABLE_NATIVE="1"):
            self.assertIsNone(native_export.engine())
            files, n = self.export("off", {"export_edge": 2048})
        self.assertEqual((len(files), n), (1, 0))

    def test_refusal_and_buffer_overflow_fall_back(self):
        with patch.object(native_export, "engine", return_value=lambda *_: 9):
            files, n = self.export("fallback", {})
        self.assertEqual(n, 0)
        self.assertEqual(len(files), 1)
        with Image.open(files[0]) as check:
            self.assertEqual(check.format, "JPEG")

    def test_staged_bytes_do_not_overwrite(self):
        path = self.root / "duplicate.jpg"
        path.write_bytes(b"keep")
        name, _ = saver.save_encoded_jpeg(b"new", path)
        self.assertEqual(name, "duplicate_2.jpg")
        self.assertEqual(path.read_bytes(), b"keep")
        self.assertEqual((self.root / name).read_bytes(), b"new")
        before = set(self.root.iterdir())
        with self.assertRaises(TypeError):
            saver.save_encoded_jpeg(None, path)
        self.assertEqual(before, set(self.root.iterdir()))

    @unittest.skipUnless(native_export.engine(), "build native engine to test JPEG parity")
    def test_quality_and_metadata(self):
        for quality in (85, 90, 95, 100):
            with self.subTest(quality=quality):
                if quality == 90:
                    Image.new("RGB", (4600, 800), "orange").save(self.path)
                cfg = dict(quality=quality, keep_exif=quality != 90, exif={"Model": "GT23"})
                with patch.dict(os.environ, GT23_DISABLE_NATIVE="1"):
                    ref, _ = self.export(f"base-{quality}", cfg)
                out, n = self.export(f"native-{quality}", cfg)
                self.assertEqual(n, 1)
                self.assertEqual(out[0].name, ref[0].name)
                self.assertTrue(out[0].read_bytes() == ref[0].read_bytes())

    @unittest.skipUnless(native_export.engine(), "build native engine to test mixed batches")
    def test_mixed_order_and_stop(self):
        other = self.root / "other.jpg"
        other.write_bytes(self.path.read_bytes())
        paths = [self.path, other, self.path]
        settings = {other: {"theme": "dark"}}
        with patch("core.io.batch_reader.available_memory", return_value=4 * 1024**3):
            files, n = self.export("mixed", {}, paths, settings)
            self.assertEqual((len(files), n), (3, 2))
            self.assertTrue((self.root / "mixed" / "GT_胶片 01_2.jpg").is_file())
            self.ctrl.progress_callback = lambda *_: self.ctrl.request_stop()
            files, n = self.export("stop", {}, paths)
            self.assertEqual((len(files), n), (1, 1))
            self.assertTrue(self.reports[-1]["cancelled"])

    @unittest.skipUnless(native_export.engine(), "build native engine to test changed sources")
    def test_replaced_next_photo(self):
        other = self.root / "changed.jpg"
        other.write_bytes(self.path.read_bytes())

        def replace(index, *_):
            if index == 1:
                Image.new("RGB", (4600, 800), "blue").save(other)

        self.ctrl.progress_callback = replace
        with patch("core.io.batch_reader.available_memory", return_value=4 * 1024**3):
            _, n = self.export("changed", {}, [self.path, other])
        self.assertEqual(n, 1)
        with Image.open(self.root / "changed" / "GT_changed.jpg") as img:
            self.assertGreater(img.getpixel((2300, 500))[2], 245)

    @unittest.skipUnless(native_export.engine(), "build native engine to test size fallback")
    def test_real_size_limit(self):
        import random
        size = (4600, 1200)
        image = Image.frombytes("RGB", size, random.Random(420).randbytes(3 * size[0] * size[1]))
        image.save(self.path, quality=100, subsampling=0)
        cfg = dict(quality=100, limit_size=True)
        out, n = self.export("capped", cfg)
        self.assertEqual(n, 0)
        self.assertLessEqual(out[0].stat().st_size, native_export.CAP)
        with patch.dict(os.environ, GT23_DISABLE_NATIVE="1"):
            ref, _ = self.export("reference", cfg)
        self.assertTrue(out[0].read_bytes() == ref[0].read_bytes())

    @unittest.skipUnless(native_export.engine(), "requires native engine")
    def test_smaller_share_sizes(self):
        for edge in (2048, 3000):
            cfg = dict(export_edge=edge, quality=90, keep_exif=False)
            with self.subTest(edge=edge):
                actual, n = self.export(f"native-{edge}", cfg)
                self.assertEqual(n, 1)
                with patch.dict(os.environ, GT23_DISABLE_NATIVE="1"):
                    ref, _ = self.export(f"pillow-{edge}", cfg)
                self.assertTrue(actual[0].read_bytes() == ref[0].read_bytes())

    def test_unsupported_settings(self):
        for cfg in ({"rotation": 90}, {"export_edge": 0}, {"framing": "crop"},
                    {"title_offsets": {"main": (0, 0.1)}}, {"quality": 55}):
            self.assertFalse(native_export.eligible(cfg))
