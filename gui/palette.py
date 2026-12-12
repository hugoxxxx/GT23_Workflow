"""浅色工作区。看图底色保持中性，避免影响照片颜色判断。"""
from ttkbootstrap.style import ThemeDefinition
from gui.display import px

PAPER = "#F7F5F1"
FIELD = "#FFFFFF"
CANVAS = "#DCDCDC"
INK = "#242323"
MUTED = "#544F49"
LINE = "#CEC8BD"
ACCENT = "#292827"
RATIO_MARK = "#B82C20"
TINT = "#E1D8C8"
HOVER = "#F0EBE3"
DISABLED = "#746F67"
SUCCESS = "#665D4E"
DANGER = "#A43836"


def install(style, root):
    name = "gt23light"
    if name not in style.theme_names():
        style.register_theme(ThemeDefinition(name, dict(
            primary=ACCENT, secondary=MUTED, success=SUCCESS, info=ACCENT,
            warning="#955719", danger=DANGER, light="#F1EEE8", dark=INK,
            bg=PAPER, fg=INK, selectbg=ACCENT, selectfg=FIELD,
            border=LINE, inputfg=INK, inputbg=FIELD, active=TINT)))
    style.theme_use(name)
    root.configure(background=PAPER)


def finish_styles(style, root):
    """在 ttkbootstrap 创建控件样式后统一设置状态色。"""
    padding = (px(root, 18), px(root, 7))
    style.map("TNotebook.Tab", padding=[("", padding)],
              background=[("selected", ACCENT), ("active", TINT), ("", PAPER)],
              foreground=[("selected", FIELD), ("", MUTED)],
              lightcolor=[("selected", ACCENT), ("", PAPER)],
              bordercolor=[("selected", ACCENT), ("", LINE)])
    style.configure("TLabelframe.Label", foreground=INK, font="TkHeadingFont")
    style.configure("TLabelframe", bordercolor="#E3DFD7")
    for field in ("TEntry", "TCombobox"):
        style.map(field, foreground=[("disabled", DISABLED)])
    for key in ("primary.Outline.Toolbutton", "dark.Outline.TButton", "primary.Outline.TButton"):
        normal = ACCENT if key == "primary.Outline.TButton" else MUTED
        style.configure(key, relief="flat", foreground=normal, background=FIELD,
                        bordercolor=LINE, lightcolor=FIELD, darkcolor=FIELD)
        bg = [("disabled", PAPER), ("pressed", TINT), ("selected", TINT),
              ("hover", HOVER), ("", FIELD)]
        style.map(key, background=bg, lightcolor=bg, darkcolor=bg,
                  foreground=[("disabled", DISABLED), ("selected", ACCENT),
                              ("hover", ACCENT), ("", normal)],
                  bordercolor=[("disabled", "#E5E1DB"), ("focus", ACCENT),
                               ("selected", ACCENT), ("hover", "#A69983"), ("", LINE)],
                  focuscolor=[("", ACCENT)])
        if key.endswith("Toolbutton"):
            style.configure(key, padding=(px(root, 6), px(root, 5)))
