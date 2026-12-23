"""预览线程只处理像素，Tk 主线程负责测量窗口和创建 PhotoImage。"""
from PIL import Image


def display_size(source, bounds):
    w, h = bounds
    scale = min(1, w / source.width, h / source.height)
    return max(1, round(source.width * scale)), max(1, round(source.height * scale))


def fit_preview(source, bounds, prepared=None):
    """窗口在渲染期间可能改变尺寸，仅复用尺寸仍匹配的本次预览。"""
    size = display_size(source, bounds)
    if size == source.size:
        return source
    if prepared is not None and prepared.size == size:
        return prepared
    return source.resize(size, Image.Resampling.LANCZOS, reducing_gap=2)
