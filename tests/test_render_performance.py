"""检查预览复用与原渲染路径的等价性，不对机器速度作断言。"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageFilter

from core.effects.shadow import ShadowEngine
from core.io.batch_reader import BatchReader
from core.io.image_loader import ImageLoader
from core.renderer import FilmRenderer
from core.renderers.renderer_135 import Renderer135
from gui.controllers.border_controller import BorderController


class RenderPerformanceTests(unittest.TestCase):
    def test_prefetch_output_and_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = [root / f"{i}.jpg" for i in range(3)]
            for i, path in enumerate(paths):
                Image.new("RGB", (90, 60), (i * 90, 80, 70)).save(path)
            reports = []
            ctrl = BorderController(complete_callback=reports.append)
            self.addCleanup(ctrl.preview_pool.shutdown)
            snapshot = paths, {paths[1]: {"rotation": 90, "export_edge": 600}}
            defaults = {"export_edge": 900, "mode": "pure"}
            for name, memory in (("serial", 0), ("prefetch", 4 * 1024**3)):
                with patch("core.io.batch_reader.available_memory", return_value=memory):
                    ctrl.run_batch(root / name, defaults, [], snapshot)
                    self.assertTrue(reports[-1]["success"], reports[-1])
            for path in (root / "serial").glob("*.jpg"):
                self.assertEqual(path.read_bytes(), (root / "prefetch" / path.name).read_bytes())
            ctrl.progress_callback = lambda *_: ctrl.request_stop()
            with patch("core.io.batch_reader.available_memory", return_value=4 * 1024**3):
                ctrl.run_batch(root / "stop", defaults, [], snapshot)
            self.assertTrue(reports[-1]["cancelled"])
            self.assertEqual(len(list((root / "stop").glob("*.jpg"))), 1)

    def test_prefetch_discards_changed_file_and_skips_low_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp, name) for name in ("a.jpg", "b.jpg")]
            for path in paths:
                Image.new("RGB", (90, 60), "red").save(path)
            with BatchReader(paths, {}, {"export_edge": 90}) as reader:
                with patch("core.io.batch_reader.available_memory", return_value=0):
                    with reader.source(0) as image:
                        self.assertIsNone(image)
                        self.assertIsNone(reader.pending)
                with patch("core.io.batch_reader.available_memory", return_value=4 * 1024**3):
                    with reader.source(0) as image:
                        self.assertEqual(image.size, (90, 60))
                        reader.pending.result(timeout=5)
                    Image.new("RGB", (180, 120), "blue").save(paths[1])
                    with reader.source(1) as image:
                        self.assertIsNone(image)

    def test_source_reuse_and_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "source.png")
            Image.new("RGB", (120, 80), "red").save(path)
            renderer = FilmRenderer()
            load = renderer._load_preview
            with patch.object(ImageLoader, "load_and_preprocess",
                              wraps=ImageLoader.load_and_preprocess) as decode:
                first, _ = load(path, 60, 0, 4500)
                first.putpixel((0, 0), (0, 0, 0))
                second, report = load(path, 60, 0, 4500)
                self.assertEqual(second.getpixel((0, 0)), (255, 0, 0))
                self.assertEqual(report["output_photo"], (4500, 3000))
                self.assertEqual(decode.call_count, 1)
                rotated, _ = load(path, 60, 90, 4500)
                self.assertEqual(rotated.size, (40, 60))
                _, report = load(path, 60, 90, 3000)
                self.assertEqual(report["output_photo"], (2000, 3000))
                before = path.stat().st_mtime_ns
                Image.new("RGB", (120, 80), "blue").save(path)
                os.utime(path, ns=(before, before + 2_000_000_000))
                updated, _ = load(path, 60, 90, 3000)
                self.assertEqual(updated.getpixel((0, 0)), (0, 0, 255))
                self.assertEqual(decode.call_count, 4)
                path.unlink()
                with self.assertRaises(FileNotFoundError):
                    load(path, 60, 90, 3000)

    def test_shadow_matches_rgba_blur(self):
        for margin in (0, 2, 21, 80):
            with self.subTest(margin=margin):
                src = Image.new("RGBA", (157, 89), (90, 20, 170, 180))
                expected = Image.new("RGBA", (157 + margin, 89 + margin))
                x = margin // 2
                expected.paste(Image.new("RGBA", src.size, (0, 0, 0, 140)), (x, x + margin // 8))
                expected = expected.filter(ImageFilter.GaussianBlur(margin / 4))
                expected.paste(src, (x, x), src)
                actual = ShadowEngine.apply_pro_shadow(src, margin / 4, margin)
                self.assertEqual(expected.tobytes(), actual.tobytes())

    def test_sprocket_cache_separates_movie_and_leader(self):
        layer = Renderer135._sprocket_layer
        layer.cache_clear()
        self.addCleanup(layer.cache_clear)
        regular = layer(760, 175, 5, False, 0)
        self.assertIs(regular, layer(760, 175, 5, False, 0))
        movie = layer(760, 175, 5, True, 0)
        tail = layer(760, 175, 5, True, 190)
        self.assertNotEqual(regular.tobytes(), movie.tobytes())
        self.assertNotEqual(movie.tobytes(), tail.tobytes())
        self.assertEqual(layer.cache_info().currsize, 2)
