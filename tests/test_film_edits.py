"""Regression tests for preview-only reuse and floating shadow boundaries."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from apps.contact_preview import ContactPreview, PreviewCache
from apps.contact_sheet import ContactSheetPro
from core.metadata import MetadataHandler
from core.renderers.renderer_135 import Renderer135
from core.theme.frosted import FrostedTheme
from core.theme.slate_teal import SlateTealTheme
from gui.panels.contact_panel import ContactPanel


class FilmEditTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.cache = PreviewCache()
        for n in range(5):
            Image.new("RGB", (320, 210), (n * 48, 40, 10)).save(self.folder / f"{n}.jpg")

    def preview(self, film, fmt="135", cache=None, **settings):
        state = ContactPreview(0, Event(), cache or self.cache)
        result = ContactSheetPro(preview=state).generate(
            self.folder, None, format=fmt, manual_film=film, emulsion_number="042", **settings)
        self.addCleanup(result["image"].close)
        return result["image"]

    def test_no_source_reads_and_movie_sprockets(self):
        for fmt in ("135", "135HF"):
            with self.subTest(fmt=fmt):
                before = self.preview("Kodak Gold 200", fmt)
                with patch.object(MetadataHandler, "get_data", side_effect=AssertionError("metadata")), \
                        patch("PIL.Image.open", wraps=Image.open) as opened:
                    after = self.preview("Kodak Vision3 500T", fmt)
                # Movie sprockets can require decoding a newly rasterised in-memory SVG.
                self.assertTrue(all(isinstance(call.args[0], BytesIO) for call in opened.call_args_list))
                expected = self.preview("Kodak Vision3 500T", fmt, PreviewCache())
                self.assertTrue(expected.tobytes() == after.tobytes())
                self.assertTrue(before.tobytes() != after.tobytes())
                self.assertLessEqual(self.cache.pixels, 4_000_000)

    def test_changed_file_and_order(self):
        before = self.preview("Film A")
        Image.new("RGB", (401, 300), "blue").save(self.folder / "0.jpg")
        after = self.preview("Film A", reverse=True)
        self.assertTrue(before.tobytes() != after.tobytes())
        expected = self.preview("Film A", cache=PreviewCache(), reverse=True)
        self.assertTrue(expected.tobytes() == after.tobytes())

    def test_keep_page_and_visible_preview(self):
        panel = Mock(page_index=2, page_count=4, _preview_timer=None)
        panel._schedule_preview = ContactPanel._schedule_preview.__get__(panel)
        shown = panel.sheet_image
        ContactPanel._marking_changed(panel)
        self.assertIs(panel.sheet_image, shown)
        self.assertEqual(panel.page_count, 4)
        panel._redraw_sheet.assert_not_called()
        panel.parent.after.assert_called_once_with(16, panel._start_preview, 2)

    def test_cached_text_matches_direct_draw(self):
        renderer = Renderer135(scale=1 / 3)
        for mode in ("RGB", "RGBA"):
            ref = Image.new(mode, (310, 80), "#333333")
            cached = ref.copy()
            for dst, state in ((ref, None), (cached, ContactPreview(0, Event()))):
                renderer.preview = state
                renderer._draw_single_glowing_text(
                    dst, "2026.12.24", (4.25, 3.6), renderer.into_dot_font, (255, 165, 0, 235))
            self.assertTrue(ref.tobytes() == cached.tobytes())


class ShadowBoundaryTests(unittest.TestCase):
    def test_shadow_continues_across_old_buffer_edge(self):
        source = Image.new("RGB", (800, 500), "white")
        for theme in (FrostedTheme(), SlateTealTheme()):
            with self.subTest(theme=type(theme).__name__):
                canvas = Image.new("RGB", (1600, 1350), (128, 128, 128))
                theme.draw_photo(canvas, source, 400, 300, None)
                edge = 300 + source.height + 2 * int(180 * source.width / 2000)
                values = [canvas.getpixel((800, row))[0] for row in range(edge-2, edge+3)]
                self.assertLess(max(values), 128)
                self.assertLessEqual(max(values) - min(values), 1)
                self.assertEqual(canvas.getpixel((800, 1300)), (128, 128, 128))
                self.assertEqual(canvas.getpixel((800, 500)), (255, 255, 255))
