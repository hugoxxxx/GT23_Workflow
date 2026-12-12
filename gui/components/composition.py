"""画幅快捷键、位置控制与照片拖动。"""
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
        self.bar = tk.Canvas(self, width=1, height=61, highlightthickness=0)
        self.bar.pack(fill="x")
        self.bar.bind("<Configure>", self.draw_bar)
        self.bar.bind("<Button-1>", self.choose)
        self.bar.configure(cursor="hand2")
        self.pad = ttk.Frame(self)
        self.pad.pack(side="right", padx=5)
        self.buttons = []
        for i, icon in enumerate("↖↑↗←◎→↙↓↘"):
            x, y = i % 3 - 1, i // 3 - 1
            button = ttk.Button(self.pad, text=icon, width=2, padding=(2, 1),
                                bootstyle="light-outline",
                                command=lambda a=x, b=y: self.move(a * 100, b * 100))
            button.grid(row=i // 3, column=i % 3, padx=1, pady=1)
            self.buttons.append((button, x, y))
        self.controls = []
        for axis, var in enumerate(self.vars):
            row = ttk.Frame(self)
            row.pack(fill="x", expand=True)
            label = ttk.Label(row, width=4)
            label.pack(side="left")
            entry = ttk.Entry(row, textvariable=var, width=4, justify="center")
            ttk.Label(row, text="%").pack(side="right")
            entry.pack(side="right")
            entry.bind("<Return>", lambda e: panel.on_params_changed())
            entry.bind("<FocusOut>", lambda e: panel.on_params_changed())
            scale = ttk.Scale(row, from_=-100, to=100, variable=var, bootstyle="warning",
                              command=lambda value, v=var: self.slide(v, value))
            scale.bind("<ButtonPress-1>", lambda e: self.start(None))
            scale.bind("<ButtonRelease-1>", self.end_slide)
            scale.pack(fill="x", expand=True, padx=6)
            self.controls.append((label, scale, entry))
        self.canvas.bind("<ButtonPress-1>", self.start)
        self.canvas.bind("<B1-Motion>", self.motion)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Double-Button-1>", lambda e: self.move(0, 0))
        self.update_language()
        self.set_geometry(None)

    def update_language(self):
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
            ink = "#E4AB63" if active else colors.fg
            if name == "↻":
                c.create_text(x, 28, text=name, fill=ink, font=("Segoe UI", 15))
                continue
            a, b = map(int, name.split(":")) if i else (4, 3)
            k = 11 / max(a, b)
            c.create_rectangle(x-a*k, 17-b*k, x+a*k, 17+b*k, outline=ink,
                               dash=() if i else (3, 2), width=2)
            label = name if i else ("自由" if self.panel.lang == "zh" else "Free")
            c.create_text(x, 44, text=label, fill=ink, font=("Segoe UI", -13, "bold"))
            if active:
                c.create_line(x-16, 58, x+16, 58, fill=ink, width=2)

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
        elif any(self.axes):
            direction = ("左右" if self.axes[0] else "上下") if zh else ("horizontally" if self.axes[0] else "vertically")
            text = f"预览   /   {direction}拖动照片，双击归零" if zh else f"Drag {direction} · Double-click to reset"
        else:
            text = "预览   /   选择比例，留白充足时可移动照片" if zh else "Preview   /   Choose a fixed ratio to reposition"
        self.panel.preview_frame.configure(text=text)

    def slide(self, var, value):
        value = round(float(value))
        var.set(0 if abs(value) <= 2 else value)
        if self.drag:
            self.canvas.coords(self.moving, *[self.bounds[i] + travel * (self.vars[i].get()+100)/200
                                              for i, travel in enumerate(self.drag[-2:])])
        else:
            self.panel.on_params_changed()

    def end_slide(self, event):
        if self.drag:
            self.drag = None
            self.panel.on_params_changed()

    def move(self, x, y):
        for var, value, enabled in zip(self.vars, (x, y), self.axes):
            var.set(value if enabled else 0)
        self.panel.on_params_changed()

    def start(self, event):
        p, g = self.panel, self.geometry_data
        if not g or not any(self.axes) or p.preview_after_id or p._is_loading_preview:
            return
        image = p._current_preview_pil
        if not image:
            return
        box = self.canvas.bbox("photo")
        if not box:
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
        self.tile = ImageTk.PhotoImage(image.crop((x, y, x+w, y+h)).resize(
            (max(1, round(w*sx)), max(1, round(h*sy)))))
        c = self.canvas
        c.create_rectangle(*box, fill="#32383E", outline="#555E67", tags="guide")
        ox, oy = g["origin"]
        self.bounds = box[0]+ox*sx, box[1]+oy*sy
        a, b = self.bounds
        c.create_rectangle(a,b,a+(w+tw)*sx,b+(h+th)*sy,outline="#E4AB63",dash=(5,3),tags="guide")
        self.moving = c.create_image(x0,y0,image=self.tile,anchor="nw",tags="guide")
        for k in (1/3, 1/2, 2/3):
            u, v = a+(w+tw)*sx*k, b+(h+th)*sy*k
            c.create_line(u,b,u,b+(h+th)*sy,fill="#E4AB63",dash=(3,5),tags="guide")
            c.create_line(a,v,a+(w+tw)*sx,v,fill="#E4AB63",dash=(3,5),tags="guide")

    def motion(self, event):
        if not self.drag:
            return
        x, y, px, py, dx, dy = self.drag
        coords = []
        for i, (value, delta, travel) in enumerate(((px,event.x-x,dx),(py,event.y-y,dy))):
            value = round(value+200*delta/travel) if self.axes[i] and travel else 0
            value = 0 if abs(value) <= 3 else max(-100, min(100, value))
            self.vars[i].set(value)
            coords.append(self.bounds[i]+travel*(value+100)/200)
        self.canvas.coords(self.moving, *coords)

    def release(self, event):
        if self.drag:
            self.motion(event)
            self.drag = None
            self.panel.on_params_changed()
