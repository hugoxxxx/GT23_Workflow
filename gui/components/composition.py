"""画幅快捷键、位置控制与照片拖动。"""
from gui import palette
from gui.components.free_frame import FreeFrame
from gui.components.title_drag import TitleDrag
from gui.display import px
import tkinter as tk
import ttkbootstrap as ttk
from PIL import ImageTk


class Composition(ttk.Frame):
    def __init__(self, parent, panel):
        super().__init__(parent)
        self.panel = panel
        self.canvas = panel.preview_canvas
        self.vars = (panel.h_offset_var, panel.v_offset_var)
        self.geometry_data = self.drag = None
        self.ratios = ("Original", "1:1", "4:5", "3:4", "3:2", "16:9", "9:16")
        modes = ttk.Frame(self)
        modes.pack(fill="x", pady=(0, 4))
        self.mode_buttons = []
        for mode in ("fit", "fill"):
            button = ttk.Radiobutton(modes, variable=panel.framing_var, value=mode,
                                     bootstyle="primary-outline-toolbutton",
                                     command=panel._on_ratio_changed_aesthetic)
            button.pack(side="left", expand=True, fill="x", padx=2)
            self.mode_buttons.append(button)
        self.bar = tk.Canvas(self, width=1, height=px(self, 68), highlightthickness=0)
        self.bar.pack(fill="x")
        self.bar.bind("<Configure>", self.draw_bar)
        self.bar.bind("<Button-1>", self.choose)
        self.bar.configure(cursor="hand2")
        self.note = ttk.Label(self, foreground=palette.MUTED, anchor="center")
        self.note.pack(fill="x", pady=(2, 3))
        self.clip = tk.Canvas(self.canvas, borderwidth=0, highlightthickness=0, cursor="fleur")
        self.position_controls = ttk.Frame(self)
        self.pad = ttk.Frame(self.position_controls)
        self.pad.pack(side="right", padx=5)
        self.buttons = []
        for i, icon in enumerate("↖↑↗←◎→↙↓↘"):
            x, y = i % 3 - 1, i // 3 - 1
            button = ttk.Button(self.pad, text=icon, width=2, padding=(2, 1),
                                bootstyle="dark-outline",
                                command=lambda a=x, b=y: self.move(a * 100, b * 100))
            button.grid(row=i // 3, column=i % 3, padx=1, pady=1)
            self.buttons.append((button, x, y))
        self.controls = []
        for axis, var in enumerate(self.vars):
            row = ttk.Frame(self.position_controls)
            row.pack(fill="x", expand=True)
            label = ttk.Label(row, width=4)
            label.pack(side="left")
            entry = ttk.Entry(row, textvariable=var, width=4, justify="center")
            ttk.Label(row, text="%").pack(side="right")
            entry.pack(side="right")
            entry.bind("<Return>", lambda e: panel.on_params_changed())
            entry.bind("<FocusOut>", lambda e: panel.on_params_changed())
            scale = ttk.Scale(row, from_=-100, to=100, variable=var, bootstyle="primary",
                              command=lambda value, v=var: self.slide(v, value))
            scale.bind("<ButtonPress-1>", lambda e: self.start(None))
            scale.bind("<ButtonRelease-1>", self.end_slide)
            scale.pack(fill="x", expand=True, padx=6)
            self.controls.append((label, scale, entry))
        self.free = FreeFrame(self)
        self.titles = TitleDrag(self)
        self.canvas.bind("<Motion>", self.titles.hover, add="+")
        self.canvas.bind("<ButtonPress-1>", self.start)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Double-Button-1>", self.double_click)
        self.update_language()
        self.set_geometry(None)

    def update_language(self):
        zh = self.panel.lang == "zh"
        self.mode_buttons[0].configure(text="完整显示" if zh else "Fit photo")
        self.mode_buttons[1].configure(text="填充画框 · 裁切" if zh else "Fill · Crop")
        for i, (label, _, _) in enumerate(self.controls):
            label.config(text=(("水平", "垂直") if self.panel.lang == "zh" else ("X", "Y"))[i])
        self.describe()
        self.draw_bar()

    def draw_bar(self, event=None):
        c = self.bar
        c.delete("all")
        colors = ttk.Style().colors
        c.configure(bg=colors.bg)
        width = c.winfo_width() / (len(self.ratios) + 1)
        current = self.panel.target_ratio_var.get().split(" ")[0]
        for i, name in enumerate((*self.ratios, "↻")):
            x = width * (i + .5)
            active = current == name or i == 0 and ":" not in current
            ink = palette.ACCENT if active else palette.MUTED
            if active:
                half = min(width / 2 - 1, px(self, 26))
                c.create_rectangle(x-half, px(self, 2), x+half, px(self, 66),
                                   fill=palette.TINT, outline="")
            if name == "↻":
                c.create_text(x, px(self, 32), text=name, fill=ink, font=("Segoe UI", -px(self, 23)))
                continue
            a, b = map(int, name.split(":")) if i else (4, 3)
            k = px(self, 12) / max(a, b)
            c.create_rectangle(x-a*k, px(self, 18)-b*k, x+a*k, px(self, 18)+b*k, outline=ink,
                               dash=() if i else (3, 2), width=px(self, 2))
            label = name if i else ("自由" if self.panel.lang == "zh" else "Free")
            c.create_text(x, px(self, 48), text=label, fill=ink, font=("Segoe UI", -px(self, 15), "bold"))
            if active:
                c.create_line(x-px(self, 17), px(self, 65), x+px(self, 17), px(self, 65),
                              fill=palette.RATIO_MARK, width=px(self, 3))

    def choose(self, event):
        i = int(event.x * (len(self.ratios) + 1) / self.bar.winfo_width())
        if i == len(self.ratios):
            ratio = self.panel.target_ratio_var.get().split(" ")[0]
            if ":" not in ratio:
                return
            value = ":".join(reversed(ratio.split(":")))
        elif 0 <= i < len(self.ratios):
            value = self.ratios[i] if i else ("原图 (自由)" if self.panel.lang == "zh" else "Original")
        else:
            return
        self.panel.target_ratio_var.set(value)
        self.draw_bar()

    def set_geometry(self, data):
        self.titles.cancel()
        self.free.cancel()
        self.clip.place_forget()
        if ":" in self.panel.target_ratio_var.get():
            self.position_controls.pack(fill="x")
        else:
            self.position_controls.pack_forget()
        self.mode_buttons[1].configure(state="normal" if ":" in self.panel.target_ratio_var.get() else "disabled")
        self.geometry_data = data
        self.drag = None
        travel = data["travel"] if data else (0, 0)
        self.axes = tuple(n > 4 for n in travel)
        for enabled, (_, scale, entry) in zip(self.axes, self.controls):
            for widget in (scale, entry):
                widget.config(state="normal" if enabled else "disabled")
        for btn, x, y in self.buttons:
            enabled = (not x or self.axes[0]) and (not y or self.axes[1])
            btn.config(state="normal" if enabled else "disabled")
        self.canvas.configure(cursor="fleur" if any(self.axes) else "arrow")
        if hasattr(self.panel, "preview_frame"):
            self.describe()
        self.draw_bar()

    def describe(self):
        zh = self.panel.lang == "zh"
        if not self.geometry_data:
            text = "预览" if zh else "Preview"
        elif self.free.enabled:
            text = ("预览   /   拖照片或外框 · Shift 锁方向" if zh else
                    "Drag photo or frame · Shift locks axis")
        elif any(self.axes):
            direction = ("左右" if self.axes[0] else "上下") if zh else ("horizontally" if self.axes[0] else "vertically")
            text = f"预览   /   {direction}拖动照片，双击归零" if zh else f"Drag {direction} · Double-click to reset"
        else:
            text = "预览   /   选择比例，留白充足时可移动照片" if zh else "Preview   /   Choose a fixed ratio to reposition"
        if self.titles.layers:
            text += " · 拖标题排版，双击复位" if zh else " · Drag titles, double-click to reset"
        self.panel.preview_frame.configure(text=text)
        self.show_margins()

    def show_margins(self):
        g = self.geometry_data
        zh = self.panel.lang == "zh"
        if not g:
            self.note.configure(text="")
            return
        dx, dy = g["extra"]
        if self.free.enabled:
            if self.panel.sync_lr_var.get() and sum(g["actual"][:2]):
                note = "横向移动照片会解除左右同步" if zh else "Moving sideways unlinks left and right"
            else:
                note = "拖外框调整留白，按 Esc 取消拖动" if zh else "Drag edges for space · Esc to cancel"
            values = g["actual"]
        elif g["crop"]:
            note = (f"裁切范围   横向 {dx} · 纵向 {dy} px" if zh else f"Crop   X {dx} · Y {dy} px")
            values = g["actual"]
        else:
            from core.layout.calculator import LayoutCalculator
            offsets = (self.panel._get_int_safe(v) for v in self.vars)
            extra = LayoutCalculator.distribute_extra_space(dx, dy, *offsets)
            values = tuple(a+b for a, b in zip(g["base"], extra))
            note = ("完整保留原片" if zh else "Full image")
            if dx > 4 and self.panel.sync_lr_var.get():
                minimum = (dx + sum(g["base"][:2])) // 2
                note = (f"居中时每侧至少 {minimum} px · 贴边请选择填充" if zh
                        else f"Centered sides ≥ {minimum} px · Use Fill for zero")
            elif dx or dy:
                note = (f"补白   左右共 {dx} · 上下共 {dy} px" if zh else f"Extra space   X {dx} · Y {dy} px")
        self.note.configure(text=note)
        self.panel.settings_group.show_margins(values, g["edge"])

    def slide(self, var, value):
        value = round(float(value))
        var.set(0 if abs(value) <= 2 else value)
        if self.drag:
            self._position_tile()
        else:
            self.panel.on_params_changed()

    def end_slide(self, event):
        if self.drag:
            self.drag = None
            self.panel.on_params_changed()

    def move(self, x, y):
        if self.free.enabled:
            if not self.panel.preview_after_id and not self.panel._is_loading_preview:
                self.free.center()
            return
        for var, value, enabled in zip(self.vars, (x, y), self.axes):
            var.set(value if enabled else 0)
        self.panel.on_params_changed()

    def double_click(self, event):
        if not self.geometry_data:
            return
        title = self.titles.hit(event)
        if title:
            return self.titles.reset(title)
        if self.free.enabled:
            box = self.canvas.bbox("photo")
            if not box or self.free.hit(event, box) != "move":
                return self.start(event)
        self.move(0, 0)

    def start(self, event):
        if event is not None and self.panel.can_add_from_preview:
            self.panel.on_thumbnail_add()
            return "break"
        p, g = self.panel, self.geometry_data
        if not g or p.preview_after_id or p._is_loading_preview:
            return
        image = p._current_preview_pil
        if not image:
            return
        box = self.canvas.bbox("photo")
        if not box:
            return
        if event:
            title = self.titles.hit(event)
            if title:
                return self.titles.start(title, event)
        if self.free.enabled:
            if event:
                self.free.start(event, box)
            return
        if not any(self.axes):
            return
        x, y = g["position"]
        w, h = g["photo"]
        sx, sy = (box[2]-box[0])/image.width, (box[3]-box[1])/image.height
        x0, y0 = box[0]+x*sx, box[1]+y*sy
        if event and not (x0 <= event.x <= x0+w*sx and y0 <= event.y <= y0+h*sy):
            return
        tw, th = g["travel"]
        self.drag = (event.x if event else 0, event.y if event else 0,
                     *(p._get_int_safe(var) for var in self.vars), tw*sx, th*sy)
        if g["crop"]:
            # 预缩放一次，在固定孔径内移动图层，不在每个鼠标事件中重新解码或裁剪。
            width, height = max(1, round(w*sx)), max(1, round(h*sy))
            full_size = (width+round(tw*sx), height+round(th*sy))
            self.tile = ImageTk.PhotoImage(g["source"].resize(full_size))
            self.clip.delete("all")
            self.clip.place(x=round(x0), y=round(y0), width=width, height=height)
            self.moving = self.clip.create_image(0, 0, image=self.tile, anchor="nw")
            self._position_tile()
            for k in (1/3, 2/3):
                self.clip.create_line(width*k, 0, width*k, height, fill="white", dash=(4, 4))
                self.clip.create_line(0, height*k, width, height*k, fill="white", dash=(4, 4))
            return
        self.tile = ImageTk.PhotoImage(self.titles.clean_crop((x, y, x+w, y+h)).resize(
            (max(1, round(w*sx)), max(1, round(h*sy)))))
        c = self.canvas
        c.create_rectangle(*box, fill=palette.TINT, outline=palette.ACCENT, tags="guide")
        ox, oy = g["origin"]
        self.bounds = box[0]+ox*sx, box[1]+oy*sy
        a, b = self.bounds
        c.create_rectangle(a,b,a+(w+tw)*sx,b+(h+th)*sy,outline=palette.ACCENT,dash=(5,3),tags="guide")
        self.moving = c.create_image(x0,y0,image=self.tile,anchor="nw",tags="guide")
        for k in (1/3, 1/2, 2/3):
            u, v = a+(w+tw)*sx*k, b+(h+th)*sy*k
            c.create_line(u,b,u,b+(h+th)*sy,fill=palette.ACCENT,dash=(3,5),tags="guide")
            c.create_line(a,v,a+(w+tw)*sx,v,fill=palette.ACCENT,dash=(3,5),tags="guide")

    def motion(self, event):
        if self.titles.active:
            return self.titles.motion(event)
        if self.free.handle:
            return self.free.motion(event)
        if not self.drag:
            return
        x, y, px, py, dx, dy = self.drag
        for i, (value, delta, travel) in enumerate(((px,event.x-x,dx),(py,event.y-y,dy))):
            value = round(value+200*delta/travel) if self.axes[i] and travel else 0
            value = 0 if abs(value) <= 3 else max(-100, min(100, value))
            self.vars[i].set(value)
        self._position_tile()

    def _position_tile(self):
        travel = self.drag[-2:]
        values = [self.panel._get_int_safe(var) for var in self.vars]
        if self.geometry_data["crop"]:
            self.clip.coords(self.moving, *(round(d)*(v-100)/200 for d, v in zip(travel, values)))
        else:
            self.canvas.coords(self.moving, *(a+d*(v+100)/200 for a, d, v in zip(self.bounds, travel, values)))
            self.show_margins()

    def release(self, event):
        if self.titles.active:
            return self.titles.release(event)
        if self.free.handle:
            return self.free.release(event)
        if self.drag:
            self.motion(event)
            self.drag = None
            self.panel.on_params_changed()
