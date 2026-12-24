"""Run from repository root with PYTHONPATH including the repository."""
import ctypes as c
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import time

from PIL import Image, ImageChops
from core.io import saver
from gui.controllers.border_controller import BorderController
import bridge


def peak():
    class Counters(c.Structure):
        _fields_ = [("size", c.c_uint32), ("faults", c.c_uint32),
                    ("peak", c.c_size_t), ("rest", c.c_size_t * 7)]
    info = Counters()
    if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1), c.byref(info), c.sizeof(info)):
        raise OSError("GetProcessMemoryInfo")
    return info.peak / 2**20


def worker(mode, theme, root):
    os.environ["GT23_DISABLE_NATIVE"] = "1"  # Keep the Pillow baseline independent.
    if theme == "prefetch":
        from core.io import batch_reader
        batch_reader.available_memory = lambda: batch_reader.MIN_FREE_BYTES
    saver.SRGB = (root / "profile").read_bytes()
    if mode != "base":
        bridge.install(mode.split("+"))
    ctrl = BorderController()
    cfg = dict(theme="light" if theme in ("batch", "prefetch") else theme, export_edge=4500, quality=95)
    random.seed(2026)
    paths = photos if theme in ("light", "batch", "prefetch") else photos[:1]
    dest = root / f"out-{os.getpid()}"
    dest.mkdir()
    start = time.perf_counter()
    cpu = time.process_time()
    if theme in ("batch", "prefetch"):
        ctrl.run_batch(str(dest), cfg, [], snapshot=([str(p) for p in paths], {}))
    else:
        for i, path in enumerate(paths):
            ctrl._render(str(path), cfg, str(dest), [], i, len(paths), (0, 1))
    elapsed = time.perf_counter() - start
    usage = 100 * (time.process_time() - cpu) / elapsed / os.cpu_count()
    result = dict(wall=elapsed, cpu=usage, peak=peak(), calls=bridge.calls)
    outputs = sorted(dest.glob("*"))
    assert len(outputs) == len(paths)
    result["hashes"] = [hashlib.sha256(p.read_bytes()).hexdigest() for p in outputs]
    for p in outputs:
        p.unlink()
    dest.rmdir()
    print(json.dumps(result))


def batches(root, theme, modes):
    records = {m: [] for m in modes}
    hashes = None
    for order in (modes, modes[::-1], modes):
        for mode in order:
            output = subprocess.check_output([sys.executable, "-B", __file__, mode, theme, str(root)])
            data = json.loads(output.splitlines()[-1])
            digest = data.pop("hashes")
            if hashes is None:
                hashes = digest
            data["equal"] = digest == hashes
            records[mode].append(data)
            print(theme, mode, data, flush=True)
    if not all(d["equal"] for items in records.values() for d in items):
        raise AssertionError(f"{theme} file contents differ")
    for mode, items in records.items():
        print("median", theme, mode, [round(statistics.median(d[k] for d in items), 3)
                                    for k in ("wall", "cpu", "peak")])


def kernels():
    bridge.install()
    with Image.open(photos[0]) as photo:
        src = photo.convert("RGB")
    canvas = Image.new("RGB", (4500, 4500))
    size = tuple(round(n * 4500 / max(src.size)) for n in src.size)
    canvas.paste(bridge.base_resize(src, size, 1))
    print(src.size, size)
    for name, args in (("resize", (src, size, 1)), ("shadow", (canvas,)),
                       ("texture", (canvas, 0.06))):
        timings = [[], [], []]
        for i in range(5):
            pair = {}
            for j in ([0, 1] if i % 2 == 0 else [1, 0]):
                func = getattr(bridge, ("base_", "")[j] + name)
                random.seed(2026)
                bridge.seconds.clear()
                start = time.perf_counter()
                pair[j] = func(*args)
                timings[j].append(1000 * (time.perf_counter() - start))
            timings[2].append(1000 * bridge.seconds[name])
            diff = ImageChops.difference(pair[0], pair[1]).getextrema()
            assert all(high == 0 for low, high in diff), diff
            del pair
        print(name, [round(statistics.median(t), 2) for t in timings], flush=True)


if __name__ == "__main__":
    photos = sorted(p for p in Path("photos_in").iterdir() if p.suffix.lower() in {".jpg", ".jpeg"})
    if not photos:
        raise SystemExit("No JPEGs in photos_in")
    if len(sys.argv) == 4:
        worker(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
    elif sys.argv[1:] in (["--batch"], ["--prefetch"]):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "profile").write_bytes(saver.SRGB)
            batches(root, sys.argv[1][2:], ["base", "resize", "resize+shadow"])
    elif len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "profile").write_bytes(saver.SRGB)
            batches(root, "light", ["base", "resize+shadow+texture", "shadow"])
            batches(root, "slate_teal", ["base", "texture"])
        kernels()
    else:
        raise SystemExit("Use no arguments, --batch or --prefetch")
