"""Bounded native JPEG input and Lanczos resampling. Callers own decode slots."""
import ctypes as c
from functools import lru_cache
import logging
import os
from pathlib import Path
import sys

from PIL import Image, ImageOps

from .photos import SRGB

N = c.c_size_t
_MAX_FILE = 64 * 1024**2
_CLOCKWISE = (0, 6, 7, 8, 5, 2, 3, 4, 1)


class _Pixels(c.Structure):
    _fields_ = ([(k, N) for k in ("w", "h", "ow", "oh")]
                + [("orientation", c.c_uint32), ("jpeg", c.c_uint32), ("bounds", c.c_float * 4)]
                + [(k, t) for name in ("source", "icc", "srgb")
                   for k, t in ((name, c.c_char_p), (name + "_len", N))]
                + [("output", c.c_void_p), ("cap", N)])


@lru_cache(maxsize=1)
def library():
    if sys.platform != "win32" or c.sizeof(c.c_void_p) != 8:
        return None
    root = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2] / "build"
    path = root / "native" / "gt23_render.dll"
    if not path.is_file():
        return None
    try:
        dll = c.CDLL(str(path))
        dll.gt23_pixels_v1.argtypes = [c.POINTER(_Pixels), N]
        dll.gt23_pixels_v1.restype = c.c_int
        return dll
    except (OSError, AttributeError):
        logging.getLogger(__name__).warning("原生库不可用，使用 Pillow", exc_info=True)
        return None


def enabled():
    return os.getenv("GT23_DISABLE_NATIVE") != "1" and library() is not None


def oriented_size(source):
    return source.size[::-1] if source.getexif().get(274) in (5, 6, 7, 8) else source.size


def _bounds(w, h, size, fit):
    if not fit:
        return 0, 0, w, h
    ratio = size[0] / size[1]
    width, height = (h * ratio, h) if w / h > ratio else (w, w / ratio)
    x, y = (w - width) / 2, (h - height) / 2
    return x, y, x + width, y + height


def _run(source, size, rotation, fit, jpeg):
    w, h = source.size
    if (not enabled() or source.mode != "RGB" or rotation % 90 or min(size) <= 0
            or not 250_000 <= w * h <= 50_000_000 or size[0] * size[1] > 50_000_000
            or max(w, h, *size) > 16000):
        return None
    if jpeg and source.format != "JPEG":
        return None
    orientation = source.getexif().get(274, 1) if jpeg else 1
    if orientation not in range(1, 9):
        return None
    for _ in range(int(rotation // 90) % 4):
        orientation = _CLOCKWISE[orientation]
    rw, rh = (h, w) if orientation >= 5 else (w, h)
    if size[0] * rh > 50_000_000:
        return None
    if jpeg:
        if not source.filename:
            return None
        # Use the same open file as the header to avoid a path replacement race.
        stream = source.fp
        if stream is None or os.fstat(stream.fileno()).st_size > _MAX_FILE:
            return None
        pos = stream.tell()
        try:
            stream.seek(0)
            data = stream.read(_MAX_FILE + 1)
        finally:
            stream.seek(pos)
        if len(data) > _MAX_FILE:
            return None
        icc = source.info.get("icc_profile") or b""
    else:
        if size == source.size or size[0] * size[1] >= w * h:
            return None
        data, icc = source.tobytes(), b""
    buf = bytearray(size[0] * size[1] * 3)
    request = _Pixels(w, h, *size, orientation, jpeg, (c.c_float * 4)(*_bounds(rw, rh, size, fit)),
                      data, len(data), icc, len(icc), SRGB, len(SRGB),
                      c.addressof(c.c_ubyte.from_buffer(buf)), len(buf))
    if library().gt23_pixels_v1(c.byref(request), c.sizeof(request)):
        return None
    return Image.frombytes("RGB", size, buf)


def decode(source, size, rotation=0, *, fit=False):
    try:
        return _run(source, size, rotation, fit, True)
    except (OSError, ValueError, TypeError, MemoryError, AttributeError, c.ArgumentError):
        return None


def resize(image, size, *, fit=False):
    """Pillow already normalised colour and orientation for non-JPEG sources."""
    try:
        result = _run(image, size, 0, fit, False)
    except (OSError, ValueError, TypeError, MemoryError, c.ArgumentError):
        result = None
    if result is not None:
        result.info = image.info.copy()
        return result
    if fit:
        return ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)
    return image.resize(size, Image.Resampling.LANCZOS)
