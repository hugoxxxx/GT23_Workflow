# gui/controllers/border_controller.py
"""
EN: Controller for border processing logic
CN: 边框处理逻辑控制器
"""

import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from core.io import native_export, saver
from core.io.batch_reader import BatchReader
from core.io.photos import EXTENSIONS
from core.metadata import MetadataHandler
from core.preset_validation import normalize
from core.renderer import FilmRenderer
from core.utils.bootstrapper import bootstrap_logos
from gui.controllers.batch_state import BatchState
from utils.config_manager import config_manager

from . import preset_store


class BorderController:
    """
    EN: Decoupled logic for batch image processing and state management
    CN: 用于批量图片处理和状态管理的解耦逻辑
    """
    def __init__(self, lang="en", log_callback=None, progress_callback=None, complete_callback=None, error_callback=None):
        self.lang = lang
        self.log_callback = log_callback
        self.progress_callback = progress_callback
        self.complete_callback = complete_callback
        self.error_callback = error_callback
        self.stop_requested = False
        
        # --- State Management (Now Encapsulated) ---
        self.state = BatchState()
        self.preview_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="preview")
        self.pending_preview = None
        self.input_folder = None
        
        # Load necessary singletons/handlers
        self.renderer = FilmRenderer()
        self.metadata_handler = MetadataHandler(layout_config='layouts.json', films_config='films.json')
        self.layout_config = self.load_layout_config()
        
        # User settings for presets (Persistence)
        self.user_settings_path = os.path.join(config_manager.config_dir, "user_presets.json")
        self.user_presets = self._load_user_presets()
        

    def log(self, msg):
        if self.log_callback:
            self.log_callback(msg)

    def request_stop(self):
        self.stop_requested = True

    # --- State & File Management ---

    def scan_folder(self, folder_path):
        """EN: Scan folder for images and update batch / CN: 扫描文件夹并更新批次"""
        if not folder_path or not os.path.exists(folder_path):
            return 0
            
        self.input_folder = folder_path
        valid_exts = EXTENSIONS
        found_files = []
        for f in os.listdir(folder_path):
            if f.lower().endswith(valid_exts):
                found_files.append(os.path.join(folder_path, f))
        
        # EN: Use stable sort to maintain order / CN: 使用稳定排序保持顺序
        found_files.sort()
        self.state.reset(found_files)
        
        return len(found_files)

    def update_batch_order(self, new_paths):
        """EN: Update current batch order / CN: 更新当前批次顺序"""
        self.state.set_paths(new_paths)

    def add_to_batch(self, paths):
        """EN: Add specific files to current batch / CN: 将特定文件添加到当前批次"""
        for p in paths:
            self.state.add_path(p)
        return len(self.state.get_paths())

    def remove_from_batch(self, path):
        """EN: Remove file from batch / CN: 从批次中移除文件"""
        self.state.remove_path(path)

    def update_image_config(self, path, params):
        """EN: Update config for a specific image / CN: 更新单张图片的配置"""
        self.state.set_config(path, params)

    def clear_all_configs(self):
        """EN: Clear all image configurations / CN: 清除所有图片配置"""
        for p in self.state.get_paths():
            self.state.set_config(p, None)

    def get_image_config(self, path):
        """EN: Get config for a specific image / CN: 获取单张图片的配置"""
        return self.state.get_config(path) or {}

    def sync_config_to_similar(self, source_path, params):
        """
        EN: Apply source params to all images in batch with same aspect ratio and rotation.
        CN: 将当前图片的配置应用到批次中具有相同宽高比和旋转角度的所有图片。
        """
        source_ratio = self.state.get_width(source_path)
        if source_ratio is None: return 0
        
        source_rotation = params.get('rotation', 0)
        sync_keys = [
            'left_px', 'right_px', 'top_px', 'bottom_px', 
            'font_scale', 'font_sub_px', 'font_v_offset', 'font_spacing',
            'font_main_path', 'font_sub_path', 'title_offsets',
            'theme', 'branding', 'camera_logo', 'auto_detect', 'film_combo', 'sync_lr',
            'target_ratio', 'framing', 'mode', 'v_offset', 'h_offset'
        ]
        sync_data = {k: params[k] for k in sync_keys if k in params}
        
        count = 0
        all_paths = self.state.get_paths()
        source_norm = os.path.normcase(os.path.normpath(source_path))
        
        for path in all_paths:
            if path == source_norm: continue
            
            target_ratio = self.state.get_width(path)
            if target_ratio is None:
                try:
                    target_ratio = self.read_aspect(path)
                except (OSError, ValueError, Image.DecompressionBombError):
                    continue
            
            if abs(target_ratio - source_ratio) < 0.05:
                target_cfg = self.state.get_config(path) or {}
                if target_cfg.get('rotation', 0) == source_rotation:
                    new_cfg = dict(target_cfg)
                    new_cfg.pop("_auto_layout", None)
                    new_cfg.update(sync_data)
                    self.state.set_config(path, new_cfg)
                    count += 1
        return count

    def update_aspect_ratio_cache(self, path, ratio):
        """EN: Cache aspect ratio for an image / CN: 缓存图片的宽高比"""
        self.state.update_width(path, ratio)

    # --- Processing Logic ---

    @staticmethod
    def _exposure_value(key, val):
        from fractions import Fraction
        try:
            number = Fraction(str(val))
            if number <= 0 or (key == "ISO" and (number > 65535 or number.denominator != 1)):
                raise ValueError
            if key == "Aperture":
                val = str(float(number))
        except (ZeroDivisionError, ValueError, OverflowError) as exc:
            raise ValueError(f"{key} 数值无效 · {val}") from exc
        return val

    def _render_data(self, path, cfg, film_list):
        if cfg.get("_auto_layout"):
            cfg = {**cfg, **(self.get_layout_from_aspect(path) or {})}
        mode = cfg.get("mode", "film")
        film = None
        if mode == "film" and not cfg.get("auto_detect", True):
            name = (cfg.get("film_combo") or "").strip()
            if name and not name.startswith("--"):
                film = dict(film_list).get(name, name)
        data = self.metadata_handler.get_data(path, is_digital_mode=mode == "digital", manual_film=film)
        edge = cfg.get("export_edge", 4500)
        data.update(camera_logo=cfg.get("camera_logo", True), export_edge=edge, quality=cfg.get("quality", 95),
                    limit_size=cfg.get("limit_size", True), keep_exif=cfg.get("keep_exif", True))
        values = {**self.get_default_layout_paddings(), **cfg}
        fields = {"left": "left_px", "right": "right_px", "top": "top_px",
                  "bottom": "bottom_px", "font_main_scale": "font_scale",
                  "font_sub_scale": "font_sub_px", "font_spacing_scale": "font_spacing"}
        for key, field in fields.items():
            margin = key in ("left", "right", "top", "bottom")
            value = float(values[field]) if margin else int(values[field])
            minimum = 1 if field in ("font_scale", "font_sub_px") else 0
            if not minimum <= value <= (4500 if margin else 1500):
                raise ValueError(f"{field} 超出可用范围")
            data["layout"][key] = value / 4500
        for key in ("font_main_path", "font_sub_path", "font_v_offset", "target_ratio", "framing", "title_offsets"):
            if key in cfg:
                data[key] = cfg[key]
        aliases = {"Lens": "LensModel", "Shutter": "ExposureTimeStr", "Aperture": "FNumber"}
        for key, val in cfg.get("exif", {}).items():
            if val not in (None, ""):
                if key in ("Shutter", "Aperture", "ISO"):
                    val = self._exposure_value(key, val)
                data[aliases.get(key, key)] = val
        theme = self.resolve_theme(cfg.get("theme", "light"))
        return cfg, data, theme

    def _render(self, path, cfg, output, film_list, index, count, span, *, source_img=None):
        """预览与导出共用参数解析，界面只传原始设置。"""
        cfg, data, theme = self._render_data(path, cfg, film_list)
        edge = data["export_edge"]
        mode = cfg.get("mode", "film")
        prefix = f"{index+1:03}_" if theme in ("macaron", "rainbow", "sakura") else ""
        image, report = self.renderer.process_image(
            path, data, output, target_long_edge=edge if output else 1200, source_img=source_img,
            manual_rotation=cfg.get("rotation", 0), theme=theme, is_pure=mode == "pure",
            use_lens_branding=cfg.get("branding", True), rainbow_index=index % 9,
            rainbow_total=count, rainbow_range=span, output_prefix=prefix,
            v_offset=cfg.get("v_offset", 0), h_offset=cfg.get("h_offset", 0))
        if image is None:
            raise RuntimeError("渲染结果为空")
        return image, report

    def _spans(self, paths, configs):
        widths = []
        for path in paths:
            ratio = self.state.get_width(path)
            if not ratio:
                try:
                    ratio = self.read_aspect(path)
                except (OSError, ValueError, Image.DecompressionBombError):
                    ratio = 1.0
            widths.append(1 / ratio if configs.get(path, {}).get("rotation", 0) % 180 else ratio)
        total = sum(widths)
        start = 0
        for width in widths:
            yield start / total, (start + width) / total
            start += width

    def read_aspect(self, path):
        with self.state.image_limit, Image.open(path) as img:
            w, h = img.size
            ratio = h / w if img.getexif().get(274) in (5, 6, 7, 8) else w / h
        self.update_aspect_ratio_cache(path, ratio)
        return ratio

    def run_batch(self, output_dir, global_cfg, film_list, snapshot=None):
        try:
            files, configs = snapshot if snapshot is not None else (
                self.state.get_paths(), self.state.get_all_configs())
            total = len(files)
            if not total:
                raise ValueError("没有待导出照片")
            os.makedirs(output_dir, exist_ok=True)
            errors, saved = [], []
            from itertools import repeat
            series = any(self.resolve_theme(configs.get(path, {}).get("theme", global_cfg.get("theme")))
                         in ("rainbow", "sakura", "macaron") for path in files)
            spans = self._spans(files, configs) if series else repeat((0, 1))

            def settings(path):
                cfg = {**global_cfg, **configs.get(path, {})}
                if global_cfg.get("exif_global"):
                    cfg["exif"] = global_cfg.get("exif", {})
                return cfg

            def candidate(cfg):
                return native_export.eligible(cfg) and self.resolve_theme(cfg.get("theme", "light")) == "light"

            def prepare_index(index):
                path = files[index]
                cfg = settings(path)
                if not candidate(cfg):
                    return None
                cfg, data, theme = self._render_data(path, cfg, film_list)
                if theme != "light" or not native_export.eligible(cfg):
                    return None
                job = native_export.prepare(self.renderer, path, data, cfg, index)
                return (job, data["quality"]) if job is not None else None

            with BatchReader(files, configs, global_cfg) as reader:
                native = native_export.NativeQueue(reader, prepare_index, lambda: self.stop_requested)
                accelerated = 0
                for i, (path, span) in enumerate(zip(files, spans)):
                    if self.stop_requested:
                        break
                    try:
                        payload = native.take(i)
                        if self.stop_requested:
                            break
                        if payload is not None:
                            dest = saver.export_path(output_dir, path)
                            name, _ = saver.save_encoded_jpeg(payload, dest)
                            accelerated += 1
                        else:
                            skip = None
                            if native.encode and i + 1 < total and candidate(settings(files[i + 1])):
                                skip = native_export.supported_image
                            with reader.source(i, allow_prefetch=native.next_job is None, skip_next=skip) as source:
                                if self.stop_requested:
                                    break
                                name, _ = self._render(path, settings(path), output_dir, film_list, i,
                                                       total, span, source_img=source)
                        saved.append(name)
                    except Exception as exc:
                        errors.append(f"{os.path.basename(path)} · {exc}")
                        self.log(errors[-1])
                    if self.progress_callback:
                        self.progress_callback(i + 1, total, os.path.basename(path))
            if self.complete_callback:
                self.complete_callback(dict(success=len(saved) == total, processed=len(saved),
                                            accelerated=accelerated,
                                            total=total, errors=errors, output_dir=output_dir,
                                            cancelled=len(saved) + len(errors) < total))
        except Exception as exc:
            if self.error_callback:
                self.error_callback(str(exc))
            else:
                raise

    def resolve_theme(self, theme_str):
        """EN: Map localized theme name to internal key / CN: 将本地化主题名映射到内部键值"""
        t_map = {
            "sakura": "sakura", "樱花粉": "sakura", "Sakura": "sakura",
            "macaron": "macaron", "马卡龙": "macaron", "Macaron": "macaron",
            "rainbow": "rainbow", "彩虹": "rainbow", "Rainbow": "rainbow",
            "frosted": "frosted", "磨砂": "frosted", "glass": "frosted",
            "slate_teal": "slate_teal", "石板青": "slate_teal", "Slate Teal": "slate_teal",
            "dark": "dark", "深色": "dark", "Dark": "dark",
            "light": "light", "浅色": "light", "Light": "light", "Default": "light"
        }
        theme_str_lower = str(theme_str).lower()
        for k, v in t_map.items():
            if k.lower() in theme_str_lower:
                return v
        return "light"

    def detect_layout_from_folder(self, folder):
        """EN: Detect best layout match for folder / CN: 为文件夹检测最匹配 of the layout"""
        try:
            valid_exts = EXTENSIONS
            files = [f for f in os.listdir(folder) if f.lower().endswith(valid_exts)]
            if not files: return None
            
            first_img = os.path.join(folder, files[0])
            aspect = self.read_aspect(first_img)
            is_portrait = aspect < 1
            layout_config = self.load_layout_config()
            best_cfg = None
            
            for name, entry in layout_config.items():
                if name == "default": continue
                r_min, r_max = entry.get("aspect_range", [0, 99])
                if is_portrait:
                    r_min, r_max = 1.0/r_max, 1.0/r_min if r_min else float("inf")
                if r_min <= aspect <= r_max:
                    best_cfg = entry.get("portrait" if is_portrait else "landscape", entry.get("all"))
                    break
            
            if best_cfg:
                return best_cfg
        except (OSError, ValueError, KeyError) as exc:
            self.log(str(exc))
        return None

    def load_layout_config(self):
        return self.metadata_handler.layout_db

    def load_film_library(self):
        from core.film_library import choices
        return choices(self.metadata_handler.films_map, self.user_presets["films"])
        
    def load_font_library(self):
        """EN: Load fonts from asset directory / CN: 从资源目录加载字体库"""
        fonts = ["LEICA-1050"]
        try:
            f_dir = self.renderer.font_dir
            if os.path.exists(f_dir):
                for f in os.listdir(f_dir):
                    if f.lower().endswith(('.ttf', '.otf', '.ttc')):
                        fonts.append(f)
            # fonts.sort() # Keep LEICA-1050 at top
        except OSError as exc:
            self.log(str(exc))
        return fonts

    def get_asset_status_msg(self, film_list_len):
        """EN: Generate unified asset status message / CN: 生成统一的资产状态消息"""
        logo_count = 0
        try:
            logo_dir = bootstrap_logos()
            if os.path.exists(logo_dir):
                logo_count = len([f for f in os.listdir(logo_dir) if f.lower().endswith(('.svg', '.png'))])
        except OSError: pass
        
        msg_film = f"CN: 已加载 {film_list_len} 种虚拟胶片资料 / EN: Loaded {film_list_len} film profiles"
        msg_logo = f"CN: 已同步 {logo_count} 款相机品牌图标 / EN: Synced {logo_count} camera logos"
        return f"{msg_film}\n{msg_logo}"

    # --- User Presets Persistence ---

    def _load_user_presets(self):
        try:
            return preset_store.load(Path(self.user_settings_path))
        except OSError as exc:
            self.log(str(exc))
            return preset_store.empty_presets()

    def _update_preset(self, group, name, value):
        try:
            self.user_presets = preset_store.update(
                Path(self.user_settings_path), self.user_presets, group, name, value
            )
        except OSError as exc:
            self.log(f"无法保存用户预设 / Cannot save preset: {exc}")
            raise

    def save_film(self, name):
        name = name.strip()
        if not name or name.startswith("--") or len(name) > 100 or not name.isprintable():
            raise ValueError("请输入 1–100 个可见字符 / Invalid film name")
        if any(name.casefold() in (label.casefold(), stock.casefold())
               for label, stock in self.load_film_library()):
            raise ValueError("胶片已存在 / Film already exists")
        self._update_preset("films", name, {})

    def delete_film(self, name):
        self._update_preset("films", name, None)

    def get_border_presets(self):
        return self.user_presets["border"]

    def add_border_preset(self, name, params):
        self._update_preset("border", name, params)

    def delete_border_preset(self, name):
        self._update_preset("border", name, None)

    def get_metadata_presets(self):
        return self.user_presets["metadata"]

    def add_metadata_preset(self, name, data):
        self._update_preset("metadata", name, data)

    def delete_metadata_preset(self, name):
        self._update_preset("metadata", name, None)

    def save_ui_state(self, path, cfg):
        """EN: Save UI DTO state into BatchState / CN: 将纯数据 DTO 存入 BatchState"""
        if not path: return
        self.state.set_config(path, cfg)

    def load_ui_state(self, path):
        """EN: Load UI state DTO from BatchState / CN: 从 BatchState 加载纯数据 DTO"""
        return self.state.get_config(path)

    def request_preview(self, path, film_list, success_callback, error_callback, share=None):
        job = self.state.get_next_job_id()
        paths = self.state.get_paths()
        cfg = {**(self.state.get_config(path) or {}), **(share or {})}
        is_series = self.resolve_theme(cfg.get("theme")) in ("rainbow", "sakura", "macaron")
        configs = self.state.get_all_configs() if is_series else {}
        if self.pending_preview:
            self.pending_preview.cancel()

        def worker():
            try:
                if not self.state.is_job_current(job):
                    return
                index = paths.index(path)
                span = (0, 1)
                if is_series:
                    span = list(self._spans(paths, configs))[index]
                image, report = self._render(path, cfg, None, film_list, index, len(paths), span)
                if self.state.is_job_current(job):
                    success_callback(image, {"total": report["total"], "render_breakdown": report}, job)
            except Exception as exc:
                if self.state.is_job_current(job):
                    error_callback(str(exc), job)

        self.pending_preview = self.preview_pool.submit(worker)

    def save_border_preset(self, name, cfg):
        """EN: Save current border settings as a preset / CN: 将当前边框设置保存为预设"""
        self.add_border_preset(name, cfg)

    def load_border_preset(self, name):
        """EN: Apply saved border preset / CN: 应用保存的边框预设"""
        presets = self.get_border_presets()
        data = presets.get(name)
        return normalize(data) if isinstance(data, dict) else None

    def save_metadata_preset(self, name, cfg):
        from copy import deepcopy
        exif = deepcopy(cfg.get("exif", {}))
        for key in ("Shutter", "Aperture", "ISO"):
            if exif.get(key):
                self._exposure_value(key, exif[key])
        data = {"exif": exif}
        for key in ("mode", "auto_detect", "film_combo"):
            if key in cfg:
                data[key] = cfg[key]
        self.add_metadata_preset(name, data)

    def load_metadata_preset(self, name):
        data = self.get_metadata_presets().get(name)
        if not isinstance(data, dict):
            return None
        if "exif" in data:
            if not isinstance(data["exif"], dict):
                return None
            clean = normalize({k: data[k] for k in ("exif", "mode", "auto_detect", "film_combo") if k in data})
            for key in ("Shutter", "Aperture", "ISO"):
                if clean["exif"].get(key):
                    try:
                        self._exposure_value(key, clean["exif"][key])
                    except (ValueError, TypeError, OverflowError):
                        return None
            return clean
        # Earlier versions saved only the camera and lens, with lowercase keys.
        return {"exif": {k: data[k.lower()] for k in ("Make", "Model", "Lens")
                         if isinstance(data.get(k.lower()), str)}}

    def get_layout_from_aspect(self, img_path):
        """EN: Reset border paddings dynamically matching aspect from layouts.json / CN: 根据 layouts.json 最佳配置动态计算边框"""
        try:
            aspect = self.state.get_width(img_path)
            if aspect is None:
                aspect = self.read_aspect(img_path)
            is_portrait = aspect < 1
            best_cfg = None
            for name, entry in self.layout_config.items():
                if name == "default": continue
                r_min, r_max = entry.get("aspect_range", [0, 99])
                if is_portrait:
                    r_min, r_max = 1.0/r_max, 1.0/r_min if r_min else float("inf")
                if r_min <= aspect <= r_max:
                    best_cfg = entry.get("portrait" if is_portrait else "landscape", entry.get("all"))
                    break
            
            if best_cfg:
                ref = 4500.0
                return {
                    "left_px": int(best_cfg.get("side_ratio", 0.04) * ref),
                    "right_px": int(best_cfg.get("side_ratio", 0.04) * ref),
                    "top_px": int(best_cfg.get("top_ratio", 0.04) * ref),
                    "bottom_px": int(best_cfg.get("bottom_ratio", 0.13) * ref),
                    "font_scale": int(best_cfg.get("font_scale", 0.032) * ref) if "font_scale" in best_cfg else 144
                }
        except Exception as e:
            self.log(f"CN: [!] 动态布局重置失败: {e}")
        return None

    def detect_layout_from_folder_as_dict(self, folder):
        """EN: Detect folder layout and assign parameters as DTO / CN: 匹配文件夹全局布局并返回 DTO 字典"""
        layout_cfg = self.detect_layout_from_folder(folder)
        if layout_cfg:
            ref = 4500.0
            side = layout_cfg.get('side_ratio', 0.04)
            return {
                'left_px': int(layout_cfg.get('left_ratio', side) * ref),
                'right_px': int(layout_cfg.get('right_ratio', side) * ref),
                'top_px': int(layout_cfg.get('top_ratio', 0.04) * ref),
                'bottom_px': int(layout_cfg.get('bottom_ratio', 0.13) * ref),
                'font_scale': int(layout_cfg.get('font_scale', 0.032) * ref)
            }
        return None

    def is_processing(self):
        """EN: Check if batch thread is active / CN: 检查批量线程是否正在运行"""
        return getattr(self, '_worker_thread', None) is not None and self._worker_thread.is_alive()

    def start_batch_processing_from_dict(self, output_dir, cfg, film_list):
        if self.is_processing():
            return
        self.stop_requested = False
        snapshot = self.state.get_paths(), self.state.get_all_configs()
        self._worker_thread = threading.Thread(target=self.run_batch,
            args=(output_dir, cfg, list(film_list), snapshot), daemon=False)
        self._worker_thread.start()

    def format_preview_specs(self, preview_w, preview_h, is_zh=True):
        """EN: Format specs / CN: 格式化预览参数"""
        final_w, final_h = preview_w, preview_h
        actual_ratio = final_w / final_h
        ratio_str = None
        for r_name, r_val in [("3:2", 3/2), ("2:3", 2/3), ("4:3", 4/3), ("3:4", 3/4), 
                             ("16:9", 16/9), ("9:16", 9/16), ("1:1", 1.0), ("4:5", 4/5), ("5:4", 5/4)]:
            if abs(actual_ratio - r_val) < 0.02:
                ratio_str = r_name
                break
        
        if not ratio_str:
            if actual_ratio >= 1:
                ratio_str = f"{actual_ratio:.2f}:1"
            else:
                ratio_str = f"1:{1/actual_ratio:.2f}"
        
        prefix = "规格: " if is_zh else "Specs: "
        return f"{prefix}{final_w} x {final_h} px ({ratio_str})"

    def format_font_overflow_warnings(self, report, is_zh=True):
        """EN: Format font overflow warnings / CN: 格式化字体溢出警告"""
        if 'render_breakdown' not in report or 'max_font_px' not in report['render_breakdown']:
            return ""
        max_info = report['render_breakdown']['max_font_px']
        main_max = max_info.get('main', 0)
        sub_max = max_info.get('sub', 0)
        
        main_overflow = max_info.get('main_overflow', False)
        sub_overflow = max_info.get('sub_overflow', False)
        v_overflow = max_info.get('v_overflow', False)
        
        warnings = []
        if main_overflow or v_overflow:
            if v_overflow:
                msg = f"⚠️ 型号压图！建议 ≤{main_max}px" if is_zh else f"⚠️ Model on photo! Max ≤{main_max}px"
            else:
                msg = f"⚠️ 型号溢出，建议 ≤{main_max}px" if is_zh else f"⚠️ Model overflow, suggest ≤{main_max}px"
            warnings.append(msg)

        if sub_overflow:
            warnings.append(f"⚠️ 参数溢出，建议 ≤{sub_max}px" if is_zh else f"⚠️ Param overflow, suggest ≤{sub_max}px")
        
        return " | ".join(warnings) if warnings else ""

    def get_default_layout_paddings(self):
        """EN: Retrieve fallback default paddings solved from layouts.json / CN: 获取由 layouts.json 兜底块解析出的默认边框参数"""
        try:
            default_entry = self.layout_config.get("default", {}).get("all", {})
            if default_entry:
                ref = 4500.0
                return {
                    "left_px": int(default_entry.get("side_ratio", 0.04) * ref),
                    "right_px": int(default_entry.get("side_ratio", 0.04) * ref),
                    "top_px": int(default_entry.get("top_ratio", 0.04) * ref),
                    "bottom_px": int(default_entry.get("bottom_ratio", 0.13) * ref),
                    "font_scale": int(default_entry.get("font_scale", 0.032) * ref),
                    "font_sub_px": int(default_entry.get("font_sub_scale", 0.0249) * ref),
                    "font_spacing": 180
                }
        except (TypeError, ValueError, AttributeError, OverflowError):
            pass
        return {
            "left_px": 180,
            "right_px": 180,
            "top_px": 180,
            "bottom_px": 585,
            "font_scale": 144,
            "font_sub_px": 112,
            "font_spacing": 180
        }
