import logging
from fractions import Fraction

from PIL import Image

from .photos import DECODE_SLOTS

try:
    import piexif
except ImportError:
    piexif = None

class ExifEditor:
    """
    EN: Responsible for metadata extraction, modification and EXIF write-back.
    CN: 负责元数据提取、修改与 EXIF 回写逻辑。
    """
    
    @staticmethod
    def build_exif_bytes(original_path, data):
        """
        EN: Extract original EXIF and patch it with manual UI overrides.
        CN: 提取原始 EXIF 并根据 UI 手动覆盖参数进行 Patch。
        """
        raw_fallback = b""
        try:
            # EN: Extract raw exif directly without full loading if possible
            # CN: 尽可能直接提取原始 EXIF 字节流作为兜底
            with DECODE_SLOTS, Image.open(original_path) as test_img:
                if test_img.format == "PNG":
                    test_img.load()
                raw_fallback = test_img.info.get("exif", b"")
                if test_img.format == "TIFF":
                    # 不把 TIFF 像素偏移、压缩及条带描述复制到 JPEG。
                    tags = test_img.getexif()
                    for tag in list(tags):
                        if tag not in (270, 271, 272, 305, 306, 315, 33432, 34665, 34853):
                            del tags[tag]
                    raw_fallback = tags.tobytes()
        except (OSError, ValueError, TypeError, SyntaxError, OverflowError) as exc:
            logging.getLogger(__name__).warning("EXIF read failed: %s", exc)

        if not piexif:
            # 无依赖时也必须去掉已应用的方向，不能把旧方向写回成品。
            tags = Image.Exif()
            if raw_fallback:
                tags.load(raw_fallback)
            tags[274] = 1
            for key, tag in (("Make", 271), ("Model", 272)):
                if data.get(key):
                    tags[tag] = str(data[key])
            return tags.tobytes()

        try:
            exif_dict = piexif.load(raw_fallback) if raw_fallback else {"0th": {}, "Exif": {}}
            exif_dict["0th"][piexif.ImageIFD.Orientation] = 1
            exif_dict["Exif"][piexif.ExifIFD.ColorSpace] = 1
            for tag in (piexif.ExifIFD.PixelXDimension, piexif.ExifIFD.PixelYDimension):
                exif_dict["Exif"].pop(tag, None)
            data = {k: v for k, v in data.items() if v not in ("Unknown", "Unknown Lens")}
            # 2. EN: Patch 0th IFD (Make, Model) / CN: 更新 0th IFD (品牌、型号)
            if data.get('Make'):
                exif_dict["0th"][piexif.ImageIFD.Make] = str(data['Make']).encode('utf-8')
            if data.get('Model'):
                exif_dict["0th"][piexif.ImageIFD.Model] = str(data['Model']).encode('utf-8')
                
            # 3. EN: Patch Exif IFD (Lens, ISO, Exposure, Aperture) / CN: 更新 Exif IFD
            if "Exif" not in exif_dict: 
                exif_dict["Exif"] = {}
                
            if data.get('LensModel'):
                exif_dict["Exif"][piexif.ExifIFD.LensModel] = str(data['LensModel']).encode('utf-8')
            
            if data.get("ISO"):
                exif_dict["Exif"][piexif.ExifIFD.ISOSpeedRatings] = int(float(data["ISO"]))
            for key, tag in (("ExposureTimeStr", piexif.ExifIFD.ExposureTime),
                             ("FNumber", piexif.ExifIFD.FNumber)):
                if data.get(key):
                    number = Fraction(str(data[key])).limit_denominator(1000000)
                    exif_dict["Exif"][tag] = (number.numerator, number.denominator)

            # EN: Cleanup thumbnail to avoid size issues / CN: 清理缩略图以减小体积并避免冲突
            if "thumbnail" in exif_dict: 
                del exif_dict["thumbnail"]

            return piexif.dump(exif_dict)
        except Exception as e:
            raise ValueError(f"无法写入 EXIF: {e}") from e
