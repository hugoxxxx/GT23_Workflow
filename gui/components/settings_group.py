# gui/components/settings_group.py
"""
EN: Advanced Settings component for border parameters
CN: 边框参数的高级设置组件
"""

import tkinter as tk
import ttkbootstrap as ttk
from ttkbootstrap.constants import *

class SettingsGroup(ttk.Labelframe):
    """
    EN: Group of settings for border ratios, font scale, and theme
    CN: 包含边框比例、字体缩放和主题展示的设置组
    """
    def __init__(self, parent, lang="en", on_change=None, on_sync_similar=None, vars=None):
        """
        Args:
            parent: Parent widget
            lang: "zh" or "en"
            on_change: Callback when any value changes
            on_sync_similar: Callback for "Sync Similar" button
            vars: Dict of {name: Var} - side, top, bottom, font, theme, branding
        """
        title = "高级设置" if lang == "zh" else "Advanced Settings"
        super().__init__(parent, text=title, padding=10)
        
        self.lang = lang
        self.on_change = on_change
        self.margin_fields = {}
        self.margin_edge = 4500
        self.updating_margins = False
        self.on_sync_similar = on_sync_similar
        self.vars = vars or {}
        
        self.setup_ui()

    def setup_ui(self):
        self.camera_logo_toggle = ttk.Checkbutton(
            self, variable=self.vars["camera_logo"], command=self.on_change,
            bootstyle="round-toggle")
        self.camera_logo_toggle.pack(anchor=W, padx=2, pady=(0, 2))

        # EN: Top Switches Row 1 / CN: 顶部开关行 1
        row_sw1 = ttk.Frame(self)
        row_sw1.pack(fill=X, pady=(0, 2))
        
        branding_var = self.vars.get("branding")
        if branding_var:
            self.branding_toggle = ttk.Checkbutton(row_sw1, 
                                                text="开启镜头专属标识" if self.lang == "zh" else "Enable Lens Branding",
                                                variable=branding_var,
                                                command=self.on_change,
                                                bootstyle="round-toggle")
            self.branding_toggle.pack(side=LEFT, padx=2)
            
        # EN: Top Switches Row 2 / CN: 顶部开关行 2
        row_sw2 = ttk.Frame(self)
        row_sw2.pack(fill=X, pady=(0, 5))
        
        sync_lr_var = self.vars.get("sync_lr")
        if sync_lr_var:
            self.sync_lr_toggle = ttk.Checkbutton(row_sw2,
                                               text="左右边框同时调整" if self.lang == "zh" else "Sync L/R Borders",
                                               variable=sync_lr_var,
                                               command=self.on_change,
                                               bootstyle="round-toggle")
            self.sync_lr_toggle.pack(side=LEFT, padx=2)
            

        # EN: Advanced settings components
        row1 = ttk.Frame(self)
        row1.pack(fill=X, pady=2)
        row1.columnconfigure(0, weight=1, uniform="adv")
        row1.columnconfigure(1, weight=1, uniform="adv")
        
        row2 = ttk.Frame(self)
        row2.pack(fill=X, pady=2)
        row2.columnconfigure(0, weight=1, uniform="adv")
        row2.columnconfigure(1, weight=1, uniform="adv")

        self.left_label = self.add_setting(row1, "left", 0)
        self.right_label = self.add_setting(row1, "right", 1)
        self.top_label = self.add_setting(row2, "top", 0)
        self.bottom_label = self.add_setting(row2, "bottom", 1)
        
        # Row 3 for font and theme
        row3 = ttk.Frame(self)
        row3.pack(fill=X, pady=2)
        row3.columnconfigure(0, weight=1, uniform="adv")
        row3.columnconfigure(1, weight=1, uniform="adv")
        
        self.font_label = self.add_setting(row3, "font", 0)
        self.font_sub_label = self.add_setting(row3, "font_sub", 1)
        
        # Row 4 for offset
        row4 = ttk.Frame(self)
        row4.pack(fill=X, pady=2)
        row4.columnconfigure(0, weight=1, uniform="adv")
        row4.columnconfigure(1, weight=1, uniform="adv")
        
        self.font_offset_label = self.add_setting(row4, "font_offset", 0)
        self.font_spacing_label = self.add_setting(row4, "font_spacing", 1)

        # Row 5 & 6 for Font Path selection
        row5 = ttk.Frame(self)
        row5.pack(fill=X, pady=2)
        row1.columnconfigure(0, weight=1, uniform="adv")
        
        row6 = ttk.Frame(self)
        row6.pack(fill=X, pady=2)
        row1.columnconfigure(0, weight=1, uniform="adv")

        self.font_main_path_label = self.add_font_selector(row5, "font_main_path")
        self.font_sub_path_label = self.add_font_selector(row6, "font_sub_path")


        # Row 7 for Sync Button
        row7 = ttk.Frame(self)
        row7.pack(fill=X, pady=(10, 0))
        self.sync_btn = ttk.Button(row7, 
                                 text="同步到同类图片 (画幅/旋转)" if self.lang == "zh" else "Apply to Similar Images",
                                 bootstyle="dark-outline",
                                 command=self.on_sync_similar)
        self.sync_btn.pack(fill=X, pady=(0, 10))
        
        self.update_labels()

    def add_setting(self, parent, key, col):
        container = ttk.Frame(parent)
        container.grid(row=0, column=col, sticky=EW, padx=2)
        
        label_text = self._get_label_text(key)
        lbl = ttk.Label(container, text=label_text, width=15)
        lbl.pack(side=LEFT)
        
        var = self.vars.get(key)
        if var:
            if key in ("left", "right", "top", "bottom"):
                # 显示最终像素；只在用户编辑时换算到 4500 基准，避免自动补白写回。
                display = tk.StringVar(self, value=var.get())
                self.margin_fields[key] = display
                display.trace_add("write", lambda *_: self._edit_margin(key))
                var = display
            entry = ttk.Entry(container, textvariable=var, width=12)
            entry.pack(side=LEFT, fill=X, expand=YES, padx=(0, 10))
            entry.bind("<Return>", lambda e: self.on_change())
            entry.bind("<FocusOut>", lambda e: self.on_change())
        
        return lbl

    def _edit_margin(self, key):
        if self.updating_margins:
            return
        raw = self.margin_fields[key].get().strip()
        if len(raw) > 7 or not raw.isdecimal():
            return
        value = int(raw) * 4500 / self.margin_edge
        self.vars[key].set(str(value))
        if key in ("left", "right") and self.vars["sync_lr"].get():
            other = "right" if key == "left" else "left"
            self.updating_margins = True
            try:
                self.margin_fields[other].set(raw)
            finally:
                self.updating_margins = False

    def show_margins(self, values, edge):
        self.margin_edge = edge
        self.updating_margins = True
        try:
            for key, value in zip(("left", "right", "top", "bottom"), values):
                self.margin_fields[key].set(str(value))
        finally:
            self.updating_margins = False

    def add_font_selector(self, parent, key):
        container = ttk.Frame(parent)
        container.pack(fill=X, expand=YES, padx=2)
        
        label_text = self._get_label_text(key)
        lbl = ttk.Label(container, text=label_text, width=15)
        lbl.pack(side=LEFT)
        
        var = self.vars.get(key)
        if var:
            # EN: Combobox for font selection / CN: 字体选择下拉框
            combo = ttk.Combobox(container, textvariable=var, state="readonly")
            combo.pack(side=LEFT, fill=X, expand=YES, padx=(0, 10))
            combo.bind("<<ComboboxSelected>>", lambda e: self.on_change())
            
            # Store reference for updating list
            if key == "font_main_path": self.font_main_combo = combo
            else: self.font_sub_combo = combo
        
        return lbl

    def set_font_list(self, font_names):
        """EN: Update font list in combos / CN: 更新下拉框中的字体列表"""
        font_list = ["Default"] + font_names
        if hasattr(self, 'font_main_combo'):
            self.font_main_combo['values'] = font_list
        if hasattr(self, 'font_sub_combo'):
            self.font_sub_combo['values'] = font_list

    def _get_label_text(self, key):
        mapping = {
            "left": ("左边距", "Left"),
            "right": ("右边距", "Right"),
            "top": ("上边距", "Top"),
            "bottom": ("下边距", "Bottom"),
            "font": ("主字号", "Main"),
            "font_sub": ("副字号", "Sub"),
            "font_offset": ("文字偏移", "Text Y"),
            "font_spacing": ("行距", "Spacing"),
            "font_main_path": ("主标题字体", "Main Title Font"),
            "font_sub_path": ("副标题字体", "Subtitle Font"),
            "v_offset": ("垂直平移 (上下)", "Vertical Offset (U/D)"),
            "h_offset": ("水平平移 (左右)", "Horizontal Offset (L/R)")
        }
        idx = 0 if self.lang == "zh" else 1
        return mapping[key][idx]

    def update_language(self, lang):
        self.lang = lang
        self.config(text="边距与排版  ·  px" if lang == "zh" else "Margins & type  ·  px")
        self.update_labels()
        self.camera_logo_toggle.config(text="使用相机图标（关闭用主标题字体）" if lang == "zh"
                                       else "Camera logo (off: title font)")
        if hasattr(self, 'branding_toggle'):
            self.branding_toggle.config(text="开启镜头专属标识" if lang == "zh" else "Enable Lens Branding")
        if hasattr(self, 'sync_lr_toggle'):
            self.sync_lr_toggle.config(text="左右边框同时调整" if lang == "zh" else "Sync L/R Borders")
        if hasattr(self, 'sync_btn'):
            self.sync_btn.config(text="同步到同类图片 (画幅/旋转)" if lang == "zh" else "Apply to Similar Images")

    def update_labels(self):
        self.left_label.config(text=self._get_label_text("left"))
        self.right_label.config(text=self._get_label_text("right"))
        self.top_label.config(text=self._get_label_text("top"))
        self.bottom_label.config(text=self._get_label_text("bottom"))
        self.font_label.config(text=self._get_label_text("font"))
        self.font_sub_label.config(text=self._get_label_text("font_sub"))
        self.font_offset_label.config(text=self._get_label_text("font_offset"))
        self.font_spacing_label.config(text=self._get_label_text("font_spacing"))
        
        # Adjust widths for English
        for lbl in [self.left_label, self.right_label, self.top_label, self.bottom_label, 
                    self.font_label, self.font_sub_label, self.font_offset_label, 
                    self.font_main_path_label, self.font_sub_path_label,
                    self.font_spacing_label]:
            lbl.configure(width=9 if self.lang == "en" else 8)


