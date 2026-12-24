import concurrent.futures

# gui/panels/border_panel.py
import os
import platform
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, simpledialog

import ttkbootstrap as ttk
from PIL import ImageTk
from ttkbootstrap.constants import *

from core.io.photos import FILE_PATTERN
from core.preset_validation import title_offsets
from gui import palette
from gui.components import AestheticGroup, ExifGroup, SettingsGroup, ThumbnailStrip
from gui.components.composition import Composition
from gui.components.dispatch import Dispatcher
from gui.components.film_controls import FilmControls
from gui.components.preview_image import display_size, fit_preview
from gui.components.share_options import ShareOptions
from gui.components.split_view import ResizeTimer, SplitView
from gui.controllers.border_controller import BorderController
from gui.display import px


class BorderPanel:
    """
    EN: Border Tool GUI panel
    CN: 边框工具图形界面面板
    """
    
    def __init__(self, parent, lang="en"):
        """
        Args:
            parent: Parent widget / 父部件
            lang: UI language ("zh" or "en") / 界面语言（"zh" 或 "en"）
        """
        self.parent = parent
        self.ui = Dispatcher(parent)
        self.current_image_path = None
        self.preview_after_id = None # EN: Debounce timer ID / CN: 防抖计时器 ID
        self.film_list = []
        self.lang = lang
        
        # EN: Concurrency management (#20) / CN: 并发管理
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        
        # EN: Controller for decoupled logic / CN: 用于逻辑解耦的控制器
        self.controller = BorderController(
            lang=self.lang,
            log_callback=lambda *a: self.ui.post(self.log, *a),
            progress_callback=lambda *a: self.ui.post(self._process_feedback, *a),
            complete_callback=lambda *a: self.ui.post(self.on_processing_complete, *a),
            error_callback=lambda *a: self.ui.post(self.on_processing_error, *a)
        )
        
        defaults = self.controller.get_default_layout_paddings()
        
        # --- State Variables Consolidation ---
        self.mode_var = tk.StringVar(value="film")
        self.input_folder_var = tk.StringVar()
        self.output_folder_var = tk.StringVar()
        
        self.left_px_var = tk.StringVar(value=str(defaults["left_px"]))
        self.right_px_var = tk.StringVar(value=str(defaults["right_px"]))
        self.top_px_var = tk.StringVar(value=str(defaults["top_px"]))
        self.bottom_px_var = tk.StringVar(value=str(defaults["bottom_px"]))
        
        self.font_scale_var = tk.StringVar(value=str(defaults["font_scale"]))
        self.font_sub_px_var = tk.StringVar(value=str(defaults["font_sub_px"]))
        self.font_offset_px_var = tk.StringVar(value="0")
        self.font_main_path_var = tk.StringVar(value="Default")
        self.font_sub_path_var = tk.StringVar(value="Default")
        self.font_spacing_var = tk.StringVar(value=str(defaults["font_spacing"]))
        
        self.v_offset_var = tk.IntVar(value=0)
        self.h_offset_var = tk.IntVar(value=0)
        
        self.framing_var = tk.StringVar(value="fit")
        self.target_ratio_var = tk.StringVar(value="Original")
        self.theme_var = tk.StringVar(value="light")
        self.auto_detect_var = tk.BooleanVar(value=True)
        self.rotation_var = tk.IntVar(value=0)
        self.sync_lr_var = tk.BooleanVar(value=True)
        self.title_offsets = {}
        self.camera_logo_var = tk.BooleanVar(value=True)
        self.use_lens_branding_var = tk.BooleanVar(value=True)
        
        self.v_offset_var.trace_add("write", lambda *a: self._force_int(self.v_offset_var))
        self.h_offset_var.trace_add("write", lambda *a: self._force_int(self.h_offset_var))
        
        self.exif_global_var = tk.BooleanVar(value=False)
        self.exif_make_var = tk.StringVar()
        self.exif_model_var = tk.StringVar()
        self.exif_lens_var = tk.StringVar()
        self.exif_shutter_var = tk.StringVar()
        self.exif_aperture_var = tk.StringVar()
        self.exif_iso_var = tk.StringVar()
        
        self.show_make_var = tk.IntVar(value=1)
        self.show_model_var = tk.IntVar(value=1)
        self.show_shutter_var = tk.IntVar(value=1)
        self.show_aperture_var = tk.IntVar(value=1)
        self.show_iso_var = tk.IntVar(value=1)
        self.show_lens_var = tk.IntVar(value=1)
        
        self._is_syncing_lr = False
        self.setup_ui()
        self.load_film_library()
        self.load_font_library()

        # EN: Auto-load photos_in if exists / CN: 自动加载 photos_in 文件夹（如果存在）
        self.initial_cfg = self._get_config_from_ui()
        self.parent.bind("<Destroy>", self._shutdown, add="+")
        base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.getcwd()
        default_in = os.path.join(base, "photos_in")
        if os.path.exists(default_in):
            self.input_folder_var.set(default_in)
            self.refresh_input_folder()
            
        # EN: Initial load of preset lists / CN: 初始加载预设列表
        self.refresh_preset_lists()

    def setup_ui(self):
        """
        EN: Setup user interface
        CN: 设置用户界面
        """
        # EN: Create Two-Column Layout Container using PanedWindow / CN: 使用可拖动的 PanedWindow 创建双栏布局容器
        self.main_container = SplitView(self.parent)
        self.main_container.pack(fill=BOTH, expand=YES, padx=4, pady=4)
        
        # EN: Left panel for scrollable settings and pinned bottom button / CN: 固定宽度的左侧容器
        self.left_panel = ttk.Frame(self.main_container, width=px(self.parent, 488))
        self.left_panel.pack_propagate(False)
        self.main_container.add(self.left_panel, weight=0)
        
        # Bottom actions in left side
        self.bottom_left_frame = ttk.Frame(self.left_panel)
        self.bottom_left_frame.pack(side=BOTTOM, fill=X, pady=(10, 0))
        
        # Scrolled settings area inside the remaining left space
        from ttkbootstrap.widgets.scrolled import ScrolledFrame
        self.nav = ttk.Frame(self.left_panel)
        self.nav.pack(fill=X, pady=(0, 8))
        self.section = tk.IntVar(value=0)
        self.tabs = []
        for i in range(3):
            tab = ttk.Radiobutton(self.nav, variable=self.section, value=i,
                command=self._show_section, bootstyle="primary-outline-toolbutton")
            tab.pack(side=LEFT, fill=X, expand=True, padx=1)
            self.tabs.append(tab)
        self.left_scrolled = ScrolledFrame(self.left_panel, autohide=True)
        self.left_scrolled.pack(side=TOP, fill=BOTH, expand=YES)
        self.left_frame = self.left_scrolled # Directly use ScrolledFrame as parent
        
        self.right_frame = ttk.Frame(self.main_container)
        self.main_container.add(self.right_frame, weight=1) # weight=1 allows it to expand
        
        # EN: Mode selection / CN: 模式选择
        mode_text = "工作模式" if self.lang == "zh" else "Working Mode"
        self.mode_frame = ttk.Labelframe(self.left_frame, text=mode_text, padding=10)
        self.mode_frame.pack(fill=X, pady=(0, 10))
        
        self.mode_var.set("film")
        film_text = "胶片项目" if self.lang == "zh" else "Film Project"
        digital_text = "数码项目" if self.lang == "zh" else "Digital Project"
        self.film_radio = ttk.Radiobutton(self.mode_frame, text=film_text, variable=self.mode_var, 
                       value="film", command=self.on_mode_changed, bootstyle="primary")
        self.film_radio.pack(side=LEFT, padx=10)
        self.digital_radio = ttk.Radiobutton(self.mode_frame, text=digital_text, variable=self.mode_var, 
                       value="digital", command=self.on_mode_changed, bootstyle="primary")
        self.digital_radio.pack(side=LEFT, padx=10)
        
        pure_text = "纯净模式" if self.lang == "zh" else "Pure Mode"
        self.pure_radio = ttk.Radiobutton(self.mode_frame, text=pure_text, variable=self.mode_var, 
                       value="pure", command=self.on_mode_changed, bootstyle="primary")
        self.pure_radio.pack(side=LEFT)
        
        # EN: Input folder / CN: 输入文件夹
        folder_text = "输入文件夹" if self.lang == "zh" else "Input Folder"
        self.folder_frame = ttk.Labelframe(self.left_frame, text=folder_text, padding=10)
        self.folder_frame.pack(fill=X, pady=(0, 10))
        
        input_row = ttk.Frame(self.folder_frame)
        input_row.pack(fill=X, pady=(0, 5))
        
        # self.input_folder_var initialized at top
        ttk.Entry(input_row, textvariable=self.input_folder_var, state="readonly").pack(side=LEFT, fill=X, expand=YES, padx=(0, 5))
        refresh_text = "刷新" if self.lang == "zh" else "Refresh"
        self.refresh_button = ttk.Button(input_row, text=refresh_text, command=self.refresh_input_folder, bootstyle="dark-outline", width=8)
        self.refresh_button.pack(side=RIGHT, padx=(2, 5))
        browse_text = "浏览" if self.lang == "zh" else "Browse"
        self.browse_button = ttk.Button(input_row, text=browse_text, command=self.select_input_folder, bootstyle="dark-outline")
        self.browse_button.pack(side=RIGHT)
        
        no_folder_text = "未选择文件夹" if self.lang == "zh" else "No folder selected"
        self.file_count_label = ttk.Label(self.folder_frame, text=no_folder_text, foreground="gray")
        self.file_count_label.pack(anchor=W)

        # EN: Output folder / CN: 输出文件夹
        out_text = "输出文件夹" if self.lang == "zh" else "Output Folder"
        self.out_frame = ttk.Labelframe(self.left_frame, text=out_text, padding=10)
        self.out_frame.pack(fill=X, pady=(0, 10))
        
        out_row = ttk.Frame(self.out_frame)
        out_row.pack(fill=X)
        
        ttk.Entry(out_row, textvariable=self.output_folder_var, state="readonly").pack(side=LEFT, fill=X, expand=YES, padx=(0, 5))
        self.out_browse_btn = ttk.Button(out_row, text=browse_text, command=self.select_output_folder, bootstyle="dark-outline")
        self.out_browse_btn.pack(side=RIGHT)
        self.share = ShareOptions(self.left_frame, self.lang, self.on_params_changed)

        # EN: Initialize default output / CN: 初始化默认输出路径
        working_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.getcwd()
        self.output_folder_var.set(os.path.join(working_dir, "photos_out"))

        self.left_px_var.trace_add('write', lambda *args: self._sync_lr(self.left_px_var, self.right_px_var))
        self.right_px_var.trace_add('write', lambda *args: self._sync_lr(self.right_px_var, self.left_px_var))
        
        # EN: Only dropdowns and Booleans trigger immediate redraw
        # CN: 仅下拉框与布尔开关触发立即重绘，输入框改为失焦/回车重绘
        self.theme_var.trace('w', lambda *args: self.on_params_changed())
        self.target_ratio_var.trace('w', self._on_ratio_changed_aesthetic)
        self.use_lens_branding_var.trace('w', lambda *args: self.on_params_changed())
        self.auto_detect_var.trace('w', lambda *args: self.on_params_changed())
        
        # EN: Film selection / CN: 胶片选择
        film_selection_text = "胶片选择" if self.lang == "zh" else "Film Selection"
        self.film_selection_frame = ttk.Labelframe(self.left_frame, text=film_selection_text, padding=10)
        self.film_selection_frame.pack(fill=X, pady=(0, 10))
        
        # self.auto_detect_var initialized earlier to prevent trace crash
        auto_detect_text = "自动识别胶片（从EXIF）" if self.lang == "zh" else "Auto Detect from EXIF"
        actions = ttk.Frame(self.film_selection_frame)
        actions.pack(fill=X, pady=(0, 5))
        self.film_controls = FilmControls(actions, self)
        self.film_controls.pack(side=RIGHT)
        self.auto_detect_check = ttk.Checkbutton(actions, text=auto_detect_text,
                       variable=self.auto_detect_var, command=self.on_auto_detect_changed, 
                       bootstyle="round-toggle")
        self.auto_detect_check.pack(side=LEFT)
        
        film_row = ttk.Frame(self.film_selection_frame)
        film_row.pack(fill=X)
        manual_text = "手动选择:" if self.lang == "zh" else "Manual Select:"
        self.manual_label = ttk.Label(film_row, text=manual_text)
        self.manual_label.pack(side=LEFT, padx=(0, 10))
        self.film_combo = ttk.Combobox(film_row, state="disabled", width=10)
        self.film_combo.pack(side=LEFT, fill=X, expand=YES)
        self.film_combo.bind("<<ComboboxSelected>>", lambda e: self.on_params_changed())
        self.film_combo.bind("<FocusOut>", lambda e: self.on_params_changed())
        self.film_combo.bind("<Return>", lambda e: self.on_params_changed())

        # EN: Composition & Style / CN: 构图与风格
        aesthetic_vars = {
            "target_ratio": self.target_ratio_var,
            "theme": self.theme_var
        }
        self.aesthetic_group = AestheticGroup(self.left_frame, lang=self.lang,
                                             on_change=self.on_params_changed,
                                             vars=aesthetic_vars,
                                             on_save_preset=self.on_save_border_preset,
                                             on_delete_preset=self.on_delete_border_preset,
                                             on_apply_preset=self.on_apply_border_preset)
        self.aesthetic_group.pack(fill=X, pady=(0, 10))

        # EN: Advanced settings (border parameters) / CN: 高级设置（边框参数）
        settings_vars = {
            "left": self.left_px_var, "right": self.right_px_var,
            "top": self.top_px_var, "bottom": self.bottom_px_var,
            "font": self.font_scale_var, "font_sub": self.font_sub_px_var,
            "font_offset": self.font_offset_px_var,
            "theme": self.theme_var,
            "camera_logo": self.camera_logo_var,
            "branding": self.use_lens_branding_var,
            "sync_lr": self.sync_lr_var,
            "target_ratio": self.target_ratio_var,
            "v_offset": self.v_offset_var,
            "h_offset": self.h_offset_var,
            "font_main_path": self.font_main_path_var,
            "font_sub_path": self.font_sub_path_var,
            "font_spacing": self.font_spacing_var,
        }
        self.settings_group = SettingsGroup(self.left_frame, lang=self.lang, 
                                           on_change=self.on_params_changed,
                                           on_sync_similar=self.on_sync_similar_click,
                                           vars=settings_vars)
        self.settings_group.pack(fill=X, pady=(0, 10))
        
        # EN: Overflow warning label / CN: 溢出提醒标签
        self.overflow_warning_label = ttk.Label(self.left_frame, text="", bootstyle="danger")
        self.overflow_warning_label.pack(fill=X, pady=(0, 5))

        # EN: Manual EXIF Overrides / CN: 手动 EXIF 覆盖
        exif_vars = {
            "make": self.exif_make_var, "model": self.exif_model_var,
            "shutter": self.exif_shutter_var, "aperture": self.exif_aperture_var,
            "iso": self.exif_iso_var, "lens": self.exif_lens_var
        }
        show_vars = {
            "make": self.show_make_var, "model": self.show_model_var,
            "shutter": self.show_shutter_var, "aperture": self.show_aperture_var,
            "iso": self.show_iso_var, "lens": self.show_lens_var
        }
        self.exif_group = ExifGroup(self.left_frame, lang=self.lang, 
                                   on_change=self.on_params_changed,
                                   exif_vars=exif_vars, 
                                   show_vars=show_vars,
                                   global_sync_var=self.exif_global_var,
                                   on_save_favorite=self.on_save_metadata_preset,
                                   on_apply_favorite=self.on_apply_metadata_preset,
                                   on_delete_favorite=self.on_delete_metadata_preset)
        self.exif_group.pack(fill=X, pady=(0, 10))

        # EN: Process button / CN: 处理按钮 (Pinned to left frame bottom)
        process_text = "导出全部" if self.lang == "zh" else "Export all"
        self.process_button = ttk.Button(self.bottom_left_frame, text=process_text, 
                                         command=self.on_process_click, bootstyle="primary", width=20)
        self.process_button.pack(fill=X, pady=(4, 2))
        self.stop_requested = False 
        
        self.progress = ttk.Progressbar(self.bottom_left_frame, mode="determinate", bootstyle="success-striped")
        self.progress.pack(fill=X, pady=(0, 5))
        self.progress.pack_forget()  # Hide initially

        # EN: Preview area / CN: 预览区域 (Now in right_frame)
        preview_text = "预览   /   拖动照片调整位置，双击归零" if self.lang == "zh" else "Preview   /   Drag to position · Double-click to reset"
        self.preview_frame = ttk.Labelframe(self.right_frame, text=preview_text, padding=10)

        
        # EN: Pixel info label / CN: 像素规格标签
        self.preview_info_label = ttk.Label(self.preview_frame, text="", foreground=palette.MUTED)
        self.preview_info_label.pack(anchor=NW, padx=2, pady=(0, 5))
        
        bg_color = ttk.Style().lookup("TFrame", "background")
        self.preview_canvas = tk.Canvas(self.preview_frame, width=1, height=1, highlightthickness=0)
        self.preview_canvas.configure(background=palette.CANVAS)
        self.preview_canvas.pack(fill=BOTH, expand=YES)
        self.resize_timer = ResizeTimer(self.preview_canvas, self.redraw_preview)
        self.preview_canvas.bind("<Configure>", self.on_preview_resize)

        # EN: Thumbnail Strip (Xiaohongshu Mode) / CN: 样片条（小红书模式）
        self.thumb_strip = ThumbnailStrip(self.right_frame, self.lang, 
                                         on_select=self.on_thumbnail_click,
                                         on_delete=self.on_thumbnail_delete,
                                         on_add=self.on_thumbnail_add,
                                         on_order_changed=self.notify_order_changed)
        self.thumb_strip.pack(side=BOTTOM, fill=X, pady=(6, 0))

        # EN: Rotation controls (Minimalist Icons, No Background) / CN: 旋转控制 (极简图标，无背景)
        self.rotation_frame = ttk.Frame(self.right_frame)
        self.rotation_frame.pack(side=BOTTOM, pady=(2, 0))
        
        icon_font = ("Segoe UI", -px(self.parent, 22), "bold") if platform.system() == "Windows" else ("Helvetica", 14, "bold")
        primary_color = palette.ACCENT
        
        self.rotate_left_btn = ttk.Label(self.rotation_frame, text="↺", font=icon_font, foreground=primary_color, cursor="hand2")
        self.rotate_left_btn.pack(side=LEFT, padx=15)
        self.rotate_left_btn.bind("<Button-1>", lambda e: self.rotate_left())
        
        self.rotate_right_btn = ttk.Label(self.rotation_frame, text="↻", font=icon_font, foreground=primary_color, cursor="hand2")
        self.rotate_right_btn.pack(side=LEFT, padx=15)
        self.rotate_right_btn.bind("<Button-1>", lambda e: self.rotate_right())
        
        self._current_preview_pil = None
        self._preview_img_ref = None
        self._is_loading_preview = False
        self._preview_error_msg = None
        self._last_canvas_size = (0, 0)
        
        # EN: Log output / CN: 日志输出 (Now in right_frame)
        log_label_text = "处理日志" if self.lang == "zh" else "Processing Log"
        self.log_frame = ttk.Labelframe(self.right_frame, text=log_label_text, padding=5)
        self.log_button = ttk.Button(self.rotation_frame, command=self._toggle_log, bootstyle="dark-outline")
        self.log_button.pack(side=RIGHT, padx=6)
        self.center_button = ttk.Button(self.rotation_frame, command=lambda: self.composer.move(0, 0),
                                        bootstyle="dark-outline")
        self.center_button.pack(side=LEFT, padx=6)
        self.reset_titles = ttk.Button(self.rotation_frame, command=lambda: self.composer.titles.reset(),
                                       bootstyle="dark-outline")
        self.reset_titles.pack(side=LEFT, padx=3)
        self.preview_frame.pack(fill=BOTH, expand=YES)
        self.composer = Composition(self.left_frame, self)
        self.apply_all = ttk.Button(self.left_frame, command=self._sync_style, bootstyle="primary-outline")
        self._show_section()

        self.log_text = scrolledtext.ScrolledText(self.log_frame, height=3, wrap=tk.WORD, state="disabled")
        self.log_text.pack(fill=BOTH, expand=YES)
        
        # EN: Auto-detect / CN: 自动检测
        self.refresh_thumb_strip()
        
        # EN: Force initial mode sync / CN: 强制初始模式同步
        self.on_mode_changed()
    
    def _show_section(self):
        sections = ((self.composer, self.aesthetic_group, self.apply_all, self.settings_group),
                    (self.mode_frame, self.film_selection_frame, self.exif_group),
                    (self.folder_frame, self.out_frame, self.share))
        for section in sections:
            for widget in section:
                widget.pack_forget()
        self.overflow_warning_label.pack_forget()
        for widget in sections[self.section.get()]:
            widget.pack(fill=X, padx=(0, 10), pady=(0, 10))
        self.overflow_warning_label.pack(fill=X)
        self.left_scrolled.yview_moveto(0)

    def _toggle_log(self):
        if self.log_frame.winfo_manager():
            self.log_frame.pack_forget()
        else:
            self.log_frame.pack(side=BOTTOM, fill=X, before=self.preview_frame)

    def _sync_style(self):
        cfg = self._get_config_from_ui()
        for key in ("rotation", "exif", "exif_global"):
            cfg.pop(key, None)
        for path in self.controller.state.get_paths():
            merged = {**self.controller.get_image_config(path), **cfg}
            merged.pop("_auto_layout", None)
            self.controller.update_image_config(path, merged)
        self.log("已应用到全部照片" if self.lang == "zh" else "Applied to all photos")
        self.apply_all.configure(text="✓ 已应用" if self.lang == "zh" else "✓ Applied")
        self.parent.after(1400, self._label_sync)
        if self.current_image_path:
            self.on_params_changed()

    def _label_sync(self):
        self.apply_all.configure(text="应用样式到全部 · 保留各图旋转与 EXIF" if self.lang == "zh"
                                 else "Apply style to all · Keep rotation and EXIF")

    def _preview_bounds(self):
        c = self.preview_canvas
        w, h = c.winfo_width(), c.winfo_height()
        inset = min(px(c, 24), w//12, h//12) if ":" not in self.target_ratio_var.get() else 0
        return w - 2 * inset, h - 2 * inset

    @property
    def can_add_from_preview(self):
        return (not self.current_image_path and self._current_preview_pil is None
                and not self._is_loading_preview and not self._preview_error_msg)

    def redraw_preview(self, prepared=None):
        """EN: Redraw the preview canvas / CN: 重绘预览画布"""
        if getattr(self, 'preview_canvas', None) is None: return
        w = self.preview_canvas.winfo_width()
        h = self.preview_canvas.winfo_height()
        if w <= 10 or h <= 10: return
        
        c = self.preview_canvas
        self.composer.titles.cancel()
        self.composer.free.cancel()
        c.delete("guide")
        c.itemconfigure("photo", state="normal")
        self.composer.free.tile = None
        source = getattr(self, "_current_preview_pil", None)
        if source is not None:
            bounds = self._preview_bounds()
            key = id(source), display_size(source, bounds)
            if (getattr(self, "_display_key", None) == key
                    and c.find_withtag("photo")):
                c.coords("photo", w//2, h//2)
                return
            img = fit_preview(source, bounds, prepared)
            self._preview_img_ref = ImageTk.PhotoImage(img)
            self._display_key = key
            c.delete("all")
            c.create_image(w//2, h//2, image=self._preview_img_ref, tags="photo")
        else:
            c.delete("all")
            self._display_key = None
            empty = self.can_add_from_preview
            c.configure(cursor="hand2" if empty else "arrow")
            if empty:
                txt = "点击此处或下方 ＋ 添加照片" if self.lang == "zh" else "Click here or use + below to add photos"
            elif self._preview_error_msg:
                txt = self._preview_error_msg
            else:
                txt = "正在生成预览..." if self.lang == "zh" else "Rendering preview..."
            self.preview_canvas.create_text(w//2, h//2, text=txt, width=w-24, fill=palette.MUTED, anchor="center")

    def on_preview_resize(self, event):
        """EN: Handle preview area resize / CN: 处理预览区域缩放"""
        w, h = event.width, event.height
        if getattr(self, '_last_canvas_size', None) == (w, h):
            return
        self._last_canvas_size = (w, h)
        if hasattr(self, "composer") and self.composer.drag:
            self.composer.end_slide(None)
        self.preview_canvas.coords("photo", w//2, h//2)
        self.resize_timer.schedule()
    
    def update_language(self, lang):
        """EN: Update UI language / CN: 更新界面语言"""
        self.lang = lang
        is_running = self.controller.is_processing()
        
        texts = {
            "zh": {
                "mode_frame": "工作模式", "film_radio": "胶片项目", "digital_radio": "数码项目", "pure_radio": "纯净模式",
                "folder_frame": "输入文件夹", "refresh_button": "刷新", "browse_button": "浏览", "film_selection_frame": "胶片选择",
                "auto_detect_check": "自动识别胶片（从EXIF）", "manual_label": "手动选择:",
                "process_button": "导出全部" if not is_running else "停止处理 (Stop)",
                "log_frame": "处理日志", "preview_frame": "预览   /   拖动照片调整位置，双击归零"
            },
            "en": {
                "mode_frame": "Working Mode", "film_radio": "Film Project", "digital_radio": "Digital Project", "pure_radio": "Pure Mode",
                "folder_frame": "Input Folder", "refresh_button": "Refresh", "browse_button": "Browse", "film_selection_frame": "Film Selection",
                "auto_detect_check": "Auto Detect from EXIF", "manual_label": "Manual Select:",
                "process_button": "Export all" if not is_running else "Stop Processing (Cancel)",
                "log_frame": "Processing Log", "preview_frame": "Preview   /   Drag to position · Double-click to reset"
            }
        }[lang]
        
        self.mode_frame.config(text=texts["mode_frame"])
        self.film_radio.config(text=texts["film_radio"])
        self.digital_radio.config(text=texts["digital_radio"])
        self.pure_radio.config(text=texts["pure_radio"])
        self.folder_frame.config(text=texts["folder_frame"])
        self.out_frame.config(text="输出文件夹" if lang == "zh" else "Output folder")
        self.out_browse_btn.config(text=texts["browse_button"])
        self.refresh_button.config(text=texts["refresh_button"])
        self.browse_button.config(text=texts["browse_button"])
        self.film_selection_frame.config(text=texts["film_selection_frame"])
        self.auto_detect_check.config(text=texts["auto_detect_check"])
        self.manual_label.config(text=texts["manual_label"])
        self.process_button.config(text=texts["process_button"])
        self.log_frame.config(text=texts["log_frame"])
        self.preview_frame.config(text=texts["preview_frame"])
        
        self._loading_state = True
        self.controller.lang = lang
        for tab, name in zip(self.tabs, ("构图", "信息", "文件与导出") if lang == "zh" else ("Frame", "Info", "Files")):
            tab.configure(text=name)
        self.reset_titles.configure(text="标题复位" if lang == "zh" else "Reset titles")
        self.center_button.configure(text="位置归零" if lang == "zh" else "Center")
        self.log_button.configure(text="日志" if lang == "zh" else "Log")
        self._label_sync()
        self.settings_group.update_language(lang)
        self.aesthetic_group.update_language(lang)
        self.exif_group.update_language(lang)
        self.thumb_strip.update_language(lang)
        self.composer.update_language()
        self.share.update_language(lang)
        self._loading_state = False
        self.redraw_preview()
        self.update_film_combo_values()
        
        self.update_file_count()
        if self.film_list:
            self.log_text.config(state="normal")
            self.log_text.delete(1.0, tk.END)
            self.log_text.config(state="disabled")
            self.log(self.controller.get_asset_status_msg(len(self.film_list)))
    
    def update_film_combo_values(self):
        self.film_controls.update_values()

    def load_film_library(self):
        """EN: Load film library via controller / CN: 通过控制器加载胶片库"""
        self.film_list = self.controller.load_film_library()
        self.update_film_combo_values()
        self.log(self.controller.get_asset_status_msg(len(self.film_list)))

    def load_font_library(self):
        """EN: Load font library via controller / CN: 通过控制器加载字体库"""
        fonts = self.controller.load_font_library()
        self.settings_group.set_font_list(fonts)
        self.log(f"CN: 已加载 {len(fonts)} 个外部字体 / EN: Loaded {len(fonts)} external fonts")

    def rotate_left(self):
        self.rotation_var.set((self.rotation_var.get() - 90) % 360)
        self.on_params_changed()

    def rotate_right(self):
        self.rotation_var.set((self.rotation_var.get() + 90) % 360)
        self.on_params_changed()

    def _shutdown(self, event):
        if event.widget == self.parent:
            if self.preview_after_id:
                self.parent.after_cancel(self.preview_after_id)
                self.preview_after_id = None
            self.controller.request_stop()
            self.controller.state.get_next_job_id()
            self.controller.preview_pool.shutdown(wait=False, cancel_futures=True)
            self.executor.shutdown(wait=False, cancel_futures=True)

    def refresh_input_folder(self):
        folder = self.input_folder_var.get()
        if not folder:
            return
        try:
            if not os.path.isdir(folder):
                raise NotADirectoryError(folder)
            self.controller.scan_folder(folder)
        except OSError as exc:
            messagebox.showerror("GT23", str(exc))
            return
        self._clear_selection()
        self._prepare_images(self.controller.state.get_paths())
        self.refresh_thumb_strip()
        self.update_file_count()

    def _clear_selection(self):
        if self.preview_after_id:
            self.parent.after_cancel(self.preview_after_id)
            self.preview_after_id = None
        self.controller.state.get_next_job_id()
        self.current_image_path = None
        self._current_preview_pil = None
        self._is_loading_preview = False
        self._preview_error_msg = None
        self.composer.set_geometry(None)
        self.preview_info_label.config(text="")
        self.redraw_preview()

    def _prepare_images(self, paths):
        for path in paths:
            if not self.controller.get_image_config(path):
                self.controller.update_image_config(path, dict(self.initial_cfg, _auto_layout=True))
                self.executor.submit(self.controller.get_layout_from_aspect, path)

    def select_input_folder(self):
        folder = filedialog.askdirectory(initialdir=self.input_folder_var.get() or os.path.expanduser("~"))
        if folder:
            self.input_folder_var.set(folder)
            self.refresh_input_folder()

    def update_file_count(self):
        count = len(self.controller.state.get_paths())
        self.file_count_label.config(text=f"{count} 张照片" if self.lang == "zh" else f"{count} photos")

    def on_thumbnail_delete(self, path):
        path_norm = os.path.normcase(os.path.normpath(path))
        self.controller.remove_from_batch(path_norm)
        if getattr(self, 'current_image_path', None) == path:
            self._clear_selection()
        self.refresh_thumb_strip()
        self.update_file_count()

    def on_thumbnail_add(self):
        paths = filedialog.askopenfilenames(
            title="添加照片" if self.lang == "zh" else "Select images", filetypes=[("Images", FILE_PATTERN)]
        )
        if paths:
            self.controller.add_to_batch(paths)
            self._prepare_images(paths)
            self.refresh_thumb_strip()
            self.update_file_count()

    def refresh_thumb_strip(self):
        all_paths = self.controller.state.get_paths()
        self.thumb_strip.update_images(all_paths)
        active = getattr(self, 'current_image_path', None)
        if active in all_paths:
            self.thumb_strip.set_active(active)
        elif all_paths:
            self.on_thumbnail_click(all_paths[0])

    def on_thumbnail_click(self, path):
        if getattr(self, 'current_image_path', None) == path: return
        if getattr(self, 'current_image_path', None):
            self._save_current_to_state(self.current_image_path)
        self._current_preview_pil = None
        self.composer.set_geometry(None)
        self.current_image_path = path
        self.thumb_strip.set_active(path)
        self._load_state_to_ui(path)
        self.redraw_preview()

    def _get_config_from_ui(self):
        """EN: Retrieve standard Python DTO dictionary from Tkinter widgets / CN: 从 UI 变量中提取标准的纯 Python 字典配置"""
        return {
            'mode': self.mode_var.get(),
            'left_px': self._get_float_safe(self.left_px_var, 180),
            'right_px': self._get_float_safe(self.right_px_var, 180),
            'top_px': self._get_float_safe(self.top_px_var, 180),
            'bottom_px': self._get_float_safe(self.bottom_px_var, 585),
            'font_scale': self._get_int_safe(self.font_scale_var, 144),
            'font_sub_px': self._get_int_safe(self.font_sub_px_var, 112),
            'font_v_offset': self._get_int_safe(self.font_offset_px_var, 0),
            'font_main_path': self.font_main_path_var.get(),
            'font_sub_path': self.font_sub_path_var.get(),
            'v_offset': self._get_int_safe(self.v_offset_var, 0),
            'h_offset': self._get_int_safe(self.h_offset_var, 0),
            'theme': self.theme_var.get(),
            'rotation': self._get_int_safe(self.rotation_var, 0),
            'auto_detect': bool(self.auto_detect_var.get()),
            'film_combo': self.film_combo.get(),
            'sync_lr': bool(self.sync_lr_var.get()),
            'target_ratio': self.target_ratio_var.get(),
            'framing': self.framing_var.get(),
            'font_spacing': self._get_int_safe(self.font_spacing_var, 0),
            'exif_global': bool(self.exif_global_var.get()),
            'title_offsets': dict(self.title_offsets),
            'camera_logo': self.camera_logo_var.get(),
            'branding': bool(self.use_lens_branding_var.get()),
            'exif': {
                'Make': self.exif_make_var.get().strip(),
                'Model': self.exif_model_var.get().strip(),
                'Lens': self.exif_lens_var.get().strip(),
                'Shutter': self.exif_shutter_var.get().strip(),
                'Aperture': self.exif_aperture_var.get().strip(),
                'ISO': self.exif_iso_var.get().strip(),
                'show_make': self._get_int_safe(self.show_make_var, 1),
                'show_model': self._get_int_safe(self.show_model_var, 1),
                'show_shutter': self._get_int_safe(self.show_shutter_var, 1),
                'show_aperture': self._get_int_safe(self.show_aperture_var, 1),
                'show_iso': self._get_int_safe(self.show_iso_var, 1),
                'show_lens': self._get_int_safe(self.show_lens_var, 1)
            }
        }

    def _apply_config_to_ui(self, cfg, *, apply_preset=False):
        """EN: Set Tkinter variables from standard Python DTO / CN: 从标准的纯 Python 字典配置中设置 UI 变量"""
        if not cfg: return
        previous = getattr(self, "_loading_state", False)
        self._loading_state = True
        try:
            def set_val(var, val):
                if var and hasattr(var, 'set'):
                    var.set(int(val) if isinstance(val, float) and val.is_integer() else val)
                
            if 'mode' in cfg: set_val(self.mode_var, cfg['mode'])
            if 'left_px' in cfg: set_val(self.left_px_var, cfg['left_px'])
            if 'right_px' in cfg: set_val(self.right_px_var, cfg['right_px'])
            if 'top_px' in cfg: set_val(self.top_px_var, cfg['top_px'])
            if 'bottom_px' in cfg: set_val(self.bottom_px_var, cfg['bottom_px'])
            if 'font_scale' in cfg: set_val(self.font_scale_var, cfg['font_scale'])
            if 'font_sub_px' in cfg: set_val(self.font_sub_px_var, cfg['font_sub_px'])
            if 'font_v_offset' in cfg: set_val(self.font_offset_px_var, cfg['font_v_offset'])
            if 'font_main_path' in cfg: set_val(self.font_main_path_var, cfg['font_main_path'])
            if 'font_sub_path' in cfg: set_val(self.font_sub_path_var, cfg['font_sub_path'])
            if 'v_offset' in cfg: set_val(self.v_offset_var, cfg['v_offset'])
            if 'h_offset' in cfg: set_val(self.h_offset_var, cfg['h_offset'])
            if 'theme' in cfg: set_val(self.theme_var, cfg['theme'])
            if 'rotation' in cfg: set_val(self.rotation_var, cfg['rotation'])
            if 'auto_detect' in cfg: set_val(self.auto_detect_var, cfg['auto_detect'])
            if 'film_combo' in cfg: set_val(self.film_combo, cfg['film_combo'])
            if 'sync_lr' in cfg: set_val(self.sync_lr_var, cfg['sync_lr'])
            if 'target_ratio' in cfg:
                set_val(self.target_ratio_var, cfg['target_ratio'])
                set_val(self.framing_var, cfg.get('framing', 'fit'))
            if 'font_spacing' in cfg: set_val(self.font_spacing_var, cfg['font_spacing'])
            if 'title_offsets' in cfg: self.title_offsets = title_offsets(cfg['title_offsets'])
            if 'camera_logo' in cfg: set_val(self.camera_logo_var, cfg['camera_logo'])
            if 'branding' in cfg: set_val(self.use_lens_branding_var, cfg['branding'])
            
            exif = cfg.get('exif')
            if exif:
                set_val(self.show_make_var, exif.get('show_make', 1))
                set_val(self.show_model_var, exif.get('show_model', 1))
                set_val(self.show_shutter_var, exif.get('show_shutter', 1))
                set_val(self.show_aperture_var, exif.get('show_aperture', 1))
                set_val(self.show_iso_var, exif.get('show_iso', 1))
                set_val(self.show_lens_var, exif.get('show_lens', 1))
                
                # Check for exif global configuration override
                is_global = self.exif_global_var.get()
                if not is_global or apply_preset:
                    set_val(self.exif_make_var, exif.get('Make', exif.get('make', '')))
                    set_val(self.exif_model_var, exif.get('Model', exif.get('model', '')))
                    set_val(self.exif_lens_var, exif.get('Lens', exif.get('lens', '')))
                    set_val(self.exif_shutter_var, exif.get('Shutter', exif.get('shutter', '')))
                    set_val(self.exif_aperture_var, exif.get('Aperture', exif.get('aperture', '')))
                    set_val(self.exif_iso_var, exif.get('ISO', exif.get('iso', '')))
        finally:
            self._loading_state = previous

    def _save_current_to_state(self, path):
        if not path: return
        self.controller.save_ui_state(path, self._get_config_from_ui())

    def _load_state_to_ui(self, path):
        self.exif_group.fav_combo.set("")
        self._loading_state = True
        try:
            self.title_offsets = {}
            cfg = self.controller.load_ui_state(path)
            if cfg and cfg.pop("_auto_layout", False):
                cfg.update(self.controller.get_layout_from_aspect(path) or {})
                self.controller.update_image_config(path, cfg)
            if not cfg:
                self._apply_config_to_ui(self.initial_cfg)
            else:
                self._apply_config_to_ui(cfg)
                self.on_mode_changed()
                if self.exif_global_var.get():
                    self._save_current_to_state(path)
        finally:
            self._loading_state = False
            self.update_preview_for_path(path)

    def update_preview_for_path(self, img_path):
        self.controller.state.get_next_job_id()
        if self.preview_after_id:
            self.parent.after_cancel(self.preview_after_id)
        self.preview_after_id = self.parent.after(24, self._do_render_preview, img_path)

    def _do_render_preview(self, path):
        self.preview_after_id = None
        if self.current_image_path != path:
            return
        self._is_loading_preview = True
        self._preview_error_msg = None
        if self._current_preview_pil is None:
            self.redraw_preview()
        bounds = self._preview_bounds()
        self.ui.expect_preview()

        def ready(image, report, job):
            prepared = fit_preview(image, bounds) if min(bounds) > 10 else None
            self.ui.post(self._on_preview_success, image, report, job, prepared)

        self.controller.request_preview(path, self.film_list,
            ready,
            lambda *args: self.ui.post(self._on_preview_error, *args), self.share.settings())

    def _on_preview_success(self, image, report, job, prepared=None):
        if not self.controller.state.is_job_current(job):
            return
        self._is_loading_preview = False
        self._current_preview_pil = image
        geometry = report["render_breakdown"]["geometry"]
        self.composer.set_geometry(geometry)
        self._update_preview_info(*geometry["output"])
        self.redraw_preview(prepared)
        self._check_font_overflow(report)

    def _on_preview_error(self, error, job):
        if not self.controller.state.is_job_current(job):
            return
        self._is_loading_preview = False
        self._current_preview_pil = None
        self.composer.set_geometry(None)
        self.preview_info_label.configure(text="")
        self._preview_error_msg = error
        self.log(error)
        self.redraw_preview()

    def _check_font_overflow(self, report):
        warning_text = self.controller.format_font_overflow_warnings(report, self.lang == "zh")
        self.overflow_warning_label.config(text=warning_text)
    
    def on_mode_changed(self):
        mode = self.mode_var.get()
        # EN: Always show film selection but disable in digital mode
        # CN: 始终显示胶片选择分组，但在数码模式下禁用

        self._set_frame_enabled(self.film_selection_frame, mode == "film")
        self.on_auto_detect_changed()
            
        self.exif_group.set_field_state("iso", "disabled" if mode == "pure" else "normal")
        self.on_params_changed()
    
    def on_auto_detect_changed(self):
        if self.mode_var.get() != "film" or self.auto_detect_var.get(): self.film_combo.config(state="disabled")
        else: self.film_combo.config(state="normal")

    def on_sync_similar_click(self):
        if not getattr(self, 'current_image_path', None): 
            msg = "CN: 请先选择一张图片进行设置 / EN: Please select an image first"
            self.log(msg)
            return
        
        # EN: Save current UI state to the current image config
        # CN: 首先将当前 UI 状态保存到当前图片的配置中
        self._save_current_to_state(self.current_image_path)
        
        # EN: Get current params
        # CN: 获取当前图片配置
        current_cfg = self.controller.get_image_config(self.current_image_path)
        
        # EN: Sync via controller
        # CN: 通过控制器进行同步
        count = self.controller.sync_config_to_similar(self.current_image_path, current_cfg)
        
        if count > 0:
            msg = f"CN: 已成功将当前设置应用至 {count} 张具有相同画幅和旋转角度的图片 / EN: Successfully applied settings to {count} images with matching format and rotation"
            self.log(msg)
        else:
            msg = "CN: 未找到其他具有相同画幅和旋转角度的图片 / EN: No other images found with matching format and rotation"
            self.log(msg)
    
    def _on_ratio_changed_aesthetic(self, *args):
        if getattr(self, "_loading_state", False):
            return
        if ":" not in self.target_ratio_var.get():
            self.framing_var.set("fit")
        if hasattr(self, "composer"):
            self.composer.set_geometry(None)
        self.v_offset_var.set(0)
        self.h_offset_var.set(0)
        self.on_params_changed()

    def on_params_changed(self):
        if getattr(self, "_loading_state", False) or not self.current_image_path:
            return
        for var in (self.v_offset_var, self.h_offset_var):
            var.set(max(-100, min(100, self._get_int_safe(var))))
        self._save_current_to_state(self.current_image_path)
        self.update_preview_for_path(self.current_image_path)

    def _set_frame_enabled(self, frame, enabled):
        """EN: Recursively set state for all widgets in a frame / CN: 递归设置框架内所有组件的启用状态"""
        state = "normal" if enabled else "disabled"
        for child in frame.winfo_children():
            try:
                # Some widgets like Labelframe might not have 'state' but their children do
                child.configure(state=state)
            except (tk.TclError, ValueError, TypeError, OverflowError):
                pass
            # Also recurse into sub-frames
            if child.winfo_children():
                self._set_frame_enabled(child, enabled)

    def notify_order_changed(self, new_paths):
        self.controller.update_batch_order([os.path.normcase(os.path.normpath(p)) for p in new_paths])
        if getattr(self, 'current_image_path', None):
            self.update_preview_for_path(self.current_image_path)

    def on_process_click(self):
        if self.controller.is_processing():
            self.controller.request_stop()
            msg = "⚡ 正在停止..." if self.lang == "zh" else "⚡ Stopping..."
            self.process_button.config(text=msg, bootstyle="danger", state="disabled")
        else: self.start_processing()

    def select_output_folder(self):
        path = filedialog.askdirectory()
        if path: self.output_folder_var.set(path)

    def start_processing(self):
        try:
            self.on_params_changed()
            images = self.controller.state.get_paths()
            if not images:
                msg = "请先添加图片！" if self.lang == "zh" else "Please add images first!"
                messagebox.showwarning("警告" if self.lang == "zh" else "Warning", msg)
                return
            if self.current_image_path: self._save_current_to_state(self.current_image_path)
            self.stop_requested = False
            msg = "停止处理 (Stop)" if self.lang == "zh" else "Stop Processing (Cancel)"
            self.process_button.config(text=msg, bootstyle="danger-outline")
            self.progress.pack(fill=X, pady=(0, 10))
            self.progress['value'] = 0
            output_folder = self.output_folder_var.get()
            if not output_folder:
                working_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.getcwd()
                output_folder = os.path.join(working_dir, "photos_out")
            os.makedirs(output_folder, exist_ok=True)
            settings = {**self._get_config_from_ui(), **self.share.settings()}
            self.controller.start_batch_processing_from_dict(output_folder, settings, self.film_list)
        except Exception:
            import traceback
            self.parent.after(0, self.on_processing_error, traceback.format_exc())

    def _process_feedback(self, current, total, filename):
        percent = int((current / total) * 100)
        self.progress.config(value=percent)
        self.log(f"[{current}/{total}] {filename}")

    def _reset_export(self):
        self.progress.pack_forget()
        self.process_button.config(state="normal", bootstyle="primary",
            text="导出全部" if self.lang == "zh" else "Export all")

    def on_processing_complete(self, result):
        self._reset_export()
        zh = self.lang == "zh"
        if result["cancelled"]:
            title = "已停止" if zh else "Stopped"
        elif result["success"]:
            title = "导出完成" if zh else "Export complete"
        else:
            title = "部分或全部失败" if zh else "Export errors"
        message = f"{result['processed']} / {result['total']}  ·  {result['output_dir']}"
        self.log(f"{title}  {message}")
        if not result["success"]:
            messagebox.showwarning(title, message + "\n" + "\n".join(result["errors"][:4]))
            return
        if messagebox.askyesno(title, message + ("\n打开文件夹？" if zh else "\nOpen folder?")):
            folder = result["output_dir"]
            try:
                if platform.system() == "Windows":
                    os.startfile(folder)
                else:
                    subprocess.Popen(["open" if platform.system() == "Darwin" else "xdg-open", folder])
            except OSError as exc:
                messagebox.showerror("GT23", str(exc))

    def on_processing_error(self, error_msg):
        self._reset_export()
        self.log(error_msg)
        messagebox.showerror("GT23", error_msg)

    def log(self, message):
        self.log_text.config(state="normal")
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.config(state="disabled")

    def _update_preview_info(self, preview_w, preview_h):
        """EN: Update pixel and ratio info / CN: 更新像素与比例信息"""
        specs_text = self.controller.format_preview_specs(preview_w, preview_h, self.lang == "zh")
        self.preview_info_label.config(text=f"{os.path.basename(self.current_image_path)[:22]}   ·   {specs_text}")

    def _get_float_safe(self, var, default=0.0):
        try:
            val = var.get()
            return float(val) if val is not None else default
        except (tk.TclError, ValueError, TypeError, OverflowError):
            return default

    def _get_int_safe(self, var, default=0):
        try:
            val = var.get()
            return int(float(val)) if val is not None and str(val).strip() != "" else default
        except (tk.TclError, ValueError, TypeError, OverflowError):
            return default

    # --- Persistence Logic / 持久化逻辑 ---
    
    def refresh_preset_lists(self):
        """EN: Update UI dropdowns with latest presets / CN: 更新界面下拉菜单中的预设列表"""
        border_names = self.controller.get_border_presets().keys()
        self.aesthetic_group.set_preset_list(border_names)
        
        metadata_names = self.controller.get_metadata_presets().keys()
        self.exif_group.set_favorite_list(metadata_names)

    def on_save_border_preset(self):
        title = "保存预设" if self.lang == "zh" else "Save Preset"
        prompt = "请输入预设名称 / Enter preset name:"
        name = simpledialog.askstring(title, prompt, parent=self.parent)
        
        if name:
            cfg = self._get_config_from_ui()
            for key in ("rotation", "exif", "exif_global"):
                cfg.pop(key, None)
            try:
                self.controller.save_border_preset(name, cfg)
            except OSError as exc:
                messagebox.showerror("预设 / Presets", str(exc), parent=self.parent)
                return
            self.refresh_preset_lists()
            self.aesthetic_group.preset_combo.set(name)

    def on_apply_border_preset(self, name):
        cfg = self.controller.load_border_preset(name)
        if cfg:
            self.title_offsets = {}
            self._apply_config_to_ui({k: v for k, v in cfg.items() if k not in ("rotation", "exif", "exif_global")})
            self.on_mode_changed()
        self.on_params_changed()

    def on_delete_border_preset(self, name):
        confirm = messagebox.askyesno("Confirm", f"Delete preset '{name}'?" if self.lang == "en" else f"确定删除预设 '{name}'?")
        if confirm:
            try:
                self.controller.delete_border_preset(name)
            except OSError as exc:
                messagebox.showerror("预设 / Presets", str(exc), parent=self.parent)
                return
            self.refresh_preset_lists()

    def on_save_metadata_preset(self):
        zh = self.lang == "zh"
        title = "保存拍摄预设" if zh else "Save shooting preset"
        prompt = ("保存胶片选择、机型、镜头、曝光参数和显示开关。\n预设名称" if zh else
                  "Save film, camera, lens, exposure and visibility.\nPreset name")
        combo = self.exif_group.fav_combo
        name = simpledialog.askstring(title, prompt, initialvalue=combo.get(), parent=self.parent)
        if not name or not name.strip():
            return
        name = name.strip()
        if name in self.controller.get_metadata_presets() and not messagebox.askyesno(
                title, f"覆盖「{name}」？" if zh else f"Replace {name}?", parent=self.parent):
            return
        try:
            self.controller.save_metadata_preset(name, self._get_config_from_ui())
        except (ValueError, OSError) as exc:
            messagebox.showerror(title, str(exc), parent=self.parent)
            return
        self.refresh_preset_lists()
        combo.set(name)

    def on_apply_metadata_preset(self, name):
        data = self.controller.load_metadata_preset(name)
        if data:
            current = self._get_config_from_ui()["exif"]
            cfg = {**data, "exif": {**current, **data["exif"]}}
            self._apply_config_to_ui(cfg, apply_preset=True)
            self.on_mode_changed()

    def on_delete_metadata_preset(self):
        combo = self.exif_group.fav_combo
        name = combo.get()
        zh = self.lang == "zh"
        if name and messagebox.askyesno("删除预设" if zh else "Delete preset",
                                        f"删除「{name}」？" if zh else f"Delete {name}?",
                                        parent=self.parent):
            try:
                self.controller.delete_metadata_preset(name)
            except OSError as exc:
                messagebox.showerror("预设 / Presets", str(exc), parent=self.parent)
                return
            self.refresh_preset_lists()
            combo.set("")

    def _force_int(self, var):
        try:
            val = var.get()
            if isinstance(val, (float, str)):
                var.set(int(float(val)))
        except (tk.TclError, ValueError, TypeError, OverflowError):
            pass

    def _sync_lr(self, source_var, target_var, *args):
        if getattr(self, '_is_syncing_lr', False) or not self.sync_lr_var.get(): return
        if getattr(self, '_loading_state', False): return
        self._is_syncing_lr = True
        try:
            s_val = source_var.get()
            if s_val != target_var.get():
                target_var.set(s_val)
        finally:
            self._is_syncing_lr = False
