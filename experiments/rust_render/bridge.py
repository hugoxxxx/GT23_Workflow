"""Opt-in, process-local benchmark hooks. Never imported by the product."""
import ctypes as c
import random
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter

from PIL import Image
from core.effects.shadow import ShadowEngine
from core.effects.texture import TextureEngine

base_resize = Image.Image.resize
base_shadow = ShadowEngine.apply_pro_shadow
base_texture = TextureEngine.apply_matte_texture
seconds = Counter()
calls = Counter()
dll = None


def install(features=("resize", "shadow", "texture")):
    global dll
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    dll = c.CDLL(str(root / "gt23_lab.dll"))
    n, p, b = c.c_size_t, c.c_void_p, c.c_char_p
    dll.resize_rgb.argtypes = [b, n, n, n, p, n, n, n]
    dll.shadow_alpha.argtypes = [p, n, n, n, n, c.c_float]
    dll.texture_rgb.argtypes = [b, n, n, n, p, n, b, n, c.c_float]
    Image.Image.resize = resize if "resize" in features else base_resize
    ShadowEngine.apply_pro_shadow = staticmethod(shadow if "shadow" in features else base_shadow)
    TextureEngine.apply_matte_texture = staticmethod(texture if "texture" in features else base_texture)


def run(name, func, *args):
    start = perf_counter()
    code = func(*args)
    seconds[name] += perf_counter() - start
    calls[name] += 1
    if code:
        raise ValueError(f"{name} rejected input")


def output(size, channels):
    buf = bytearray(size[0] * size[1] * channels)
    return buf, c.addressof(c.c_ubyte.from_buffer(buf))


def resize(self, size, resample=None, box=None, reducing_gap=None):
    if (self.mode != "RGB" or resample != Image.Resampling.LANCZOS or box is not None
            or reducing_gap is not None or min(size) < 1
            or size[0] >= self.width or size[1] >= self.height):
        return base_resize(self, size, resample, box, reducing_gap)
    src = self.tobytes()
    buf, ptr = output(size, 3)
    run("resize", dll.resize_rgb, src, len(src), *self.size, ptr, len(buf), *size)
    result = Image.frombytes("RGB", size, buf)
    result.info = self.info.copy()
    return result


def shadow(canvas, radius=20, shadow_margin=80):
    size = canvas.width + shadow_margin, canvas.height + shadow_margin
    buf, ptr = output(size, 1)
    run("shadow", dll.shadow_alpha, ptr, len(buf), *canvas.size, shadow_margin, radius)
    result = Image.new("RGBA", size)
    result.putalpha(Image.frombuffer("L", size, buf, "raw", "L", 0, 1))
    rgba = canvas.convert("RGBA")
    result.paste(rgba, (shadow_margin // 2,) * 2, rgba)
    return result


def texture(canvas, intensity=0.03):
    tile = bytes(random.randint(110, 145) for _ in range(65536))
    src = (canvas if canvas.mode == "RGB" else canvas.convert("RGB")).tobytes()
    buf, ptr = output(canvas.size, 3)
    run("texture", dll.texture_rgb, src, len(src), *canvas.size, ptr, len(buf),
        tile, len(tile), intensity)
    return Image.frombytes("RGB", canvas.size, buf)
