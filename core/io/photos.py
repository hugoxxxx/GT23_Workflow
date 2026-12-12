"""社交分享的输入格式和颜色处理。"""
import logging
from io import BytesIO
from threading import BoundedSemaphore

from PIL import Image, ImageCms, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()
# Shared by thumbnail, preview, sheet and export workers.
DECODE_SLOTS = BoundedSemaphore(2)
PHOTO_ERRORS = (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError)
EXTENSIONS = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif", ".webp", ".avif", ".bmp")
FILE_PATTERN = " ".join("*" + suffix for suffix in EXTENSIONS)
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def share_rgb(source):
    """按主图方向读取首帧，转换到 sRGB 后把透明区域合成到白底。"""
    profile = source.info.get("icc_profile")
    image = ImageOps.exif_transpose(source)
    if image.mode.startswith("I;16"):
        image = image.convert("I").point(lambda x: x * (1 / 257)).convert("L")
    alpha = None
    if image.mode in ("RGBA", "LA", "PA", "RGBa", "La") or "transparency" in image.info:
        rgba = image if image.mode == "RGBA" else image.convert("RGBA")
        alpha = rgba.getchannel("A")
        image = image.getchannel("L") if image.mode == "LA" else rgba.convert("RGB")
    elif image.mode == "P":
        image = image.convert("RGB")
    if profile:
        try:
            src = ImageCms.ImageCmsProfile(BytesIO(profile))
            image = ImageCms.profileToProfile(image, src, ImageCms.ImageCmsProfile(BytesIO(SRGB)), outputMode="RGB")
        except (ImageCms.PyCMSError, ValueError, OSError, TypeError) as exc:
            logging.getLogger(__name__).warning("无法解析 ICC，按普通 RGB 处理 · %s", exc)
    if image.mode != "RGB":
        image = image.convert("RGB")
    if alpha is not None:
        result = Image.new("RGB", image.size, "white")
        result.paste(image, mask=alpha)
        return result
    return image


class PhotoReadError(OSError):
    def __init__(self, path, cause):
        self.path = path
        super().__init__(f"{path}: {cause}")


def open_photo(path):
    try:
        with DECODE_SLOTS, Image.open(path) as source:
            return share_rgb(source)
    except PHOTO_ERRORS as exc:
        raise PhotoReadError(path, exc) from exc

def readable_headers(paths, errors):
    """Filter invalid headers lazily. Pixel data is decoded by the renderer."""
    for path in paths:
        try:
            with Image.open(path) as source:
                source.getexif()
        except PHOTO_ERRORS as exc:
            errors.append(f"{path}: {exc}")
        else:
            yield path
