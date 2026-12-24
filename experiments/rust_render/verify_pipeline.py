"""Exercise the lab ABI on small synthetic inputs, outside the application."""
import ctypes as c
from io import BytesIO
import random
import unittest

from PIL import Image, ImageCms
from core.effects.shadow import ShadowEngine
from core.theme.classic import ClassicTheme
from pipeline import Job, load, saver


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load()

    def setUp(self):
        buf = BytesIO()
        self.profile = saver.SRGB
        pixels = random.Random(7).randbytes(96 * 80 * 3)
        Image.frombytes("RGB", (96, 80), pixels).save(buf, "JPEG", icc_profile=self.profile)
        self.jpeg = buf.getvalue()
        self.footer = Image.new("RGB", (60, 6), "teal")
        self.exif = Image.Exif()
        self.exif[274] = 1
        data = (self.jpeg, self.profile, self.profile, self.footer.tobytes(), self.exif.tobytes())
        self.out = c.create_string_buffer(65536)
        self.job = Job(96, 80, 50, 40, 60, 52, 5, 5,
                       *(a for blob in data for a in (blob, len(blob))),
                       c.addressof(self.out), len(self.out))

    def call(self):
        return self.lib.light_jpeg(c.byref(self.job))

    def test_exact_jpeg(self):
        with Image.open(BytesIO(self.jpeg)) as src:
            icc = ImageCms.ImageCmsProfile(BytesIO(self.profile))
            photo = ImageCms.profileToProfile(src, icc, icc).resize((50, 40), Image.Resampling.LANCZOS)
        theme = ClassicTheme()
        frame = theme.create_canvas(60, 52)
        theme.draw_photo(frame, photo, 5, 5, theme.get_colors()[3])
        frame.paste(self.footer, (0, 46))
        layer = ShadowEngine.apply_pro_shadow(frame)
        flat = Image.new("RGB", layer.size, "white")
        flat.paste(layer, mask=layer.getchannel("A"))
        expected = BytesIO()
        flat.save(expected, "JPEG", quality=95, subsampling=0, exif=self.exif, icc_profile=self.profile)
        self.assertEqual(self.call(), 0)
        self.assertTrue(expected.getvalue() == self.out.raw[:self.job.written])

    def test_wrong_header_size(self):
        self.job.w += 1
        self.assertEqual(self.call(), 3)

    def test_bad_footer(self):
        self.job.footer_size -= 1
        self.assertEqual(self.call(), 2)

    def test_bad_profile(self):
        self.job.icc_size = 1
        self.assertEqual(self.call(), 5)

    def test_small_buffer(self):
        self.job.cap = 100
        self.assertEqual(self.call(), 9)
        self.assertEqual(self.out.raw, bytes(len(self.out)))


if __name__ == "__main__":
    unittest.main()
