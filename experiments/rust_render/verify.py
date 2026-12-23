"""Small deterministic parity and invalid-buffer tests for the lab DLL."""
import random
import unittest

from PIL import Image, ImageChops
import bridge


class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bridge.install()
        cls.im = Image.frombytes("RGB", (639, 523), random.Random(42).randbytes(639 * 523 * 3))

    def compare(self, fn, *args):
        random.seed(2026)
        expected = getattr(bridge, "base_" + fn)(self.im, *args)
        random.seed(2026)
        actual = getattr(bridge, fn)(self.im, *args)
        self.assertEqual(expected.size, actual.size)
        self.assertEqual(expected.mode, actual.mode)
        self.assertFalse(any(hi for _, hi in ImageChops.difference(expected, actual).getextrema()))

    def test_resize(self):
        for size in [(1, 1), (638, 522), (311, 239), (30, 256)]:
            with self.subTest(size=size):
                self.compare("resize", size, Image.Resampling.LANCZOS)

    def test_preview_uses_pillow(self):
        n = bridge.calls["resize"]
        self.compare("resize", (160, 150), Image.Resampling.BILINEAR)
        self.assertEqual(bridge.calls["resize"], n)

    def test_shadow(self):
        for margin in [0, 2, 20, 22, 36, 80, 97]:
            with self.subTest(margin=margin):
                self.compare("shadow", margin / 4, margin)

    def test_texture(self):
        for intensity in (0.03, 0.05, 0.06):
            self.compare("texture", intensity)

    def test_reject_invalid(self):
        buf, ptr = bridge.output((1, 1), 1)
        self.assertEqual(bridge.dll.shadow_alpha(ptr, len(buf), 10, 10, 0, 1), -1)
        self.assertEqual(bridge.dll.resize_rgb(None, 3, 1, 1, ptr, 1, 1, 1), -1)
        self.assertEqual(bridge.dll.texture_rgb(b"abc", 3, 1, 1, ptr, 1, b"", 0, 0.5), -1)


if __name__ == "__main__":
    unittest.main()
