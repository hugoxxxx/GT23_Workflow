"""仅预读下一张，排版、文件命名和写入仍由导出线程依次执行。"""
import ctypes
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from PIL import Image

from .image_loader import ImageLoader
from .photos import PHOTO_ERRORS

MIN_FREE_BYTES = 2 * 1024**3


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
        ("total_phys", ctypes.c_uint64), ("avail_phys", ctypes.c_uint64),
        ("total_page", ctypes.c_uint64), ("avail_page", ctypes.c_uint64),
        ("total_virtual", ctypes.c_uint64), ("avail_virtual", ctypes.c_uint64),
        ("avail_extended", ctypes.c_uint64),
    ]


def available_memory():
    """读取 Windows 可用物理内存。无法判断时回退到顺序读取。"""
    if os.name != "nt":
        return 0
    status = _MemoryStatus()
    status.length = ctypes.sizeof(status)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return status.avail_phys
    return 0


def signature(path):
    stat = os.stat(path)
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def _read(path, edge, rotation, skip=None):
    if not isinstance(edge, (int, float)) or not 0 < edge <= 4500:
        return None
    try:
        stamp = signature(path)
        with Image.open(path) as src:
            if src.format != "JPEG" or src.width * src.height > 50_000_000 or (skip and skip(src)):
                return None
        img, _ = ImageLoader.load_and_preprocess(path, edge, rotation, edge)
        return stamp, img
    except (*PHOTO_ERRORS, MemoryError):
        # 预读失败时由常规读取路径重试并报告错误。
        return None


class BatchReader:
    def __init__(self, paths, configs, defaults):
        self.paths = paths
        self.configs = configs
        self.defaults = defaults
        self.pending = None
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="export")

    def _args(self, index):
        path = self.paths[index]
        cfg = self.configs.get(path, {})
        return (path, cfg.get("export_edge", self.defaults.get("export_edge", 4500)),
                cfg.get("rotation", self.defaults.get("rotation", 0)))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.pool.shutdown(wait=True, cancel_futures=True)
        self.pending = None

    def has_prepared_image(self):
        """Clear deferred or failed prefetch jobs before changing backend."""
        future, self.pending = self.pending, None
        if future is None or future.result() is None:
            return False
        self.pending = future
        return True

    @contextmanager
    def source(self, index, *, allow_prefetch=True, skip_next=None):
        future, self.pending = self.pending, None
        more = allow_prefetch and index + 1 < len(self.paths)
        prepared = future.result() if future is not None else None
        if future is None and more and available_memory() >= MIN_FREE_BYTES:
            prepared = _read(*self._args(index))
        if prepared is None:
            yield None
            return
        stamp, image = prepared
        with image:
            if stamp != signature(self.paths[index]):
                yield None
                return
            if more and available_memory() >= MIN_FREE_BYTES:
                self.pending = self.pool.submit(_read, *self._args(index + 1), skip_next)
            yield image
