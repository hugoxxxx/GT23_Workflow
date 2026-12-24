"""主副标题独立拖动。坐标以不含外阴影的画布为基准。"""
from PIL import ImageTk

from gui import palette
from gui.components.free_frame import drag_axis
from gui.display import px


class TitleDrag:
    def __init__(self, owner):
        self.owner = owner
        self.panel = owner.panel
        self.canvas = owner.canvas
        self.active = None
        self.images = []
        self.canvas.bind("<Escape>", self.cancel, add="+")
        self.canvas.bind("<Unmap>", self.cancel, add="+")
        self.canvas.bind("<Leave>", lambda e: self.canvas.delete("title_focus"), add="+")

    @property
    def layers(self):
        return (self.owner.geometry_data or {}).get("titles", {})

    def transform(self):
        box = self.canvas.bbox("photo")
        image = self.panel._current_preview_pil
        l, t, r, b = box
        sx, sy = (r-l)/image.width, (b-t)/image.height
        rim = self.owner.geometry_data["shadow"]//2
        self.scale = sx, sy
        self.bounds = l+rim*sx, t+rim*sy, r-rim*sx, b-rim*sy
        geometry = self.owner.geometry_data
        x, y = geometry["position"]
        w, h = geometry["photo"]
        self.photo = l+x*sx, t+y*sy, l+(x+w)*sx, t+(y+h)*sy
        self.rects = {}
        for key, layer in self.layers.items():
            x, y = layer["xy"]
            w, h = layer["image"].size
            self.rects[key] = (l+x*sx, t+y*sy, l+(x+w)*sx, t+(y+h)*sy)

    def hit(self, event):
        if not self.layers or not self.canvas.bbox("photo"):
            return None
        self.transform()
        pad = px(self.canvas, 3)
        for margin in (0, pad):
            for key in reversed(self.rects):
                x, y, r, b = self.rects[key]
                if x-margin <= event.x <= r+margin and y-margin <= event.y <= b+margin:
                    return key

    def hover(self, event):
        if not self.owner.geometry_data:
            return
        c = self.canvas
        c.delete("title_focus")
        if self.owner.free.handle or self.owner.drag or self.active:
            return
        key = self.hit(event)
        if key:
            c.delete("handles")
            c.configure(cursor="fleur")
            c.create_rectangle(*self.rects[key], dash=(4, 3), outline=palette.RATIO_MARK, tags="title_focus")
        elif not self.owner.free.enabled:
            c.configure(cursor="fleur" if any(self.owner.axes) else "arrow")

    def start(self, key, event):
        self.cancel()
        self.canvas.focus_set()
        self.canvas.delete("handles")
        self.active = key
        self.origin = event.x, event.y
        self.axis = None
        self.offset = None

    def clean_crop(self, rect):
        """移动照片时不把叠在照片上的标题烘入照片。"""
        image = self.panel._current_preview_pil.crop(rect)
        for layer in reversed(self.layers.values()):
            x, y = layer["xy"]
            image.paste(layer["under"], (x-rect[0], y-rect[1]))
        return image

    def show_layers(self):
        # 先按相反顺序覆盖原位置，再把透明图层按绘制顺序放回。
        def tile(key):
            x, y, r, b = self.rects[key]
            size = max(1, round(r-x)), max(1, round(b-y))
            image = ImageTk.PhotoImage(self.layers[key]["image"].resize(size))
            self.images.append(image)
            return self.canvas.create_image(x, y, image=image, anchor="nw", tags="title_layer")

        # 额外覆盖缩放滤镜产生的边缘像素。
        source = self.panel._current_preview_pil
        left, top = self.canvas.bbox("photo")[:2]
        sx, sy = self.scale
        for layer in self.layers.values():
            x, y = layer["xy"]
            w, h = layer["image"].size
            pad = max(4, round(3/min(sx, sy)))
            rect = (max(0, x-pad), max(0, y-pad), min(source.width, x+w+pad), min(source.height, y+h+pad))
            patch = self.clean_crop(rect)
            dims = max(1, round(patch.width*sx)), max(1, round(patch.height*sy))
            image = ImageTk.PhotoImage(patch.resize(dims))
            self.images.append(image)
            self.canvas.create_image(left+rect[0]*sx, top+rect[1]*sy, image=image,
                                     anchor="nw", tags="title_layer")
        for key in self.layers:
            item = tile(key)
            if key == self.active:
                self.moving = item
        self.canvas.tag_raise(self.moving)

    def motion(self, event):
        c = self.canvas
        dx, dy = event.x-self.origin[0], event.y-self.origin[1]
        threshold = px(c, 3)
        if max(abs(dx), abs(dy)) < threshold:
            self.clear_layers()
            self.offset = self.axis = None
            return
        if not self.images:
            self.show_layers()
        self.axis = drag_axis(dx, dy, self.axis, threshold, bool(event.state & 1))
        c.delete("title_focus")
        rect = self.rects[self.active]
        l, t, r, b = self.bounds
        layer = self.layers[self.active]
        offsets, position = [], []
        for i, delta in enumerate((dx, dy)):
            low, high = self.bounds[i], self.bounds[i+2]
            length = rect[i+2]-rect[i]
            locked = self.axis == ("y" if i == 0 else "x")
            value = rect[i] if locked else rect[i]+delta
            targets = [((low+high)/2-length/2, (low+high)/2)]
            targets.extend(((self.photo[i], self.photo[i]),
                            (self.photo[i+2]-length, self.photo[i+2])))
            for other, box in self.rects.items():
                if other != self.active:
                    a, z = box[i], box[i+2]
                    targets.extend(((a, a), (z-length, z), ((a+z-length)/2, (a+z)/2)))
            target, line = min(targets, key=lambda pair: abs(pair[0]-value))
            if locked or abs(value-target) <= threshold:
                if locked:
                    line = value+length/2
                else:
                    value = target
                coords = (line,t,line,b) if i == 0 else (l,line,r,line)
                c.create_line(*coords, fill=palette.RATIO_MARK, width=px(c, 1), tags="title_focus")
            value = max(low, min(high-length, value))
            position.append(value)
            original = self.panel.title_offsets.get(self.active, (0, 0))[i]
            change = (value-rect[i])/self.scale[i]
            offset = (layer["xy"][i]+change-layer["origin"][i])*self.scale[i]/(high-low)
            offsets.append(original if abs(change) < 0.5 else offset)
        self.offset = tuple(offsets)
        x, y = position
        c.coords(self.moving, x, y)
        c.create_rectangle(x, y, x+rect[2]-rect[0], y+rect[3]-rect[1],
                           outline=palette.RATIO_MARK, dash=(4, 3), tags="title_focus")

    def clear_layers(self):
        self.canvas.delete("title_layer", "title_focus")
        self.images.clear()

    def cancel(self, event=None):
        self.clear_layers()
        self.active = None

    def release(self, event):
        self.motion(event)
        if self.active and self.offset is not None:
            self.panel.title_offsets[self.active] = self.offset
            self.canvas.delete("title_focus")
            self.active = None
            self.panel.on_params_changed()
        else:
            self.cancel()

    def reset(self, key=None):
        self.cancel()
        if key is None:
            self.panel.title_offsets.clear()
        else:
            self.panel.title_offsets.pop(key, None)
        self.panel.on_params_changed()
