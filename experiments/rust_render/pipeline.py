"""Benchmark the default light JPEG preset only, in a private output folder."""
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from PIL import Image
from core.io import batch_reader, saver
from core.renderer import ExifEditor, LayoutCalculator
from gui.controllers.border_controller import BorderController
from bench import peak

N = c.c_size_t
CAP = 10_000_000


class Job(c.Structure):
    _fields_ = ([(name, N) for name in "w h ow oh cw ch x y".split()]
                + [(name, typ) for blob in "jpeg icc srgb footer exif".split()
                   for name, typ in ((blob, c.c_char_p), (blob + "_size", N))]
                + [("out", c.c_void_p), ("cap", N), ("written", N), ("ms", c.c_double * 5)])


def load():
    folder = Path(sys.prefix) / "Library" / "bin"
    with os.add_dll_directory(str(folder)):
        lib = c.CDLL(str(Path(__file__).with_name("pipeline.dll").resolve()))
    lib.light_jpeg.argtypes = [c.POINTER(Job)]
    lib.light_jpeg.restype = c.c_int
    return lib


def prepare(renderer, img_path, data, output_dir, **kw):
    with Image.open(img_path) as im:
        w, h = im.size
        if (im.format != "JPEG" or im.mode != "RGB" or im.getexif().get(274, 1) != 1
                or not im.info.get("icc_profile") or not 4500 < max(w, h) <= 10000
                or w * h > 50_000_000):
            raise ValueError("Expected normal RGB JPEG with ICC, 4501-10000 px, <=50 MP")
        icc = im.info["icc_profile"]
    scale = 4500 / max(w, h)
    ow, oh = round(w * scale), round(h * scale)
    data = dict(data, _output_photo=(ow, oh), _shadow=80, _editable_titles=False,
                use_lens_branding=True)
    ctx = renderer._prepare_context(img_path, data, "light", 0)
    layout = LayoutCalculator.calculate_layout(ow, oh, ctx["data"], ctx["data"].get("layout", {}),
                                                0, 0, font_resolver=renderer.font_resolver)
    if layout["geometry"]["crop"] or ctx["is_sprocket"] or layout["geometry"]["shadow"] != 80:
        raise ValueError("Only uncropped classic light layout supported")
    cw, ch = layout["new_w"], layout["new_h"]
    x, y = layout["side_pad_left"], layout["top_pad"]
    canvas = Image.new("RGB", (cw, ch), "white")
    if layout["bottom_splice"] > 0:
        renderer._apply_typography(canvas, ctx, layout, {})
    footer = canvas.crop((0, y + oh + 1, cw, ch)).tobytes()
    del canvas
    exif = ExifEditor.build_exif_bytes(img_path, ctx["data"])
    inputs = (Path(img_path).read_bytes(), icc, saver.SRGB, footer, exif)
    return Job(w, h, ow, oh, cw, ch, x, y, *(v for b in inputs for v in (b, len(b)))), {}


def execute(lib, job, path):
    buf = bytearray(CAP)
    job.out = c.addressof(c.c_ubyte.from_buffer(buf))
    job.cap = CAP
    rc = lib.light_jpeg(c.byref(job))
    if rc:
        raise RuntimeError(f"Rust stage {rc} failed (9 includes JPEG >10 MB)")
    with path.open("xb") as stream:
        stream.write(memoryview(buf)[:job.written])
    return list(job.ms)


def inputs(folder):
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg"))


def worker(root, mode):
    os.environ["GT23_DISABLE_NATIVE"] = "1"  # Keep the Pillow baseline independent.
    paths = inputs(root / "roll" if os.getenv("GT23_ROLL") == "1" else Path("photos_in"))
    if os.getenv("GT23_FIRST_ONLY") == "1":
        paths = paths[:1]
    if not paths:
        raise ValueError("No JPEG files")
    if mode not in {"base", "rust", "prefetch", "partial", "python2", "rust2"}:
        raise ValueError("Unknown mode")
    dest = root / mode
    dest.mkdir()
    saver.SRGB = (root / "profile").read_bytes()
    ctrl = BorderController()
    cfg = dict(theme="light", export_edge=4500, quality=95)
    native = mode.startswith("rust")
    if native:
        lib = load()
        renderer = ctrl.renderer
        renderer.process_image = lambda *a, **kw: prepare(renderer, *a, **kw)
    if mode == "partial":
        import bridge
        bridge.install(("resize", "shadow"))
    start = time.perf_counter()
    cpu = time.process_time()
    stages = []
    if mode == "python2":
        def export(item):
            i, p = item
            BorderController()._render(str(p), cfg, str(dest), [], i, len(paths), (0, 1))

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(export, enumerate(paths)))
    elif mode in ("prefetch", "partial"):
        batch_reader.available_memory = lambda: batch_reader.MIN_FREE_BYTES
        ctrl.run_batch(str(dest), cfg, [], snapshot=([str(p) for p in paths], {}))
    else:
        pending = []
        with ThreadPoolExecutor(max_workers=2) as pool:
            for i, p in enumerate(paths):
                if mode == "rust2" and len(pending) == 2:
                    stages.append(pending.pop(0).result())
                obj, _ = ctrl._render(str(p), cfg, str(dest), [], i, len(paths), (0, 1))
                if native:
                    out = dest / ("GT_" + p.name)
                    if mode == "rust2":
                        pending.append(pool.submit(execute, lib, obj, out))
                    else:
                        stages.append(execute(lib, obj, out))
            stages.extend(f.result() for f in pending)
    elapsed = time.perf_counter() - start
    result = dict(wall=elapsed, cpu=100*(time.process_time()-cpu)/elapsed/os.cpu_count(),
                  peak=peak(), stages=[round(sum(v)) for v in zip(*stages)])
    files = sorted(dest.iterdir())
    if len(files) != len(paths):
        raise RuntimeError("Incomplete export")
    result["hashes"] = [hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
    print(json.dumps(result))


def compare():
    modes = ["base", "rust", "prefetch", "partial", "python2", "rust2"]
    if os.getenv("GT23_FIRST_ONLY") == "1":
        modes = ["base", "rust"]
    roll = os.getenv("GT23_ROLL") == "1"
    if roll:
        if os.getenv("GT23_FIRST_ONLY") == "1":
            raise ValueError("Choose one input size")
        modes = ["prefetch", "rust2"]
    stats = {m: [] for m in modes}
    with tempfile.TemporaryDirectory() as folder:
        profile = saver.SRGB
        reference = None
        for i in range(1 if roll else 3):
            root = Path(folder) / str(i)
            root.mkdir()
            if roll:
                originals = inputs(Path("photos_in"))
                if not originals:
                    raise ValueError("No JPEG files")
                (root / "roll").mkdir()
                for j in range(36):
                    shutil.copy2(originals[j % len(originals)], root / "roll" / f"{j:02}.jpg")
            (root / "profile").write_bytes(profile)
            for m in modes[::(-1 if i % 2 else 1)]:
                raw = subprocess.check_output([sys.executable, "-B", __file__, str(root), m])
                data = json.loads(raw.splitlines()[-1])
                hashes = data.pop("hashes")
                if reference is None:
                    reference = hashes
                if hashes != reference:
                    raise AssertionError((m, [a == b for a, b in zip(hashes, reference)]))
                stats[m].append(data)
                print(m, data, flush=True)
    for m, items in stats.items():
        print(m, [round(statistics.median(d[k] for d in items), 3)
                  for k in ("wall", "cpu", "peak")])


if __name__ == "__main__":
    if len(sys.argv) == 1:
        compare()
    else:
        worker(Path(sys.argv[1]), sys.argv[2])
