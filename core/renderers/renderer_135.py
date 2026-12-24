# core/renderers/renderer_135.py
# EN: Renderer for 135 film format with dynamic edge code and precision positioning
# CN: 135 画幅渲染器，带有动态喷码和精准定位

import io
from dataclasses import dataclass
from functools import lru_cache

import svgwrite
from cairosvg import svg2png
from PIL import Image, ImageDraw


from .base_renderer import BaseFilmRenderer


@dataclass(frozen=True)
class RollLayout:
    width: int
    height: int
    cols: int
    rows: int
    pitch: int
    left: int
    top: int
    gap: int


class Renderer135(BaseFilmRenderer):
    """Standard 135 film. Long rolls share one sheet with a cut leader."""

    @staticmethod
    def long_roll_layout(count: int, cfg: dict) -> RollLayout:
        """Fit intact 38 mm frame pitches and a two-pitch ending on one print."""
        if count <= 36:
            raise ValueError("Long roll layout requires at least 37 photos")
        short, long = sorted((cfg.get("canvas_w", 4800), cfg.get("canvas_h", 6000)))
        margin = max(0, cfg.get("margin_x", 150))
        max_gap = max(0, cfg.get("row_gap", 100))
        sizes = [(long, short)]
        if count <= 46:
            columns = (7 if count <= 40 else 8,)
        else:
            sizes.append((short, long))
            # At least one pixel per mm is needed for the edge lettering.
            columns = range(7, min(count, (long - 2 * margin) // 38) + 1)

        best = None
        for width, height in sizes:
            for cols in columns:
                full, remaining = divmod(count, cols)
                if not remaining or remaining + 2 > cols:
                    continue  # Keep the blank frame and curved leader on the final strip.
                rows = full + 1
                # Aim for an inter-strip gap of about 1/10 pitch. Expand it toward
                # the configured limit only when the width already limits photo size.
                usable = height - 2 * margin
                pitch = min((width - 2 * margin) // cols,
                            usable * 380 // (350 * rows + 38 * full))
                if pitch < 38:
                    continue
                strip_h = int(35 * (pitch / 38))
                gap = min(max_gap, (usable - rows * strip_h) // full)
                left = (width - cols * pitch) // 2
                top = (height - rows * strip_h - full * gap) // 2
                if best is None or pitch > best.pitch:
                    best = RollLayout(width, height, cols, rows, pitch, left, top, gap)
        if best is None:
            raise ValueError("画布不足以清晰显示整卷，请减少照片数 / Too many frames for this canvas")
        return best

    def render(self, canvas, img_list, cfg, meta_handler, user_emulsion, sample_data=None, orientation=None, show_date=True, show_exif=True, *, layout=None):
        final_cfg = cfg
        new_w, new_h = canvas.size
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([0, 0, new_w, new_h], fill=(235, 235, 235))

        # EN: --- 1. ISO 1007 physical parameters (mm) ---
        # CN: --- 1. ISO 1007 物理参数 (mm) ---
        STRIP_W_MM, PHOTO_W_MM, PHOTO_H_MM = 35.0, 36.0, 24.0
        GAP_MM = 2.0  # EN: 2mm inter-frame gap / CN: 2mm 过片间隙
        SPROC_W_MM, SPROC_H_MM = 2.0, 2.8
        INFO_ZONE_MM = 5.5
        cols, rows = final_cfg.get('cols', 6), final_cfg.get('rows', 6)
        m_x, m_y_t = final_cfg.get('margin_x', 150), final_cfg.get('margin_y_top', 500)

        long_roll = len(img_list) > 36
        rg = final_cfg.get('row_gap', 150)
        if long_roll:
            layout = layout or self.long_roll_layout(len(img_list), cfg)
            if canvas.size != (layout.width, layout.height):
                raise ValueError("135 索引画布尺寸与排版不符 / Incorrect canvas size")
            cols, rows, col_pitch_px = layout.cols, layout.rows, layout.pitch
            strip_left, m_y_t, rg = layout.left, layout.top, layout.gap
        else:
            col_pitch_px = (new_w - 2 * m_x) // cols
        px_per_mm = col_pitch_px / (PHOTO_W_MM + GAP_MM)
        photo_w, photo_h = int(PHOTO_W_MM * px_per_mm), int(PHOTO_H_MM * px_per_mm)
        gap_w = col_pitch_px - photo_w if long_roll else int(GAP_MM * px_per_mm)
        strip_h, info_h = int(STRIP_W_MM * px_per_mm), int(INFO_ZONE_MM * px_per_mm)
        sp_w, sp_h = int(SPROC_W_MM * px_per_mm), int(SPROC_H_MM * px_per_mm)
        pitch = photo_w + gap_w
        if long_roll:
            m_x = strip_left + gap_w // 2
        else:
            strip_left = m_x - gap_w // 2

        em_font = self.led_font.font_variant(size=int(1.6 * px_per_mm))
        date_font = self.into_dot_font.font_variant(size=int(1.5 * px_per_mm))
        exif_font = self.seg_font.font_variant(size=int(1.5 * px_per_mm))

        # EN: --- [Core modification] Read only once, get standard info ---
        # CN: --- [核心修改点] 只读取一次，获取标准信息 ---
        # EN: If sample_data doesn't exist (backward compatible), read first image
        # CN: 如果 sample_data 不存在（兼容旧逻辑），则读取第一张图片
        standard_data = sample_data if sample_data else meta_handler.get_data(img_list[0])
        # EN: Extract info that should stay consistent across entire roll
        # CN: 提取需要在整个胶卷上保持一致的信息
        film_text = standard_data.get('EdgeCode') or standard_data.get('Film') or user_emulsion or "未知胶卷"
        prefix = f"{user_emulsion.strip()}  " if user_emulsion and user_emulsion.strip() != film_text else ""
        display_code_from_standard = f"{prefix}{film_text}"
        cur_color_from_standard = standard_data.get("ContactColor", (245, 130, 35, 210))
        # EN: --- [END OF MODIFICATION] ---
        # CN: --- [核心修改结束] ---

        # EN: Render each row
        # CN: 遍历每一行进行渲染
        for r in range(rows):
            sy = m_y_t + r * (strip_h + rg)
            last_strip = long_roll and r == rows - 1
            count = min(cols, max(0, len(img_list) - r * cols))
            strip_end = strip_left + (count + 2 if last_strip else cols) * pitch
            draw.rectangle([strip_left, sy, strip_end - int(long_roll), sy + strip_h - int(long_roll)],
                           fill=(12, 12, 12))
            self._draw_iso_sprockets_vector(
                canvas, strip_left, strip_end, sy, info_h, strip_h, sp_w, sp_h,
                px_per_mm, display_code_from_standard, leader_pitch=pitch if last_strip else 0
            )
            if last_strip:
                # The unexposed frame is numbered but never counted as a photo.
                blank_x = strip_left + count * pitch
                for pos, label in ((0.04, str(len(img_list) + 1)), (0.54, f"{len(img_list)+1}A")):
                    draw.text((blank_x + pitch * pos, sy + strip_h - int(1.8 * px_per_mm)),
                              label, font=em_font, fill=cur_color_from_standard)

            for c in range(count):
                idx = r * cols + c
                curr_x, py = m_x + c * pitch, sy + info_h
                cur_color = cur_color_from_standard
                display_code = display_code_from_standard

                # EN: Paste photo with auto rotation
                # CN: 粘贴照片，自动旋转
                self._paste_photo_auto_rotate(canvas, img_list[idx], curr_x, py, photo_w, photo_h)

                # EN: --- [Logic correction] Dynamic EdgeCode ---
                # CN: --- [修正逻辑] 动态 EdgeCode ---
                # EN: Use display_code obtained from standard_data
                # CN: 使用从 standard_data 获取的 display_code
                top_label = f"{idx + 1} {display_code}"
                tw = draw.textlength(top_label, font=em_font)
                # EN: Center vertically in top 2mm gap
                # CN: 顶部 2mm 缝隙垂直居中
                draw.text((curr_x + (photo_w - tw)//2, sy + int(0.2 * px_per_mm)), top_label, font=em_font, fill=cur_color)

                # EN: Frame number in bottom inter-frame gap
                # CN: 底部过片间隙帧号
                label_y = sy + strip_h - int(1.8 * px_per_mm)
                if long_roll:
                    frame_x = strip_left + c * pitch
                    draw.text((frame_x + .04 * pitch, label_y), str(idx + 1), font=em_font, fill=cur_color)
                    # Leave the centre clear when the camera back prints EXIF there.
                    offset = .88 if show_exif else .54
                    draw.text((frame_x + offset * pitch, label_y), f"{idx+1}A", font=em_font, fill=cur_color)
                else:
                    label = f"{idx + 1}A"
                    centre = curr_x + photo_w + gap_w // 2
                    draw.text((centre - draw.textlength(label, font=em_font) // 2, label_y),
                              label, font=em_font, fill=cur_color)

                sample_data_for_back = meta_handler.get_data(img_list[idx])

                # EN: Lowered data back (far bottom-right corner)
                # CN: 压低的数据后背 (极靠右下角)
                self._draw_glowing_data_back(
                    canvas,
                    sample_data_for_back,
                    curr_x,
                    py,
                    photo_w,
                    photo_h,
                    cur_color,
                    date_font,
                    exif_font,
                    px_per_mm,
                    show_date=show_date,
                    show_exif=show_exif
                )

        if not long_roll:
            # Preserve the original six-column edge crop without cutting off a long leader.
            cutoff = m_x + cols * pitch - gap_w + int(px_per_mm)
            if cutoff < new_w:
                draw.rectangle((cutoff, 0, new_w, new_h), fill=(235, 235, 235))
        return canvas

    def _paste_photo_auto_rotate(self, canvas, path, x, y, w, h):
        # EN: Helper method to paste and resize photo with auto rotation
        # CN: 辅助方法：粘贴并调整照片大小，自动旋转
        with self.frame(path, (w, h), landscape=True) as img:
            canvas.paste(img, (int(x), int(y)))

    def _draw_single_glowing_text(self, canvas, text, pos, font, color):
        # EN: Draw text with subtle glow effect
        # CN: 绘制带微弱光晕效果的文字
        draw = ImageDraw.Draw(canvas)
        glow_color = (color[0], color[1], color[2], 75)
        if (self.preview and len(text) <= 128 and min(pos) >= 0
                and getattr(font, "path", None) and "\n" not in text):
            mask, x, y = self.preview.cache.lettering(text, font, pos)
            draw.bitmap((x + 1, y + 1), mask, fill=glow_color)
            draw.bitmap((x, y), mask, fill=color)
            return
        draw.text((pos[0]+1, pos[1]+1), text, font=font, fill=glow_color)
        draw.text(pos, text, font=font, fill=color)

    def _draw_glowing_data_back(self, canvas, data, px, py, pw, ph, color, d_font, e_font, px_mm, show_date=True, show_exif=True):
        # EN: Draw photo data on black margin (date and EXIF)
        # CN: 在黑边上绘制照片数据 (日期和 EXIF)
        date_str, exif_str = self.get_clean_exif(data)
        # EN: Replace "/" with "." in date for LED Dot-Matrix1 font / CN: 日期中的"/"替换为"."以适配LED Dot-Matrix1字体
        if date_str:
            date_str = date_str.replace("/", ".")
        if not show_date:
            date_str = None
        if not show_exif:
            exif_str = None

        # EN: 1. Draw date (bottom-right corner style)
        # CN: 1. 绘制日期 (右下角版)
        if date_str and str(date_str).strip().upper() != "NONE":
            margin = 1.5 * px_mm
            bbox = d_font.getbbox(date_str)  # EN: Use d_font / CN: 使用 d_font
            text_w, text_h = bbox[2]-bbox[0], bbox[3]-bbox[1]
            pos_d = (px + pw - margin - text_w, py + ph - margin - text_h)
            # EN: Use orange to mimic real film date stamp / CN: 使用橙色模拟真实胶片日期喷码
            date_color = (255, 165, 0, 235)
            self._draw_single_glowing_text(canvas, date_str, pos_d, d_font, date_color)

        # EN: 2. EXIF (Precisely center-aligned in bottom black margin)
        # CN: 2. EXIF (精准对齐下方黑边居中)
        if exif_str and str(exif_str).strip().upper() != "NONE":
            # EN: Calculate Y offset:
            # EN: 135 film bottom black margin ~5.5mm, sprockets occupy ~2.8mm.
            # EN: Pure black margin below sprockets ~1.5-2mm only.
            # EN: Center text ~4.6mm below photo bottom.
            # CN: 计算 y 偏移：
            # CN: 135 胶卷底部黑边约 5.5mm，齿孔占据了中间 2.8mm。
            # CN: 齿孔下方的纯黑边宽度约只有 1.5mm - 2mm。
            # CN: 我们将文字中心定在距离照片底部约 4.6mm 处。
            offset_y = 4 * px_mm
            # EN: Calculate X center: photo_start + (photo_width - text_width) / 2
            # CN: 计算 x 居中：照片起点 + (照片宽 - 文字宽) / 2
            tw_e = ImageDraw.Draw(canvas).textlength(exif_str, font=e_font)
            pos_e_x = px + (pw - tw_e) // 2
            # EN: Y axis: photo bottom + offset
            # CN: y 轴：照片底边 py + ph 再加上偏移
            pos_e_y = py + ph + offset_y
            self._draw_single_glowing_text(canvas, exif_str, (pos_e_x, pos_e_y), e_font, color)

     
    def _draw_iso_sprockets_vector(self, canvas, x_start, x_end, sy, info_h, strip_h, sp_w, sp_h, px_per_mm, film_name="", *, leader_pitch=0):
        """
        EN: Render high-precision anti-aliased sprockets using SVG + CairoSVG.
        EN: Determine sprocket shape based on film name: custom shape for movie film, rounded rect for others.
        CN: 使用 SVG + CairoSVG 绘制高精度抗锯齿齿孔。
        CN: 根据胶片名称判断使用哪种齿孔形状：电影胶卷使用自定义形状，其他使用圆角矩形
        """
        # EN: Create transparent canvas matching strip width/height (RGBA)
        # CN: 创建一个与胶片条等宽高的透明画布 (RGBA)
        strip_width = int(x_end - x_start)
        if strip_width <= 0:
            return

        film_name_lower = film_name.lower()
        is_movie_film = any(keyword in film_name_lower for keyword in [
            'vision', 'tungsten', 'daylight', '52', '72', '53', 'double-x',
            'technical pan', 'infrared', '50d', '250d', '500t', '200t', '1000t',
            'motion picture', 'movie', 'cinema', 'film'
        ])
        layer = self._sprocket_layer(strip_width, strip_h, px_per_mm, is_movie_film, leader_pitch)
        canvas.paste(layer, (int(x_start), int(sy)), mask=layer)

    @staticmethod
    @lru_cache(maxsize=2)
    def _sprocket_layer(strip_width, strip_h, px_per_mm, is_movie_film, leader_pitch):
        """复用整条齿孔和片尾，编号和文字仍由各帧单独绘制。"""
        # EN: --- 1. Build SVG ---
        # CN: --- 1. 构建 SVG ---
        dwg = svgwrite.Drawing(size=(strip_width, strip_h), profile='tiny')
        dwg.viewbox(0, 0, strip_width, strip_h)

        # EN: Define precise KS sprocket parameters (mm) per ISO 1007
        # CN: 定义精确的 KS 齿孔参数 (毫米)，符合 ISO 1007
        SPROC_H_MM_ACTUAL = 2.8
        SPROC_W_MM_ACTUAL = 1.98
        CORNER_RADIUS_MM = 0.5
        PITCH_MM = 4.75

        # EN: Calculate SVG pixel dimensions
        # CN: 计算 SVG 中的像素尺寸
        w_px = SPROC_W_MM_ACTUAL * px_per_mm
        h_px = SPROC_H_MM_ACTUAL * px_per_mm
        r_px = CORNER_RADIUS_MM * px_per_mm
        pitch_px = PITCH_MM * px_per_mm

        # EN: Calculate sprocket Y coordinate (physical alignment: 2mm outer margin)
        # CN: 计算齿孔 Y 坐标 (物理对齐: 外边 2mm)
        # EN: Distance from top/bottom edge to sprocket is 2mm each
        # CN: 上下齿孔到黑边的距离都为 2mm
        margin_top = 2.0 * px_per_mm
        margin_bottom = 2.0 * px_per_mm
        
        # EN: Top sprocket Y coordinate
        # CN: 上部齿孔Y坐标
        y_top_svg = margin_top
        
        # EN: Bottom sprocket Y coordinate
        # CN: 下部齿孔Y坐标
        y_bottom_svg = strip_h - margin_bottom - h_px

        # EN: Generate sprocket path
        # CN: 生成齿孔路径
        def make_rounded_rect_path(x, y, w, h, r):
            # EN: Create rounded rectangle path (SVG)
            # CN: 创建圆角矩形路径 (SVG)
            return (
                f"M {x+r},{y} "
                f"H {x+w-r} "
                f"A {r},{r} 0 0 1 {x+w},{y+r} "
                f"V {y+h-r} "
                f"A {r},{r} 0 0 1 {x+w-r},{y+h} "
                f"H {x+r} "
                f"A {r},{r} 0 0 1 {x},{y+h-r} "
                f"V {y+r} "
                f"A {r},{r} 0 0 1 {x+r},{y} Z"
            )

        def make_custom_sprocket_path(x, y, w, h):
            """
            EN: Create custom sprocket path based on PS measurement data.
            EN: PS data: top/bottom arc radius 160px, total height 310px, sagitta 40px, width 230px.
            EN: Scale to match current pixel dimensions.
            CN: 创建基于PS测量数据的自定义齿孔路径
            CN: PS测量数据：上下圆弧半径160px，总高度310px，矢高40px，宽度230px
            CN: 但需要按照当前的实际像素尺寸进行缩放
            """
            # EN: Calculate proportions from PS data
            # CN: 根据实际的w和h计算各部分尺寸
            # EN: Maintain PS measurement ratios
            # CN: 保持PS测量的比例关系
            actual_width = w
            actual_height = h
            
            # EN: Calculate actual size params from PS data ratio
            # CN: 根据PS数据的比例计算实际尺寸参数
            # EN: PS: radius 160px, height 310px, sagitta 40px, width 230px
            # CN: PS: 半径160px，总高310px，矢高40px，宽度230px
            radius_ratio = 160 / 310  # EN: Radius to height ratio / CN: 半径与总高度的比例
            sagitta_ratio = 40 / 310  # EN: Sagitta to height ratio / CN: 矢高与总高度的比例
            width_ratio = 230 / 310   # EN: Width to height ratio / CN: 宽度与总高度的比例
            
            # EN: Calculate actual params under current size
            # CN: 计算实际尺寸下的参数
            actual_radius = actual_height * radius_ratio
            actual_sagitta = actual_height * sagitta_ratio
            expected_width = actual_height * width_ratio
            
            # EN: Use smaller if actual width doesn't match expected, to fit width constraint
            # CN: 如果实际宽度与预期不符，则使用较小值以适应宽度限制
            use_width = min(actual_width, expected_width)
            x_offset = (actual_width - use_width) / 2  # EN: Center within given width / CN: 在给定宽度内居中
            
            # EN: Adjust radius to fit actual width
            # CN: 调整半径以适应实际宽度
            if use_width < expected_width:
                actual_radius = use_width * radius_ratio / width_ratio
                
            # EN: Ensure sagitta doesn't exceed radius
            # CN: 确保矢高不超过半径
            actual_sagitta = min(actual_sagitta, actual_radius)
            
            # EN: Middle rectangle height
            # CN: 中间矩形的高度
            middle_height = actual_height - 2 * actual_sagitta
            
            # EN: Starting X coordinate
            # CN: 起始X坐标
            start_x = x + x_offset
            
            # EN: Build path
            # CN: 路径构建
            path_parts = []
            
            # EN: Top semicircle (bottom half of arc)
            # CN: 顶部半圆 (下半部分的圆弧)
            top_arc_cy = y + actual_radius  # EN: Circle center Y / CN: 圆心Y坐标
            top_arc_cx = start_x + use_width / 2  # EN: Circle center X / CN: 圆心X坐标
            top_arc_y = y + actual_sagitta  # EN: Arc bottom Y / CN: 弧形底部Y坐标
            
            # EN: Arc: from left to right point (lower semicircle)
            # CN: 圆弧：从左侧点到右侧点 (下半圆)
            path_parts.append(f"M {start_x},{top_arc_y}")
            path_parts.append(f"A {actual_radius},{actual_radius} 0 0 1 {start_x + use_width},{top_arc_y}")
            
            # EN: Right vertical line
            # CN: 右侧竖线
            path_parts.append(f"L {start_x + use_width},{y + actual_sagitta + middle_height}")
            
            # EN: Bottom semicircle (upper half of arc)
            # CN: 底部半圆 (上半部分的圆弧)
            bottom_arc_y = y + actual_height - actual_sagitta  # EN: Arc top Y / CN: 弧形顶部Y坐标
            path_parts.append(f"A {actual_radius},{actual_radius} 0 0 1 {start_x},{bottom_arc_y}")
            
            # EN: Left vertical line back to start
            # CN: 左侧竖线回到起点
            path_parts.append(f"L {start_x},{top_arc_y}")
            
            # EN: Close path
            # CN: 闭合路径
            path_parts.append("Z")
            
            return "".join(path_parts)

        # EN: Draw top and bottom sprockets
        # CN: 绘制顶部和底部齿孔
        current_x = (pitch_px / 4)  # EN: Starting offset, per standard / CN: 起始偏移，符合标准
        while current_x < strip_width:
            if current_x + w_px < strip_width:
                # EN: Top - choose shape by film type
                # CN: 顶部 - 根据胶片类型选择形状
                if is_movie_film:
                    # EN: Movie film uses custom shape
                    # CN: 电影胶卷使用自定义形状
                    path_d = make_custom_sprocket_path(
                        current_x, y_top_svg, w_px, h_px
                    )
                else:
                    # EN: Regular film uses rounded rectangle
                    # CN: 普通胶卷使用圆角矩形
                    path_d = make_rounded_rect_path(current_x, y_top_svg, w_px, h_px, r_px)
                
                dwg.add(dwg.path(d=path_d, fill='white'))
                
                # EN: Bottom - choose shape by film type
                # CN: 底部 - 根据胶片类型选择形状
                if is_movie_film:
                    # EN: Movie film uses custom shape
                    # CN: 电影胶卷使用自定义形状
                    path_d = make_custom_sprocket_path(
                        current_x, y_bottom_svg, w_px, h_px
                    )
                else:
                    # EN: Regular film uses rounded rectangle
                    # CN: 普通胶卷使用圆角矩形
                    path_d = make_rounded_rect_path(current_x, y_bottom_svg, w_px, h_px, r_px)
                
                dwg.add(dwg.path(d=path_d, fill='white'))
            current_x += pitch_px

        if leader_pitch:
            # Cut away the lower half of the last pitch, including its perforations.
            # Coordinates are relative to the strip, so the cut scales with the film.
            x, y = strip_width - leader_pitch, strip_h
            w = leader_pitch
            cut = (
                f"M {x},{y} "
                f"C {x+.20*w},{y} {x+.16*w},{.48*y} {x+.40*w},{.48*y} "
                f"H {x+.95*w} Q {strip_width},{.48*y} {strip_width},{.43*y} "
                f"V {y} Z"
            )
            dwg.add(dwg.path(d=cut, fill="#ebebeb"))

        # EN: --- 2. Render SVG to PNG byte stream ---
        # CN: --- 2. 将 SVG 渲染为 PNG 字节流 ---
        # EN: Use high DPI (600) to ensure extremely smooth edges
        # CN: 使用高 DPI (600) 保证边缘极度平滑
        png_bytes = svg2png(bytestring=dwg.tostring(), dpi=1200, output_width=strip_width, output_height=strip_h)

        # EN: --- 3. Convert to PIL Image ---
        # CN: --- 3. 转换为 PIL Image ---
        with Image.open(io.BytesIO(png_bytes)) as strip:
            return strip.convert("RGBA")
