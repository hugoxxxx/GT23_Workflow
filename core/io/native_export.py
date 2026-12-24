"""Optional classic light JPEG accelerator. No native worker writes to disk."""
import ctypes as c
from concurrent.futures import Future
from dataclasses import dataclass
from functools import lru_cache
import logging
import os
from pathlib import Path
import sys

from PIL import Image

from . import batch_reader, saver
from .exif_editor import ExifEditor
from .photos import DECODE_SLOTS
from ..layout.calculator import LayoutCalculator

LOG = logging.getLogger(__name__)
CAP = 10_000_000
N = c.c_size_t


class _Job(c.Structure):
    """ABI v1. Assigning bytes to c_char_p keeps the backing objects alive."""
    _fields_ = ([(name, N) for name in "w h ow oh cw ch x y".split()]
                + [(name, typ) for blob in "jpeg icc srgb footer exif".split()
                   for name, typ in ((blob, c.c_char_p), (blob + "_size", N))]
                + [("out", c.c_void_p), ("cap", N), ("written", N), ("ms", c.c_double * 5)])


@lru_cache(maxsize=1)
def _load():
    if sys.platform != "win32" or c.sizeof(c.c_void_p) != 8:
        return None
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2] / "build"
    path = root / "native" / "gt23_render.dll"
    if not path.is_file():
        return None
    try:
        encode = c.CDLL(str(path)).gt23_light_v1
        encode.argtypes = [c.POINTER(_Job), N, c.c_int]
        encode.restype = c.c_int
        return encode
    except (OSError, AttributeError):
        LOG.warning("原生导出库不可用，使用 Pillow", exc_info=True)
        return None


def engine():
    return None if os.getenv("GT23_DISABLE_NATIVE") == "1" else _load()


def eligible(cfg):
    return (cfg.get("export_edge", 4500) == 4500 and cfg.get("quality", 95) in (85, 90, 95, 100)
            and not cfg.get("rotation") and not cfg.get("title_offsets")
            and cfg.get("framing", "fit") == "fit")


def supported_image(im):
    w, h = im.size
    return (im.format == "JPEG" and im.mode == "RGB" and im.getexif().get(274, 1) == 1
            and 4500 < max(w, h) <= 10000 and w * h <= 50_000_000)


def prepare(renderer, path, data, cfg, index):
    """Use the existing layout and typography. Return None for any unsupported shape."""
    if data.get("sprocket_enabled") or data.get("title_offsets"):
        return None
    with DECODE_SLOTS, Image.open(path) as im:
        w, h = im.size
        if not supported_image(im):
            return None
        icc = im.info.get("icc_profile") or b""
    scale = 4500 / max(w, h)
    ow, oh = max(1, round(w * scale)), max(1, round(h * scale))
    data = dict(data, _output_photo=(ow, oh), _shadow=80, _editable_titles=False,
                use_lens_branding=cfg.get("branding", True))
    ctx = renderer._prepare_context(path, data, "light", index % 9)
    layout = LayoutCalculator.calculate_layout(
        ow, oh, ctx["data"], ctx["data"].get("layout", {}),
        cfg.get("h_offset", 0), cfg.get("v_offset", 0), font_resolver=renderer.font_resolver)
    cw, ch = layout["new_w"], layout["new_h"]
    x, y = layout["side_pad_left"], layout["top_pad"]
    if (layout["geometry"]["crop"] or ctx["is_sprocket"] or layout["geometry"]["shadow"] != 80
            or min(x, y) < 1 or x+ow >= cw or y+oh >= ch or (cw+80)*(ch+80) > 32_000_000
            or ctx["colors"][0] != (255, 255, 255) or ctx["colors"][3] != (238, 238, 238)):
        return None
    ctx["shadow"] = 80
    canvas = Image.new("RGB", (cw, ch), "white")
    start = y + oh + 1
    if cfg.get("mode") != "pure" and layout["bottom_splice"] > 0:
        renderer._apply_typography(canvas, ctx, layout, {})
        # Never silently lose text or a logo overlapping the photo or border.
        for row in range(0, start, 256):
            band = canvas.crop((0, row, cw, min(row + 256, start)))
            if band.getextrema() != ((255, 255),) * 3:
                return None
    footer = canvas.crop((0, start, cw, ch)).tobytes()
    del canvas
    exif = ExifEditor.build_exif_bytes(path, ctx["data"]) if data["keep_exif"] else b""
    with open(path, "rb") as stream:
        jpeg = stream.read(64 * 1024**2 + 1)
    if len(jpeg) > 64 * 1024**2:
        return None
    inputs = (jpeg, icc, saver.SRGB, footer, exif)
    return _Job(w, h, ow, oh, cw, ch, x, y, *(v for b in inputs for v in (b, len(b))))


def encode_job(encode, job, quality):
    # Oversize results use the established Pillow quality search and publishing path.
    buf = bytearray(CAP)
    job.out = c.addressof(c.c_ubyte.from_buffer(buf))
    job.cap = CAP
    with DECODE_SLOTS:
        rc = encode(c.byref(job), c.sizeof(job), quality)
    if (rc or not 4 <= job.written <= CAP or buf[:2] != b"\xff\xd8"
            or buf[job.written-2:job.written] != b"\xff\xd9"):
        LOG.debug("原生导出回退 Pillow，状态码 %s", rc)
        return None
    return memoryview(buf)[:job.written]


@dataclass
class _Pending:
    stamp: tuple
    future: Future


class NativeQueue:
    """At most two CPU jobs. The controller thread owns preparation and publication."""
    def __init__(self, reader, prepare_index, stopped):
        self.reader = reader
        self.prepare_index = prepare_index
        self.stopped = stopped
        self.encode = engine()
        self.next_job = None

    def _submit(self, index):
        path = self.reader.paths[index]
        try:
            stamp = batch_reader.signature(path)
            if stamp[2] > 64 * 1024**2:
                return None
            job = self.prepare_index(index)
            if job is None or self.stopped():
                return None
            return _Pending(stamp, self.reader.pool.submit(encode_job, self.encode, *job))
        except Exception:
            LOG.debug("原生任务准备失败，转交 Pillow", exc_info=True)
            return None

    def take(self, index):
        if self.encode is None or self.reader.has_prepared_image() or self.stopped():
            return None
        current, self.next_job = self.next_job, None
        if current is None:
            current = self._submit(index)
        if current is None:
            return None
        if (index + 1 < len(self.reader.paths) and not self.stopped()
                and batch_reader.available_memory() >= batch_reader.MIN_FREE_BYTES):
            self.next_job = self._submit(index + 1)
        try:
            payload = current.future.result()
            if current.stamp == batch_reader.signature(self.reader.paths[index]):
                return payload
        except Exception:
            LOG.warning("原生导出失败，转交 Pillow", exc_info=True)
        return None
