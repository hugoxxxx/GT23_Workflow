import os
import tempfile

from PIL import Image

from .photos import SRGB


def export_path(folder, source, prefix=""):
    name = f"{prefix}GT_{os.path.basename(source)}"
    if not name.lower().endswith(".jpg"):
        name = os.path.splitext(name)[0] + ".jpg"
    return os.path.join(folder, name)


class ImageSaver:
    """
    EN: Responsible for final image flattening and high-quality file saving.
    CN: 负责最终图像的合并（打平）与高质量文件保存。
    """
    
    @staticmethod
    def flatten_and_save(canvas, save_path, exif_bytes=None, quality=95, theme="light", limit=True):
        """
        EN: Flattens RGBA canvas to RGB based on theme and saves to disk.
        CN: 根据主题将 RGBA 画布打平并保存。
        """
        # 1. EN: Determine background color based on theme
        # CN: 根据主题确定打平后的背景色（防止阴影出现白边/黑边 artifacts）
        if theme in ["dark", "slate_teal"]:
            bg_color = (0, 0, 0)
        elif theme == "sakura":
            bg_color = (255, 245, 247)
        else:
            bg_color = (255, 255, 255)

        # 2. EN: Flatten Alpha / CN: 复合 Alpha 通道
        if canvas.mode == "RGBA":
            img_to_save = Image.new("RGB", canvas.size, bg_color)
            img_to_save.paste(canvas, mask=canvas.getchannel("A"))
        else:
            img_to_save = canvas.convert("RGB")
            
        return save_jpeg(img_to_save, save_path, quality, exif_bytes or b"", limit)


def save_jpeg(image, path, quality=95, exif=b"", limit=True, *, dpi=None):
    """先完整编码，再独占发布。重复导出或同名输入均保留已有作品。"""
    def write(staging):
        # 保持画幅、照片尺寸及元数据，只有超限时才降低质量。
        options = {"dpi": dpi} if dpi is not None else {}

        def encode(level):
            image.save(staging, "JPEG", quality=level, subsampling=0, exif=exif, icc_profile=SRGB, **options)
            return os.path.getsize(staging)

        size = encode(quality)
        if limit and size > 10_000_000:
            low, high = 1, quality - 1
            best = 0
            while low <= high:
                mid = (low + high) // 2
                if encode(mid) <= 10_000_000:
                    best, low = mid, mid + 1
                else:
                    high = mid - 1
            if not best:
                raise ValueError("无法压到 10 MB 以内，请降低尺寸或关闭大小限制")
            size = encode(best)
        return size

    return _publish(path, write)


def save_encoded_jpeg(payload, path):
    """与 Pillow 共用临时文件、冲突处理和原子发布。"""
    def write(staging):
        with open(staging, "wb") as stream:
            return stream.write(payload)

    return _publish(path, write)


def _publish(path, write):
    folder = os.path.dirname(path) or "."
    stem, ext = os.path.splitext(path)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        staging = tmp.name
    try:
        size = write(staging)
        for index in range(1, 10001):
            dest = path if index == 1 else f"{stem}_{index}{ext}"
            try:
                if os.name == "nt":
                    os.rename(staging, dest)
                else:
                    os.link(staging, dest)
                return os.path.basename(dest), size / (1024 * 1024)
            except FileExistsError:
                continue
        raise FileExistsError(path)
    finally:
        if os.path.exists(staging):
            os.unlink(staging)
