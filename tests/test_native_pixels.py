"""Parity tests for the common input stage and each contact-sheet geometry."""
import os
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageOps

from core.io import native_pixels
from core.io.image_loader import ImageLoader
from core.io.photos import SRGB, share_rgb
from core.renderers.base_renderer import BaseFilmRenderer


@unittest.skipUnless(native_pixels.enabled(), "requires native/build.py")
class NativePixelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.path = Path(cls.folder.name) / "横竖测试.jpg"
        size = (811, 509)
        cls.image = Image.frombytes("RGB", size, random.Random(23).randbytes(3 * size[0] * size[1]))
        cls.image.save(cls.path, quality=94, icc_profile=SRGB)

    def test_all_orientations_and_rotations(self):
        path = self.path.with_name("tagged.jpg")
        for code in range(1, 9):
            tags = Image.Exif()
            tags[274] = code
            self.image.save(path, exif=tags, quality=93)
            for rotation in (0, 90, 180, 270):
                with self.subTest(code=code, rotation=rotation), Image.open(path) as source:
                    actual = native_pixels.decode(source, (273, 140), rotation)
                    self.assertIsNotNone(actual)
                    ref = share_rgb(source).rotate(-rotation, expand=True)
                    ref = ref.resize(actual.size, Image.Resampling.LANCZOS)
                    self.assertTrue(actual.tobytes() == ref.tobytes())

    def test_slot_geometry(self):
        renderer = BaseFilmRenderer()
        with Image.open(self.path) as source:
            image = share_rgb(source)
        size = (239, 318)
        for opts in (dict(landscape=True), dict(landscape=False, turn=-90),
                     dict(landscape=False, fit=True), dict(contain=True), {}):
            with self.subTest(opts=opts):
                actual = renderer.frame(self.path, size, **opts)
                with patch.dict(os.environ, GT23_DISABLE_NATIVE="1"):
                    reference = renderer.frame(self.path, size, **opts)
                self.assertEqual(actual.size, reference.size)
                self.assertTrue(actual.tobytes() == reference.tobytes())
        for size in ((301, 421), (192, 256), (413, 122), (509, 811), (265, 329)):
            with self.subTest(size=size), Image.open(self.path) as source:
                actual = native_pixels.decode(source, size, 90, fit=True)
                expected = ImageOps.fit(image.rotate(-90, expand=True), size, Image.Resampling.LANCZOS)
                self.assertIsNotNone(actual)
                self.assertTrue(actual.tobytes() == expected.tobytes())

    def test_original_and_enlargement(self):
        for edge in (0, 2048):
            with self.subTest(edge=edge):
                actual, info = ImageLoader.load_and_preprocess(self.path, edge, 270, edge)
                self.assertTrue(info["native_pixels"])
                with patch.dict(os.environ, GT23_DISABLE_NATIVE="1"):
                    ref, _ = ImageLoader.load_and_preprocess(self.path, edge, 270, edge)
                self.assertTrue(actual.tobytes() == ref.tobytes())

    def test_non_jpeg_and_transparency(self):
        path = self.path.with_suffix(".png")
        rgba = self.image.convert("RGBA")
        rgba.putalpha(self.image.getchannel("R"))
        rgba.save(path)
        with Image.open(path) as source:
            self.assertIsNone(native_pixels.decode(source, (100, 200)))
            rgb = share_rgb(source)
        actual = native_pixels.resize(rgb, (200, 165))
        self.assertTrue(actual.tobytes() == rgb.resize(actual.size, Image.Resampling.LANCZOS).tobytes())

    def test_unavailable_engine(self):
        with patch.object(native_pixels, "library", return_value=None):
            with Image.open(self.path) as source:
                self.assertIsNone(native_pixels.decode(source, (200, 150)))
            actual = native_pixels.resize(self.image, (171, 198), fit=True)
        reference = ImageOps.fit(self.image, actual.size, method=Image.Resampling.LANCZOS)
        self.assertTrue(actual.tobytes() == reference.tobytes())

    def test_unsupported_input_and_bad_icc(self):
        with Image.open(self.path) as source:
            self.assertIsNone(native_pixels.decode(source, (300, 200), 15))
            self.assertIsNone(native_pixels.decode(source, (50000, 50000)))
            source.info["icc_profile"] = b"invalid"
            self.assertIsNone(native_pixels.decode(source, (300, 200)))
            self.assertEqual(share_rgb(source).size, source.size)
