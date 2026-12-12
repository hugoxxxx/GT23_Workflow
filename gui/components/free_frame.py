"""自由构图。鼠标移动期间只更新画布图层，松手后提交四边数值。"""
import sys
from PIL import ImageTk

from gui import palette
from gui.display import px


def drag_axis(dx, dy, previous, threshold, shift=False):
    """用屏幕距离判断方向。解锁角度稍宽，避免在临界角度反复切换。"""
    x, y = abs(dx), abs(dy)
    if max(x, y) < threshold:
        return None
    if shift:
        return previous or ("x" if x >= y else "y")
    major, minor = max(x, y), min(x, y)
    axis = "x" if x >= y else "y"
    tolerance = min(6 * threshold, major / 3) if previous == axis else min(4 * threshold, major / 5)
    return axis if minor <= tolerance else None


def adjust_margins(base, handle, dx, dy, limit, snap, linked):
    """按成品像素计算；移动照片只重新分配同一轴上的留白。"""
    result = list(base)
    for i, delta, low, high in ((0, dx, "w", "e"), (2, dy, "n", "s")):
        a, b = base[i:i+2]
        if not delta:
            continue
        if handle == "move":
            total = a + b
            start, end = max(0, total-limit), min(total, limit)
            value = max(start, min(end, a+delta))
            nearest = min((start, end, total//2), key=lambda n: abs(value-n))
            if abs(nearest-value) <= snap:
                value = nearest
            result[i:i+2] = value, total-value
        elif low in handle or high in handle:
            j = i if low in handle else i+1
            value = base[j] + (-delta if j == i else delta)
            opposite = base[i+1] if j == i else base[i]
            if value <= snap:
                value = 0
            elif not (i == 0 and linked) and abs(value-opposite) <= snap:
                value = opposite
            result[j] = min(limit, value)
            if i == 0 and linked:
                result[1-j] = result[j]
    return tuple(result)


class FreeFrame:
    def __init__(self, composer):
        self.owner = composer
        self.panel = composer.panel
        self.canvas = composer.canvas
        self.handle = None
        self.canvas.bind("<Motion>", self.hover)
        self.canvas.bind("<Leave>", lambda e: self.canvas.delete("handles"))
        self.canvas.bind("<Escape>", self.cancel)
        self.canvas.bind("<Unmap>", self.cancel, add="+")

    @property
    def enabled(self):
        return self.owner.geometry_data is not None and ":" not in self.panel.target_ratio_var.get()

    def hit(self, event, box):
        l, t, r, b = box
        x, y = event.x, event.y
        pad = px(self.canvas, 7)
        if not (l-pad <= x <= r+pad and t-pad <= y <= b+pad):
            return ""
        side = "w" if abs(x-l) <= pad else "e" if abs(x-r) <= pad else ""
        end = "n" if abs(y-t) <= pad else "s" if abs(y-b) <= pad else ""
        if side or end:
            return end + side
        g = self.owner.geometry_data
        a, z, u, v = g["actual"]
        w, h = g["output"]
        if l+a*(r-l)/w <= x <= r-z*(r-l)/w and t+u*(b-t)/h <= y <= b-v*(b-t)/h:
            return "move"
        return ""

    def hover(self, event):
        if not self.enabled or self.handle:
            return
        c = self.canvas
        box = c.bbox("photo")
        if not box:
            return
        handle = self.hit(event, box)
        c.delete("handles")
        cursor = "fleur" if handle == "move" else "arrow"
        if handle and handle != "move":
            cursor = ("sb_h_double_arrow" if handle in ("w", "e") else "sb_v_double_arrow")
            if len(handle) == 2:
                cursor = ("size_nw_se" if handle in ("nw", "se") else "size_ne_sw") if sys.platform == "win32" else "crosshair"
            self.handles(box)
        if c.cget("cursor") != cursor:
            c.configure(cursor=cursor)

    def handles(self, box):
        c = self.canvas
        l, t, r, b = box
        d = px(c, 4)
        if not self.handle:
            c.create_rectangle(*box, outline=palette.ACCENT, tags="handles")
        for x in (l, (l+r)/2, r):
            for y in (t, (t+b)/2, b):
                if x in (l, r) or y in (t, b):
                    c.create_rectangle(x-d, y-d, x+d, y+d, fill=palette.FIELD,
                                       outline=palette.ACCENT, tags="handles")

    def start(self, event, box):
        self.handle = self.hit(event, box)
        if not self.handle:
            return
        self.canvas.focus_set()
        self.canvas.delete("handles")
        self.box = box
        self.origin = event.x, event.y
        self.axis = None
        self.guide_key = None
        self.values = self.owner.geometry_data["actual"]
        self.tile = None
        self.limit_hit = False

    def guides(self, box, sx, sy):
        """三分线与中线以画框为准。红线标记锁定方向、居中及贴边。"""
        c = self.canvas
        l, t, r, b = box
        left, right, top, bottom = self.values
        x, y = (l+r)/2, (t+b)/2
        vertical, horizontal = set(), set()
        if abs(left-right) <= 1:
            vertical.add(round(x))
        if abs(top-bottom) <= 1:
            horizontal.add(round(y))
        if self.axis == "x":
            line = y+(top-bottom)*sy/2 if self.handle == "move" else (t if "n" in self.handle else b)
            horizontal.add(round(line))
        elif self.axis == "y":
            line = x+(left-right)*sx/2 if self.handle == "move" else (l if "w" in self.handle else r)
            vertical.add(round(line))
        if not left:
            vertical.add(round(l))
        if not right:
            vertical.add(round(r))
        if not top:
            horizontal.add(round(t))
        if not bottom:
            horizontal.add(round(b))

        # 移动照片时画框通常不变，复用已有网格。
        key = (box, vertical, horizontal)
        if key == self.guide_key:
            return
        self.guide_key = key
        c.delete("alignment")
        for is_vertical, start, end, markers in ((True, l, r, vertical), (False, t, b, horizontal)):
            grid = {round(start+(end-start)*k) for k in (1/3, 1/2, 2/3)}
            for pos in grid | markers:
                coords = (pos, t, pos, b) if is_vertical else (l, pos, r, pos)
                active = pos in markers
                width = px(c, 1) if active else 1
                dash = () if active else (4, 5)
                c.create_line(*coords, fill=palette.FIELD if active else palette.ACCENT,
                              width=width+1, dash=dash, tags="alignment")
                c.create_line(*coords, fill=palette.RATIO_MARK if active else palette.FIELD,
                              width=width, dash=dash, tags="alignment")

    def motion(self, event):
        c, p, g = self.canvas, self.panel, self.owner.geometry_data
        l, t, r, b = self.box
        w, h = g["output"]
        sx, sy = (r-l)/w, (b-t)/h
        dx, dy = event.x-self.origin[0], event.y-self.origin[1]
        threshold = px(c, 3)
        previous = self.axis
        if self.handle == "move" or len(self.handle) == 2:
            if self.handle == "move":
                left, right, top, bottom = g["actual"]
                if not (left or right):
                    dx = 0
                if not (top or bottom):
                    dy = 0
            self.axis = drag_axis(dx, dy, previous, threshold, shift=bool(event.state & 1))
            if self.axis == "x":
                dy = 0
            elif self.axis == "y":
                dx = 0
        dx = round(dx/sx) if abs(dx) >= threshold else 0
        dy = round(dy/sy) if abs(dy) >= threshold else 0
        base = g["actual"]
        values = adjust_margins(base, self.handle, dx, dy, g["edge"],
                                round(threshold/min(sx, sy)), p.sync_lr_var.get())
        dl, dr, dt, db = (n-old for n, old in zip(values, base))
        size = w+dl+dr, h+dt+db
        if size[0]*size[1] > 85_000_000:
            self.limit_hit = True
            self.owner.note.configure(text="画布已达大小限制" if p.lang == "zh" else "Canvas size limit reached")
            return
        if self.limit_hit:
            self.owner.show_margins()
            self.limit_hit = False
        elif values == self.values and (self.tile is None or self.axis == previous):
            return
        self.values = values
        if self.tile is None:
            x, y = g["position"]
            pw, ph = g["photo"]
            photo = self.owner.titles.clean_crop((x, y, x+pw, y+ph))
            dims = max(1, round((w-sum(base[:2]))*sx)), max(1, round((h-sum(base[2:]))*sy))
            self.tile = ImageTk.PhotoImage(photo.resize(dims))
            c.itemconfigure("photo", state="hidden")
            self.frame = c.create_rectangle(*self.box, fill=palette.FIELD, outline=palette.ACCENT, tags="guide")
            self.moving = c.create_image(0, 0, image=self.tile, anchor="nw", tags="guide")
        box = self.box if self.handle == "move" else (l-dl*sx, t-dt*sy, r+dr*sx, b+db*sy)
        c.coords(self.frame, *box)
        c.coords(self.moving, box[0]+values[0]*sx, box[1]+values[2]*sy)
        c.delete("handles")
        self.guides(box, sx, sy)
        self.handles(box)
        p.settings_group.show_margins(values, g["edge"])
        p._update_preview_info(*size)

    def cancel(self, event=None):
        self.canvas.delete("alignment", "handles")
        if self.handle:
            self.handle = self.tile = None
            self.canvas.delete("guide")
            self.canvas.itemconfigure("photo", state="normal")
            g = self.owner.geometry_data
            self.owner.show_margins()
            if self.panel.current_image_path:
                self.panel._update_preview_info(*g["output"])

    def release(self, event):
        self.motion(event)
        if self.values == self.owner.geometry_data["actual"]:
            self.cancel()
            return
        self.canvas.delete("alignment", "handles")
        self.handle = None
        self.commit(self.values)

    def center(self):
        self.cancel()
        l, r, t, b = self.owner.geometry_data["actual"]
        self.commit(((l+r)//2, (l+r+1)//2, (t+b)//2, (t+b+1)//2))

    def commit(self, values):
        p, g = self.panel, self.owner.geometry_data
        if values[:2] != g["actual"][:2] and abs(values[0]-values[1]) > 1:
            p.sync_lr_var.set(False)
        keys = ("left", "right", "top", "bottom")
        updates = {key+"_px": value*4500/g["edge"]
                   for key, value, old in zip(keys, values, g["actual"]) if value != old}
        if updates:
            p._apply_config_to_ui(updates)
            p.on_params_changed()
