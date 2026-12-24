import time

from PIL import Image

from . import native_pixels
from .photos import DECODE_SLOTS, share_rgb


class ImageLoader:
    """
    EN: Responsible for image loading, rotation handling, and smart resizing.
    CN: 负责图片加载、旋转处理及智能缩放逻辑。
    """
    
    @staticmethod
    def load_and_preprocess(img_path, target_long_edge=4500, manual_rotation=0, export_edge=4500):
        """
        EN: Loads an image, applies EXIF orientation and manual rotation, then resizes.
        CN: 加载图片，处理 EXIF 翻转、手动旋转并进行智能缩放。
        """
        timings = {}
        t_start = time.perf_counter()
        
        # 1. EN: Load Image / CN: 加载图片
        with DECODE_SLOTS:
            with Image.open(img_path) as source:
                original_w, original_h = source.size
                if source.getexif().get(274) in (5, 6, 7, 8):
                    original_w, original_h = original_h, original_w
                if manual_rotation % 180:
                    original_w, original_h = original_h, original_w
                long_edge = max(original_w, original_h)
                ratio = (target_long_edge or long_edge) / long_edge
                export_edge = export_edge or long_edge
                timings["output_photo"] = (max(1, round(original_w * export_edge / long_edge)),
                                           max(1, round(original_h * export_edge / long_edge)))
                if target_long_edge and target_long_edge <= 1200 and source.format == "JPEG":
                    source.draft(source.mode, (target_long_edge * 2, target_long_edge * 2))
                size = (max(1, round(original_w * ratio)), max(1, round(original_h * ratio)))
                preview = target_long_edge and target_long_edge <= 1200
                if not preview:
                    native = native_pixels.decode(source, size, manual_rotation)
                    if native is not None:
                        timings.update(load_rotate=time.perf_counter() - t_start, resize=0.0,
                                       native_pixels=True)
                        return native, timings
                img = share_rgb(source)

            # 4. EN: Apply manual rotation (0, 90, 180, 270) / CN: 应用手动旋转
            if manual_rotation != 0:
                # EN: Negative sign for counter-clockwise consistency with GUI
                # CN: 使用负值以匹配 GUI 的逆时针旋转逻辑
                img = img.rotate(-manual_rotation, expand=True)

            timings['load_rotate'] = time.perf_counter() - t_start

            # 6. EN: Smart Resize / CN: 智能缩放
            t_resize_start = time.perf_counter()
            if img.size != size:
                img = img.resize(size, Image.Resampling.BILINEAR) if preview else native_pixels.resize(img, size)
            timings['resize'] = time.perf_counter() - t_resize_start

        return img, timings

    @staticmethod
    def smart_resize(img, target):
        """
        EN: Resizes image based on target long edge with quality-aware algorithms.
        CN: 根据目标长边选择缩放算法（预览用 BILINEAR，正式用 LANCZOS）。
        """
        w, h = img.size
        if max(w, h) == target:
            return img
            
        scale = target / max(w, h)
        
        # EN: Use BILINEAR for fast preview, LANCZOS for high-quality production
        # CN: 预览使用 BILINEAR 加速，正式输出使用 LANCZOS 保证质量
        algo = Image.Resampling.BILINEAR if target <= 1200 else Image.Resampling.LANCZOS
        
        new_w = int(w * scale)
        new_h = int(h * scale)
        
        return img.resize((new_w, new_h), algo)
