"""界面像素以 1080p、96 DPI 为基准，与导出像素分开。"""


def text_pixels(height, dpi):
    # 高分屏低缩放时保证可读性。系统已放大时取两者较大值，避免叠乘。
    resolution = min(28, 17 + max(0, height - 1080) / 100)
    return round(max(resolution, 16 * dpi / 96))


def configure_display(root):
    from tkinter import font
    size = text_pixels(root.winfo_screenheight(), root.winfo_fpixels("1i"))
    root.ui_scale = size / 17
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                 "TkCaptionFont", "TkFixedFont", "TkIconFont"):
        font.nametofont(name, root=root).configure(size=-size)


def px(widget, value):
    return round(value * getattr(widget._root(), "ui_scale", 1))
