import re

class LayoutCalculator:
    """
    EN: Responsible for calculating image margins, canvas dimensions, and aspect ratio adaptations.
    CN: 负责计算图像边距、画布尺寸以及画幅比例适配。
    """
    
    @staticmethod
    def calculate_layout(w, h, data, layout, h_offset=0, v_offset=0, font_resolver=None):
        """
        EN: Calculates final padding, canvas size, and typography parameters.
        CN: 计算最终边距、画布尺寸以及文字排版相关参数。
        """
        img_long_edge = max(w, h)
        ref_factor = img_long_edge / 4500.0
        
        # 1. Base Margins
        left_ratio = layout.get('left', layout.get('side', 0.04))
        right_ratio = layout.get('right', layout.get('side', 0.04))
        top_ratio = layout.get('top', 0.04)
        bottom_ratio = layout.get('bottom', 0.13)
        
        if data.get('sprocket_enabled', False):
            px_per_mm = h / 24.0
            margin_px = int(5.5 * px_per_mm)
            base_t = base_b = margin_px
            base_l = base_r = int(2.0 * px_per_mm)

        # 以导出像素为基准。先把阴影计入比例，再缩放到当前预览尺寸。
        out_w, out_h = data.get("_output_photo", (w, h))
        scale = img_long_edge / max(out_w, out_h)
        border = data.get("_shadow", 0)
        if data.get("sprocket_enabled"):
            margins = [round(px / scale) for px in (base_l, base_r, base_t, base_b)]
        else:
            margins = [round(max(out_w, out_h) * value)
                       for value in (left_ratio, right_ratio, top_ratio, bottom_ratio)]
        left, right, top, bottom = margins
        base_w, base_h = out_w + left + right + border, out_h + top + bottom + border
        final_w, final_h = LayoutCalculator.fit_ratio(base_w, base_h, data.get("target_ratio"))
        if final_w * final_h > 85_000_000:
            raise ValueError("画布过大，请减小边距或更换比例")
        shadow = 2 * round(border * scale / 2)
        new_w = round(final_w * scale) - shadow
        new_h = round(final_h * scale) - shadow
        extra_w, extra_h = round((final_w - base_w) * scale), round((final_h - base_h) * scale)
        l_extra, _, t_extra, _ = LayoutCalculator.distribute_extra_space(extra_w, extra_h, h_offset, v_offset)
        side_pad_left = min(new_w - w, round(left * scale) + l_extra)
        side_pad_right = new_w - w - side_pad_left
        top_pad = min(new_h - h, round(top * scale) + t_extra)
        bottom_splice = new_h - h - top_pad
        geometry = dict(output=(final_w, final_h), shadow=shadow,
                        origin=(round(left * scale) + shadow // 2, round(top * scale) + shadow // 2),
                        travel=(extra_w, extra_h), photo=(w, h),
                        position=(side_pad_left + shadow // 2, top_pad + shadow // 2))

        # 4. Typography
        main_text, sub_text = data.get('main_text', ''), data.get('sub_text', '')
        resolved_main, resolved_sub = "", ""
        if font_resolver:
            resolved_main, resolved_sub = font_resolver.resolve(
                main_text, sub_text, 
                custom_main=data.get('font_main_path') if data.get('font_main_path') != 'Default' else None,
                custom_sub=data.get('font_sub_path') if data.get('font_sub_path') != 'Default' else None
            )
            
        ui_font_scale = data.get('font_scale')
        base_main_font_size = int(float(ui_font_scale) * ref_factor) if ui_font_scale else int(img_long_edge * layout.get('font_main_scale', 0.032))
        ui_font_sub_px = data.get('font_sub_px')
        base_sub_font_size = int(float(ui_font_sub_px) * ref_factor) if ui_font_sub_px else int(img_long_edge * layout.get('font_sub_scale', 0.025))

        return {
            "geometry": geometry,
            "w": w, "h": h, "new_w": new_w, "new_h": new_h,
            "side_pad_left": side_pad_left, "side_pad_right": side_pad_right,
            "top_pad": top_pad, "bottom_splice": bottom_splice,
            "inner_bottom_margin": 0, "ref_factor": ref_factor,
            "base_main_font_size": max(1, base_main_font_size), "base_sub_font_size": max(1, base_sub_font_size),
            "base_spacing": int(base_main_font_size * 1.25),
            "font_v_offset_px": int(float(data.get('font_v_offset', 0)) * ref_factor),
            "resolved_main": resolved_main, "resolved_sub": resolved_sub
        }

    @staticmethod
    def distribute_extra_space(extra_w, extra_h, h_offset, v_offset):
        """
        EN: Core mathematical model for distributing EXTRA space added by ratio adaptation.
        CN: 核心数学模型：分配因比例适配而产生的“额外留白”。
        """
        def portion(total, offset):
            return round(total * (100 + max(-100, min(100, offset))) / 200)

        l = portion(extra_w, h_offset)
        t = portion(extra_h, v_offset)
        return l, extra_w - l, t, extra_h - t

    @staticmethod
    def fit_ratio(width, height, target):
        match = re.search(r"(\d+):(\d+)", str(target))
        if not match:
            return width, height
        x, y = map(int, match.groups())
        if not (1 <= x <= 100 and 1 <= y <= 100):
            raise ValueError("无效画幅比例")
        unit = max((width + x - 1) // x, (height + y - 1) // y)
        return x * unit, y * unit
