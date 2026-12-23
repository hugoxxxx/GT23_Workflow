"""In-memory, single-page contact previews. No Tk or output directory access."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import replace
from functools import lru_cache
import os

from PIL import Image

from core.io.photos import DECODE_SLOTS, PHOTO_ERRORS, PhotoReadError, share_rgb


THUMBNAIL_LIMIT = 72


@lru_cache(maxsize=THUMBNAIL_LIMIT)
def _thumbnail(path, modified, size):
    # Cache detached pixels only. Renderers close their own copy after pasting.
    with DECODE_SLOTS, Image.open(path) as src:
        src.draft(None, (512, 512))
        src.thumbnail((512, 512), Image.Resampling.LANCZOS)
        return share_rgb(src)


class ContactPreview:
    scale = 1 / 3

    def __init__(self, page, cancelled):
        self.page = page
        self.cancelled = cancelled
        self._prepared = {}

    def check(self):
        if self.cancelled.is_set():
            raise CancelledError

    def _cached_photo(self, path):
        self.check()
        try:
            stat = os.stat(path)
            return _thumbnail(path, stat.st_mtime_ns, stat.st_size)
        except PHOTO_ERRORS as exc:
            raise PhotoReadError(path, exc) from exc

    def open_photo(self, path):
        self.check()
        cached = self._prepared.pop(path, None)
        if cached is None:
            cached = self._cached_photo(path)
        return cached.copy()

    def _warm_jpeg(self, path):
        try:
            return self._cached_photo(path)
        except PhotoReadError:
            # 由渲染器按原顺序记录坏图、重算排版。
            return None

    def prepare_page(self, paths):
        """仅预热当前页。超过缓存容量时直接按顺序读取，避免缓存反复淘汰。"""
        self._prepared.clear()
        if len(paths) > THUMBNAIL_LIMIT:
            return
        jpegs = [p for p in paths if p.lower().endswith((".jpg", ".jpeg"))]
        if len(jpegs) >= 4:
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="sheet") as pool:
                for path, image in zip(jpegs, pool.map(self._warm_jpeg, jpegs)):
                    self.check()
                    if image is not None:
                        self._prepared[path] = image

    def paths(self, paths):
        for path in paths:
            self.check()
            yield path

    def scaled_config(self, cfg):
        sizes = {"canvas_w", "canvas_h", "margin_x", "margin_y_top", "margin_y_bottom",
                 "row_gap", "col_gap"}
        return {k: round(v * self.scale) if k in sizes else v
                for k, v in dict({"canvas_w": 4800, "canvas_h": 6000}, **cfg).items()}

    def scaled_roll(self, layout):
        # Use the print layout decision even when integer rounding would pick a different grid.
        pitch = int(layout.pitch * self.scale)
        width, height = round(layout.width * self.scale), round(layout.height * self.scale)
        gap = round(layout.gap * self.scale)
        h = int(35 * (pitch / 38))
        return replace(layout, width=width, height=height, pitch=pitch, gap=gap,
                       left=(width - layout.cols * pitch) // 2,
                       top=(height - layout.rows * h - (layout.rows - 1) * gap) // 2)