class AestheticGroup(ttk.Labelframe):
    """
    EN: Group of settings for target ratio and border theme
    CN: 包含目标比例和边框主题的风格设置组
    """
    def __init__(self, parent, lang="en", on_change=None, vars=None, 
                 on_save_preset=None, on_delete_preset=None, on_apply_preset=None):
        title = "主题与比例" if lang == "zh" else "Theme & Aspect"
        super().__init__(parent, text=title, padding=10)
        
        self.lang = lang
        self.on_change = on_change
        self.vars = vars or {}
        self.on_save_preset = on_save_preset
        self.on_delete_preset = on_delete_preset
        self.on_apply_preset = on_apply_preset
        
        self.setup_ui()

    def setup_ui(self):
        # Row 0: Presets
        row0 = ttk.Frame(self)
        row0.pack(fill=X, pady=(2, 5))
        row0.columnconfigure(0, weight=1, uniform="aes")
        
        preset_container = ttk.Frame(row0)
        preset_container.grid(row=0, column=0, sticky=EW, padx=2)
        
        self.preset_label = ttk.Label(preset_container, text="我的预设" if self.lang == "zh" else "My Presets")
        self.preset_label.pack(side=LEFT)
        
        self.preset_combo = ttk.Combobox(preset_container, state="readonly", width=5)
        self.preset_combo.pack(side=LEFT, expand=True, fill=X, padx=(10, 5))
        self.preset_combo.bind("<<ComboboxSelected>>", self._handle_preset_selected)
        
        # EN: Use primary color for actions / CN: 使用 primary 蓝调统一动作色彩
        self.btn_save = ttk.Button(preset_container, text="保存" if self.lang=="zh" else "Save", 
                                  command=self._handle_save, bootstyle="dark-outline", padding=(5, 2))
        self.btn_save.pack(side=LEFT, padx=2)
        
        self.btn_delete = ttk.Button(preset_container, text="删除" if self.lang=="zh" else "Del", 
                                    command=self._handle_delete, bootstyle="dark-outline", padding=(5, 2))
        self.btn_delete.pack(side=LEFT, padx=2)

        # Row 1 for Target Ratio
        row1 = ttk.Frame(self)
        row1.pack(fill=X, pady=2)
        row1.columnconfigure(0, weight=1, uniform="aes")
        
        ratio_container = ttk.Frame(row1)
        ratio_container.grid(row=0, column=0, sticky=EW, padx=2)
        self.ratio_label = ttk.Label(ratio_container, text="目标比例" if self.lang == "zh" else "Target Ratio")
        self.ratio_label.pack(side=LEFT)
        
        ratio_var = self.vars.get("target_ratio")
        if ratio_var:
            self.ratio_combo = ttk.Combobox(ratio_container, textvariable=ratio_var, state="readonly", width=25)
            self.ratio_combo.pack(side=LEFT, fill=X, expand=YES, padx=(10, 0))
            self.ratio_combo.bind("<<ComboboxSelected>>", lambda e: self.on_change())

        # Row 2 for Border Theme
        row2 = ttk.Frame(self)
        row2.pack(fill=X, pady=(5, 2))
        row2.columnconfigure(0, weight=1, uniform="aes")

        theme_container = ttk.Frame(row2)
        theme_container.grid(row=0, column=0, sticky=EW, padx=2)
        self.theme_label = ttk.Label(theme_container, text="边框主题" if self.lang == "zh" else "Border Theme")
        self.theme_label.pack(side=LEFT)
        
        theme_var = self.vars.get("theme")
        if theme_var:
            self.theme_combo = ttk.Combobox(theme_container, textvariable=theme_var, state="readonly", width=25)
            self.theme_combo.pack(side=LEFT, fill=X, expand=YES, padx=(10, 0))
            self.theme_combo.bind("<<ComboboxSelected>>", lambda e: self.on_change())
        self._update_theme_combo_values()
        self._update_ratio_combo_values()

        self.update_labels()

    def update_language(self, lang):
        self.lang = lang
        self._update_theme_combo_values()
        self._update_ratio_combo_values()
        self.btn_save.config(text="保存" if lang == "zh" else "Save")
        self.btn_delete.config(text="删除" if lang == "zh" else "Del")
        self.config(text="主题与比例" if lang == "zh" else "Theme & Aspect")
        self.update_labels()

    def update_labels(self):
        self.theme_label.config(text="边框主题" if self.lang == "zh" else "Border Theme")
        self.ratio_label.config(text="目标比例" if self.lang == "zh" else "Target Ratio")
        self.preset_label.config(text="我的预设" if self.lang == "zh" else "My Presets")
        for lbl in [self.theme_label, self.ratio_label, self.preset_label]:
            lbl.configure(width=9 if self.lang == "en" else 8)

    def _update_theme_combo_values(self):
        if not hasattr(self, 'theme_combo'): return
        names = (["浅色", "深色", "磨砂玻璃", "石板青", "马卡龙", "彩虹", "樱花粉"],
                 ["Default", "Dark Mode", "Frosted Glass", "Slate Teal", "Macaron", "Rainbow", "Sakura"])
        current = self.vars["theme"].get()
        index = next((items.index(current) for items in names if current in items), 0)
        self.theme_combo["values"] = names[int(self.lang != "zh")]
        self.theme_combo.current(index)

    def _update_ratio_combo_values(self):
        first = "原图 (自由)" if self.lang == "zh" else "Original"
        values = [first, "1:1", "3:4", "4:3", "5:7", "7:5", "4:5", "5:4", "9:16", "3:2", "2:3", "16:9"]
        self.ratio_combo["values"] = values
        value = self.vars["target_ratio"].get().split(" ")[0]
        self.ratio_combo.set(value if ":" in value else first)

    def _handle_preset_selected(self, event):
        name = self.preset_combo.get()
        if self.on_apply_preset:
            self.on_apply_preset(name)

    def _handle_save(self):
        if self.on_save_preset:
            self.on_save_preset()

    def _handle_delete(self):
        name = self.preset_combo.get()
        if name and self.on_delete_preset:
            self.on_delete_preset(name)

    def set_preset_list(self, names):
        """EN: Update preset list / CN: 更新预设列表"""
        self.preset_combo['values'] = sorted(list(names))
        if not names:
            self.preset_combo.set("")
