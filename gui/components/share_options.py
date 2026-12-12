"""整批共享的 JPEG 选项，独立于单张照片和风格预设。"""
import tkinter as tk
import ttkbootstrap as ttk


class ShareOptions(ttk.Labelframe):
    edges = (2048, 3000, 4500, 0)
    qualities = (85, 90, 95, 100)

    def __init__(self, parent, lang, changed):
        super().__init__(parent, padding=10)
        self.columnconfigure(1, weight=1)
        self.edge_label = ttk.Label(self)
        self.quality_label = ttk.Label(self)
        self.edge = ttk.Combobox(self, state="readonly", width=12)
        self.quality = ttk.Combobox(self, state="readonly", width=12,
                                    values=[f"{n}%" for n in self.qualities])
        self.quality.current(2)
        for i, (label, selector) in enumerate(((self.edge_label, self.edge),
                                                (self.quality_label, self.quality))):
            label.grid(row=i, column=0, sticky="w", padx=(0, 12), pady=4)
            selector.grid(row=i, column=1, sticky="ew")
        self.limit = tk.BooleanVar(self, True)
        self.keep = tk.BooleanVar(self, True)
        self.cap = ttk.Checkbutton(self, variable=self.limit, bootstyle="round-toggle")
        self.metadata = ttk.Checkbutton(self, variable=self.keep, bootstyle="round-toggle")
        self.cap.grid(row=2, column=0, columnspan=2, sticky="w", pady=5)
        self.metadata.grid(row=3, column=0, columnspan=2, sticky="w", pady=5)
        self.update_language(lang)
        self.edge.bind("<<ComboboxSelected>>", lambda event: changed())

    def update_language(self, lang):
        zh = lang == "zh"
        current = self.edge.current()
        self.configure(text="分享导出  ·  JPG  /  sRGB" if zh else "Share  ·  JPG  /  sRGB")
        self.edge_label.configure(text="照片长边（加框前）" if zh else "Photo edge before frame")
        self.quality_label.configure(text="图片质量" if zh else "Quality")
        self.edge.configure(values=["2048 px", "3000 px", "4500 px", "原始尺寸" if zh else "Original"])
        self.edge.current(current if current >= 0 else 2)
        self.cap.configure(text="自动控制在 10 MB 以内" if zh else "Limit to 10 MB")
        self.metadata.configure(text="保留 EXIF（可能包含位置）" if zh else "Keep EXIF (may include GPS)")

    def settings(self):
        return dict(export_edge=self.edges[self.edge.current()], quality=self.qualities[self.quality.current()],
                    limit_size=self.limit.get(), keep_exif=self.keep.get())
