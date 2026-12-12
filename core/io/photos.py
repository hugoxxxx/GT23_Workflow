"""社交分享的输入格式和颜色处理。"""
from io import BytesIO
import logging

from PIL import Image, ImageCms, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()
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
        rgba = image.convert("RGBA")
        alpha = rgba.getchannel("A")
        image = image.getchannel("L") if image.mode == "LA" else rgba.convert("RGB")
    elif image.mode == "P":
        image = image.convert("RGB")
    if profile:
        try:
            src = ImageCms.ImageCmsProfile(BytesIO(profile))
            image = ImageCms.profileToProfile(image, src, ImageCms.ImageCmsProfile(BytesIO(SRGB)), outputMode="RGB")
        except (ImageCms.PyCMSError, ValueError, OSError, TypeError) as exc:
            logging.warning("无法解析 ICC，按普通 RGB 处理 · %s", exc)
    if image.mode != "RGB":
        image = image.convert("RGB")
    if alpha is not None:
        result = Image.new("RGB", image.size, "white")
        result.paste(image, mask=alpha)
        return result
    return image


def open_photo(path):
    with Image.open(path) as source:
        return share_rgb(source)
