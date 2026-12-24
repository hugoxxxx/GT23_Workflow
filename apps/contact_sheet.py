import logging
from concurrent.futures import CancelledError

# contact_sheet.py
import os
import sys

from core.io.photos import EXTENSIONS, PHOTO_ERRORS, PhotoReadError, readable_headers
from core.io.saver import save_jpeg
from core.metadata import MetadataHandler
from core.renderers.renderer_66 import Renderer66
from core.renderers.renderer_67 import Renderer67
from core.renderers.renderer_135 import Renderer135
from core.renderers.renderer_135hf import Renderer135HF
from core.renderers.renderer_645 import Renderer645


class ContactSheetPro:
    def __init__(self, *, preview=None):
        if preview:
            from apps.contact_preview import PreviewMetadata
            self.meta = PreviewMetadata(preview)
        else:
            self.meta = MetadataHandler()
        self.preview = preview
        self.print_cfg = self.meta.get_contact_layout("135")
        options = {}
        if preview:
            self.meta.contact_layouts = {
                key: preview.scaled_config(cfg) for key, cfg in self.meta.contact_layouts.items()
            }
            options = {"scale": preview.scale, "photo_loader": preview.open_photo, "preview": preview}
        self._options = options
        self._formats = {"66": Renderer66, "645": Renderer645, "67": Renderer67,
                         "135": Renderer135, "135HF": Renderer135HF}
        self.renderers = {} if preview else {key: cls() for key, cls in self._formats.items()}

    def run(self):
        try:
            # EN: Get working directory for photos_in/out
            # CN: 获取 photos_in/out 的工作目录
            if getattr(sys, 'frozen', False):
                working_dir = os.path.dirname(sys.executable)
            else:
                working_dir = os.getcwd()
            
            input_dir = os.path.join(working_dir, "photos_in")
            output_dir = os.path.join(working_dir, "photos_out")
            paths = sorted(os.path.join(input_dir, f) for f in os.listdir(input_dir)
                           if f.lower().endswith(EXTENSIONS))
            failures = []
            img_paths = list(readable_headers(paths, failures))
            if not img_paths:
                print("\n".join(failures) or "未找到图片 / No images found")
                return

            # 1. 胶片手动匹配与元数据预提取
            sample_data = self.meta.get_data(img_paths[0])
            user_keyword = None # 用于接力的关键字

            if not sample_data.get('Film'):
                print("EN: [?] Film not recognized, starting manual matching... | CN: [?] 无法识别胶卷，启动手动匹配...")
                user_keyword = input("EN: Enter keyword (e.g. p400) | CN: 请输入关键字 (如 p400) >>> ").strip()
                # EN: Re-extract using manual_film to get full bundle (EdgeCode/Color)
                # CN: 使用手动关键字重新提取，确保拿到匹配库后的 EdgeCode 和颜色
                sample_data = self.meta.get_data(img_paths[0], manual_film=user_keyword)

            key = self.meta.detect_batch_layout(img_paths)
            orientation = None
            if key == "645_6x8_43":
                orientation = "P" if input("645 方向 L/P [L]: ").strip().upper() == "P" else "L"
            result = self.generate(input_dir, output_dir, format=key, manual_film=user_keyword,
                                   orientation=orientation, emulsion_number=input("乳剂号 / Emulsion: ").strip(),
                                   progress_callback=print)
            if result["partial"]:
                print(result["message"])
            elif not result["success"]:
                raise ValueError(result["message"])
            return result
        except Exception as e:
            print("\n" + "="*60)
            print("CN: [!] 程序运行出错 / EN: Program Error")
            print("="*60)
            print(f"错误信息 / Error: {e}")
            print("\n详细错误信息 / Detailed Error:")
            import traceback
            traceback.print_exc()
            print("\n" + "-"*60)
            print("CN: 如果问题持续存在，请联系开发者：")
            print("EN: If the problem persists, please contact:")
            print("📧 Email: xjames007@gmail.com")
            print("-"*60)
            input("\n按回车键退出 / Press Enter to exit...")
    
    def generate(self, input_dir, output_dir, format=None, manual_film=None, emulsion_number=None, orientation=None, lang="zh", progress_callback=None, show_date=True, show_exif=True, sort_method="name", reverse=False):
        """
        EN: Pure logic function for contact sheet generation (GUI-friendly).
        CN: 底片索引生成纯逻辑函数（GUI友好）。
        
        Args:
            input_dir: Input directory path
            output_dir: Output directory path
            format: Format type ("66", "645", "67", "135" or long names like "645_6x8_43", or None for auto-detect)
            manual_film: Manual film keyword
            emulsion_number: User-provided emulsion number
            orientation: For 645 format: "L" (landscape/vertical strip) or "P" (portrait/horizontal strip)
            progress_callback: Function(message) for progress updates
            sort_method: "name" (filename) or "date" (EXIF date)
            reverse: Whether to reverse sorting order
        
        Returns:
            {
                'success': bool,
                'partial': bool,
                'errors': list[str],
                'output_paths': list[str],
                'output_path': str,
                'layout_detected': str,
                'frames_count': int,
                'message': str
            }
        """
        pages = []
        errors = []
        saved = 0
        layout_key = ""

        def _t(zh_text, en_text):
            return zh_text if lang == "zh" else en_text

        try:
            # EN: Map long format names to short renderer keys / CN: 将长格式名映射到短渲染器key
            format_map = {
                "6x6": "66",
                "6x7_4x5": "67",
                "645_6x8_43": "645",
                "135_6x9": "135",
                "135HF": "135HF",
                "PANORAMIC": "135"  # EN: Fallback panoramic to 135 / CN: 全景降级为135
            }
            
            if format and format in format_map:
                format = format_map[format]

            if progress_callback:
                progress_callback(_t("正在扫描文件...", "Scanning files..."))
            
            # EN: Get image paths / CN: 获取图片路径
            paths = (os.path.join(input_dir, name) for name in sorted(os.listdir(input_dir))
                     if name.lower().endswith(EXTENSIONS))
            preview = self.preview
            if preview:
                paths = preview.paths(paths)
            raw_imgs = (preview.cache.headers(paths, errors, preview.check) if preview
                        else list(readable_headers(paths, errors)))
            if not raw_imgs:
                raise ValueError(_t("未找到可读取的图片", "No readable images"))

            # EN: Apply sorting / CN: 执行排序
            if sort_method == "date":
                if progress_callback:
                    progress_callback(_t("正在按拍摄时间排序...", "Sorting by date..."))
                # EN: Sort by EXIF date, fallback to filename if dates are equal or missing
                # CN: 按拍摄日期排序，如果日期相同或缺失则回序至文件名
                def get_date_key(path):
                    if preview:
                        preview.check()
                    try:
                        d = self.meta.get_data(path)
                        return (d.get("DateTime", "9999:99:99 99:99:99"), path)
                    except PHOTO_ERRORS:
                        return ("9999:99:99 99:99:99", path)
                img_paths = sorted(raw_imgs, key=get_date_key, reverse=reverse)
            else:
                # EN: Default sorting by filename / CN: 默认按文件名排序
                img_paths = sorted(raw_imgs, reverse=reverse)
            if progress_callback:
                progress_callback(_t(f"找到 {len(img_paths)} 张图片", f"Found {len(img_paths)} images"))
            
            # EN: 1. Film matching and metadata extraction / CN: 1. 胶片匹配与元数据提取
            # EN: If manual_film is specified, use it directly (priority over auto-detection)
            # CN: 如果指定了手动胶片，直接使用（优先于自动识别）
            if manual_film:
                if progress_callback:
                    progress_callback(_t(f"使用手动胶片: {manual_film}", f"Using manual film: {manual_film}"))
                sample_data = self.meta.get_data(img_paths[0], manual_film=manual_film)
            else:
                # EN: Auto-detect from EXIF / CN: 从EXIF自动识别
                sample_data = self.meta.get_data(img_paths[0])
            
            # EN: 2. Layout detection / CN: 2. 画幅检测
            if format:
                layout_key = format
                if progress_callback:
                    progress_callback(_t(f"使用指定画幅: {layout_key}", f"Using specified format: {layout_key}"))
            else:
                layout_key = self.meta.detect_batch_layout(img_paths)
                # EN: Map long format names to short renderer keys / CN: 将长格式名映射到短渲染器key
                if layout_key in format_map:
                    layout_key = format_map[layout_key]
                if progress_callback:
                    progress_callback(_t(f"自动检测画幅: {layout_key}", f"Auto-detected format: {layout_key}"))

            # EN: Fallback if detection failed / CN: 检测失败回退
            if not layout_key:
                layout_key = "66"
                if progress_callback:
                    progress_callback(_t("画幅检测失败，回退为 66", "Format detection failed, fallback to 66"))

            # EN: Ensure 645 never blocks: default orientation when missing / CN: 确保 645 不阻塞：缺省方向默认 L
            if layout_key == "645" and not orientation:
                orientation = "L"
            
            cfg = self.meta.get_contact_layout(layout_key)
            if layout_key not in self.renderers:
                self.renderers[layout_key] = self._formats[layout_key](**self._options)
            renderer = self.renderers[layout_key]
            grid = self.meta.get_contact_layout(f"645_{orientation}") if layout_key == "645" else cfg
            capacity = {"66": 12, "67": 10, "135HF": 72}.get(layout_key)
            if layout_key == "135" and len(img_paths) > 36:
                capacity = len(img_paths)  # Renderer135 fits the whole roll, including the leader.
            if capacity is None:
                capacity = int(grid["cols"]) * int(grid["rows"])
            if capacity < 1:
                raise ValueError("索引页容量必须大于零")
            starts = range(0, len(img_paths), capacity)
            if preview:
                preview.check()
                page_count = len(starts)
                page = min(max(0, preview.page), page_count - 1)
                starts = [starts[page]]
            else:
                os.makedirs(output_dir, exist_ok=True)
            for start in starts:
                # EN: 3. Render canvas / CN: 3. 渲染画布
                if progress_callback:
                    progress_callback(_t("正在渲染索引页...", "Rendering contact sheet..."))

                batch = img_paths[start:start + capacity]
                if preview:
                    preview.prepare_page(batch)
                while batch:
                    # A failed decode can change the row count or even the orientation.
                    width, height = cfg.get("canvas_w", 4800), cfg.get("canvas_h", 6000)
                    options = {}
                    if layout_key == "135" and len(batch) > 36:
                        layout = renderer.long_roll_layout(len(batch), self.print_cfg)
                        if preview:
                            layout = preview.scaled_roll(layout)
                        width, height = layout.width, layout.height
                        options["layout"] = layout
                    canvas, user_emulsion = renderer.prepare_canvas(
                        width, height, emulsion_number=emulsion_number
                    )
                    suffix = f"_{len(pages)+1:03}" if len(img_paths) > capacity else ""
                    with canvas:
                        try:
                            rendered = renderer.render(
                                canvas, batch, cfg, self.meta, user_emulsion,
                                sample_data=sample_data, orientation=orientation,
                                show_date=show_date, show_exif=show_exif, **options
                            )
                        except PhotoReadError as exc:
                            if exc.path not in batch:
                                raise
                            errors.append(str(exc))
                            batch.remove(exc.path)
                            continue
                        if preview:
                            preview.check()
                            return {"image": rendered.copy(), "page": page, "count": page_count,
                                    "errors": errors}
                        dest = os.path.join(output_dir, f"ContactSheet_{layout_key}{suffix}.jpg")
                        if layout_key == "135":
                            filename, _ = save_jpeg(rendered, dest, dpi=(600, 600))
                        else:
                            filename, _ = save_jpeg(rendered, dest)
                    saved += len(batch)
                    pages.append(os.path.join(output_dir, filename))
                    break
                if not batch:
                    continue
                if progress_callback:
                    progress_callback(_t(f"已保存至 {pages[-1]}", f"Saved to {pages[-1]}"))

        except CancelledError:
            raise
        except Exception as exc:
            if self.preview:
                raise
            logging.getLogger(__name__).exception("Contact sheet failed")
            errors.append(f"{_t('错误', 'Error')}: {exc}")

        if self.preview:
            raise ValueError(errors[0] if errors else _t("无可预览照片", "No preview available"))
        message = _t("成功", "Success")
        if errors:
            message = _t(f"已保存 {len(pages)} 页，共 {saved} 张", f"Saved {len(pages)} pages, {saved} frames")
            message += "\n" + "\n".join(errors)
        return {
            "success": not errors,
            "partial": bool(pages and errors),
            "errors": errors,
            "output_path": pages[0] if pages else "",
            "output_paths": pages,
            "layout_detected": layout_key,
            "frames_count": saved,
            "message": message,
        }


if __name__ == "__main__":
    ContactSheetPro().run()
