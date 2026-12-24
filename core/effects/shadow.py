from PIL import Image, ImageFilter

class ShadowEngine:
    """
    EN: High-fidelity diffuse shadow rendering engine.
    CN: 高保真漫反射阴影渲染引擎。
    """
    
    @staticmethod
    def apply_pro_shadow(canvas, radius=20, shadow_margin=80):
        """
        EN: Apply multi-layer Gaussian diffuse shadow.
        CN: 应用多层高斯漫反射阴影。
        """
        # 黑色阴影只有透明度变化，三个颜色通道始终为零。
        size = canvas.width + shadow_margin, canvas.height + shadow_margin
        alpha = Image.new("L", size, 0)
        x = shadow_margin // 2
        y = x + shadow_margin // 8
        alpha.paste(140, (x, y, x + canvas.width, y + canvas.height))
        full_canvas = Image.new("RGBA", size)
        full_canvas.putalpha(alpha.filter(ImageFilter.GaussianBlur(radius)))
        del alpha
        
        canvas_rgba = canvas.convert("RGBA")
        full_canvas.paste(canvas_rgba, (shadow_margin // 2, shadow_margin // 2), canvas_rgba)
        return full_canvas

    @staticmethod
    def apply_pro_shadow_fast(canvas, radius=5):
        """
        EN: Fast BoxBlur shadow for real-time previews.
        CN: 预览专用快速 BoxBlur 阴影。
        """
        shadow_margin = 60
        full_canvas = Image.new("RGBA", (canvas.width + shadow_margin, canvas.height + shadow_margin), (0, 0, 0, 0))
        shadow_mask = Image.new("RGBA", canvas.size, (0, 0, 0, 120))
        shadow_pos = (shadow_margin // 2, shadow_margin // 2 + 6)
        full_canvas.paste(shadow_mask, shadow_pos)
        full_canvas = full_canvas.filter(ImageFilter.BoxBlur(radius=radius))
        
        canvas_rgba = canvas.convert("RGBA")
        full_canvas.paste(canvas_rgba, (shadow_margin // 2, shadow_margin // 2), canvas_rgba)
        return full_canvas

    @staticmethod
    def apply_floating_shadow(canvas, img, x, y, offset=(45, 110), intensity=1.0):
        """
        EN: Draw premium floating shadows with dynamic offsets.
        CN: 带有动态偏移参数的高级悬浮投影。
        """
        from PIL import ImageChops

        sf = max(img.size) / 2000.0
        off_x, off_y = offset
        combined = None

        def draw_layer(radius, opacity, layer_off_x, layer_off_y, spread_neg, fade_strength=0.0):
            nonlocal combined
            inset = int(spread_neg * sf)
            w = max(10, img.width - 2 * inset)
            h = max(10, img.height - 2 * inset)
            # Pillow approximates Gaussian blur with three box passes. Give each
            # layer its full support before translating it onto the output canvas.
            pad = 3 * radius + 2
            left = x + inset + int(layer_off_x * sf) - pad
            top = y + inset + int(layer_off_y * sf) - pad
            layer = Image.new("L", (w + 2 * pad, h + 2 * pad))
            if fade_strength:
                def ramp(n):
                    return bytes(int(255 * (1 - i / n * fade_strength)) for i in range(n))

                horizontal = Image.frombytes("L", (w, 1), ramp(w)).resize((w, h))
                vertical = Image.frombytes("L", (1, h), ramp(h)).resize((w, h))
                mask = ImageChops.multiply(horizontal, vertical)
                del horizontal, vertical
                layer.paste(mask.point(lambda v: int(v * opacity / 255)), (pad, pad))
                del mask
            else:
                layer.paste(opacity, (pad, pad, pad + w, pad + h))
            blurred = layer.filter(ImageFilter.GaussianBlur(radius))
            del layer
            visible = blurred.crop((-left, -top, canvas.width - left, canvas.height - top))
            combined = visible if combined is None else ImageChops.screen(combined, visible)

        # EN: Multi-layer composite based on base offset with defined ratios
        # CN: 基于基础偏移量的多层复合（使用比例系数）
        AMBIENT_RATIO = 1.0
        MIDDLE_RATIO  = 0.55
        CONTACT_RATIO = 0.18
        
        # Layer A: Soft Ambient
        draw_layer(radius=int(220 * sf), opacity=70, 
                   layer_off_x=int(off_x * AMBIENT_RATIO), layer_off_y=int(off_y * AMBIENT_RATIO), 
                   spread_neg=80, fade_strength=0.1)
        
        # Layer B: Mid-range
        draw_layer(radius=int(100 * sf), opacity=120, 
                   layer_off_x=int(off_x * MIDDLE_RATIO), layer_off_y=int(off_y * MIDDLE_RATIO), 
                   spread_neg=30, fade_strength=0.0)
        
        # Layer C: Tactile Edge
        draw_layer(radius=int(15 * sf), opacity=180, 
                   layer_off_x=int(off_x * CONTACT_RATIO), layer_off_y=int(off_y * CONTACT_RATIO), 
                   spread_neg=0, fade_strength=0.0)
        
        canvas.paste("black", (0, 0, *canvas.size), combined)
        canvas.paste(img, (x, y))
