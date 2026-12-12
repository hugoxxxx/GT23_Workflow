import os
import tempfile
from PIL import Image

class ImageSaver:
    """
    EN: Responsible for final image flattening and high-quality file saving.
    CN: 负责最终图像的合并（打平）与高质量文件保存。
    """
    
    @staticmethod
    def flatten_and_save(canvas, save_path, exif_bytes=None, quality=95, theme="light"):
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
            img_to_save.paste(canvas, mask=canvas.split()[3])
        else:
            img_to_save = canvas.convert("RGB")
            
        return save_jpeg(img_to_save, save_path, quality, exif_bytes or b"")


def save_jpeg(image, path, quality=95, exif=b""):
    """先完整编码，再独占发布。重复导出或同名输入均保留已有作品。"""
    folder = os.path.dirname(path) or "."
    stem, ext = os.path.splitext(path)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as tmp:
        staging = tmp.name
    try:
        for level in (quality, min(quality, 92)):
            image.save(staging, "JPEG", quality=level, subsampling=0, exif=exif)
            size = os.path.getsize(staging) / (1024 * 1024)
            if size <= 10:
                break
        for index in range(1, 10001):
            dest = path if index == 1 else f"{stem}_{index}{ext}"
            try:
                if os.name == "nt":
                    os.rename(staging, dest)
                else:
                    os.link(staging, dest)
                return os.path.basename(dest), size
            except FileExistsError:
                continue
        raise FileExistsError(path)
    finally:
        if os.path.exists(staging):
            os.unlink(staging)
