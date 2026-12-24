"""In-memory, single-page contact previews. No Tk or output directory access."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import replace
from functools import lru_cache
import os

from PIL import Image, ImageDraw

from core.io.photos import DECODE_SLOTS, PHOTO_ERRORS, PhotoReadError, readable_headers, share_rgb
from core.metadata import MetadataHandler


THUMBNAIL_LIMIT = 72


@lru_cache(maxsize=THUMBNAIL_LIMIT)
def _thumbnail(path, modified, size, identity):
    # Cache detached pixels only. Renderers close their own copy after pasting.
    with DECODE_SLOTS, Image.open(path) as src:
        src.draft(None, (512, 512))
        src.thumbnail((512, 512), Image.Resampling.LANCZOS)
        return share_rgb(src)


class PreviewCache:
    """Owned by one panel. Only its single active preview worker writes here."""
    def __init__(self):
        self.manifest = None
        self.paths = ()
        self.metadata = {}
        self.frames = {}
        self.pixels = 0
        self.masks = {}

    def lettering(self, text, font, pos):
        # Keep fractional placement. Recolour the two passes without rasterising
        # the same date, film name or EXIF text again for every frame.
        dx, dy = (v - int(v) for v in pos)
        key = font.path, font.size, text, round(dx, 6), round(dy, 6)
        if key not in self.masks:
            if len(self.masks) >= 256:
                self.masks.clear()
            l, t, r, b = font.getbbox(text)
            mask = Image.new("L", (r - l + 4, b - t + 4))
            ImageDraw.Draw(mask).text((2 - l + dx, 2 - t + dy), text, font=font, fill=255)
            self.masks[key] = mask, l - 2, t - 2
        mask, left, top = self.masks[key]
        return mask, int(pos[0]) + left, int(pos[1]) + top

    def headers(self, paths, errors, check):
        manifest = []
        for path in paths:
            try:
                st = os.stat(path)
            except OSError as exc:
                errors.append(f"{path}: {exc}")
                continue
            manifest.append((path, st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size))
        if manifest != self.manifest:
            def checked_paths():
                for item in manifest:
                    check()
                    yield item[0]

            valid = tuple(readable_headers(checked_paths(), errors))
            self.manifest = manifest if not errors else None
            self.paths = valid
            self.metadata.clear()
            self.frames.clear()
            self.pixels = 0
        return list(self.paths)

    def remember(self, path, key, image):
        old = self.frames.pop(path, None)
        if old:
            self.pixels -= old[1].width * old[1].height
        area = image.width * image.height
        if self.pixels + area <= 4_000_000:
            self.frames[path] = key, image.copy()
            self.pixels += area


class PreviewMetadata(MetadataHandler):
    def __init__(self, preview):
        super().__init__()
        self.preview = preview

    def get_data(self, img_path, is_digital_mode=False, manual_film=None):
        self.preview.check()
        cache = self.preview.cache.metadata
        key = img_path, is_digital_mode
        if key not in cache:
            if len(cache) >= 4096:
                cache.clear()
            cache[key] = super().get_data(img_path, is_digital_mode)
        data = cache[key].copy()
        if manual_film and not is_digital_mode:
            data["Film"], data["EdgeCode"], data["ContactColor"] = self.manual_marking(manual_film)
        return data


class ContactPreview:
    scale = 1 / 3

    def __init__(self, page, cancelled, cache=None):
        self.cache = cache or PreviewCache()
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
            return _thumbnail(path, stat.st_mtime_ns, stat.st_size, (stat.st_dev, stat.st_ino))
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
        for path in self.cache.frames.keys() - set(paths):
            _, old = self.cache.frames.pop(path)
            self.cache.pixels -= old.width * old.height
        if len(paths) > THUMBNAIL_LIMIT:
            return
        jpegs = [p for p in paths if p not in self.cache.frames and p.lower().endswith((".jpg", ".jpeg"))]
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
