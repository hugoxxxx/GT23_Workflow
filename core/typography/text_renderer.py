import io
import time

from PIL import Image, ImageDraw

from core.preset_validation import title_offsets

from ..branding.lens_parser import LensParser
from ..branding.logo_finder import LogoFinder
from .engine import TypoEngine
from .text_adjuster import TextAdjuster

try:
    import cairosvg
except (ImportError, OSError):
    cairosvg = None

class TextRenderer:
    """
    EN: High-level text and logo rendering engine.
    CN: 高层文字与 Logo 渲染引擎。
    """
    
    @staticmethod
    def draw_pro_text(draw, canvas_size, img_size, pad_info, text_info, data, colors, font_resolver, logo_dir, resolved_fonts=None, timings=None):
        if timings is None: timings = {}
        
        new_w, new_h = canvas_size
        w, h = img_size
        side_pad_left, side_pad_right, top_pad, bottom_splice = pad_info
        main_text, sub_text, m_size, s_size, v_offset_px = text_info
        m_color, s_color = colors
        
        is_sprocket = data.get('sprocket_enabled', False)
        
        # EN: Use pre-resolved fonts if provided, otherwise resolve
        # CN: 如果提供了预解析字体则直接使用，否则进行解析
        if resolved_fonts:
            resolved_main, resolved_sub = resolved_fonts
        else:
            manual_main = data.get('font_main_path', 'Default') if data else 'Default'
            manual_sub = data.get('font_sub_path', 'Default') if data else 'Default'
            resolved_main, resolved_sub = font_resolver.resolve(
                main_text, sub_text,
                custom_main=manual_main if manual_main != 'Default' else None,
                custom_sub=manual_sub if manual_sub != 'Default' else None
            )

        # --- EN: POSITIONING ---
        img_long_edge = max(w, h)
        spacing_px = int(data['layout'].get('font_spacing_scale', 0) * img_long_edge)

        if is_sprocket:
            px_per_mm = min(new_w - side_pad_left - side_pad_right, h) / 24.0
            main_draw_pos = (new_w // 2, int(1.0 * px_per_mm) + v_offset_px)
            sub_draw_pos = (new_w // 2, (top_pad + h + bottom_splice) - int(1.0 * px_per_mm) + v_offset_px)
            
            target_px = int(1.6 * px_per_mm)
            m_size = min(m_size, target_px)
            s_size = min(s_size, target_px)
        else:
            v_gap_ref = max(m_size, s_size)
            actual_gap = spacing_px if spacing_px > 0 else int(v_gap_ref * 1.3)
            base_y = top_pad + h + bottom_splice // 2 + v_offset_px
            main_draw_pos = (new_w // 2, base_y - int(actual_gap * 0.42))
            sub_draw_pos = (new_w // 2, base_y + int(actual_gap * 0.58))

        # --- EN: LOGO RENDERING ---
        logo = None
        if data.get('camera_logo', True) and data.get('show_model', 1):
            make = str(data.get('Make') or "").strip()
            model = str(data.get('Model') or "").strip()
            logo_path = LogoFinder.find_logo_path(make, model, logo_dir)
            
            if logo_path:
                t_logo_start = time.perf_counter()
                try:
                    main_font = TextAdjuster._get_font(resolved_main, m_size)
                    ascent, descent = main_font.getmetrics()
                    target_h = ascent + descent
                    
                    if logo_path.lower().endswith(".svg") and cairosvg:
                        with open(logo_path, "rb") as svg:
                            png_data = cairosvg.svg2png(file_obj=svg, output_height=target_h * 2)
                        logo_img = Image.open(io.BytesIO(png_data))
                    else:
                        logo_img = Image.open(logo_path).convert("RGBA")
                    
                    bbox = logo_img.getbbox()
                    if bbox: logo_img = logo_img.crop(bbox)
                    
                    orig_w, orig_h = logo_img.size
                    if orig_h > 0:
                        scaled_w = int(orig_w * (target_h / orig_h))
                        logo_img = logo_img.resize((scaled_w, target_h), Image.Resampling.LANCZOS)

                    # EN: Intelligent Tinting
                    is_black_theme = (m_color[0] < 40 and m_color[1] < 40 and m_color[2] < 40)
                    if not is_black_theme:
                        pixels = list(logo_img.getdata())
                        new_pixels = []
                        for r, g, b, a in pixels:
                            if r < 180 and g < 180 and b < 180 and abs(r-g) < 40 and abs(g-b) < 40:
                                new_pixels.append((*m_color, a))
                            else:
                                new_pixels.append((r, g, b, a))
                        logo_img.putdata(new_pixels)

                    logo = logo_img
                    timings['logo_render'] = time.perf_counter() - t_logo_start
                except Exception as e:
                    print(f"CN: [!] Logo 渲染失败: {e}")

        # 每行单独生成透明图层。预览的可拖动区域与成品共用实际像素边界。
        canvas = draw._image
        geometry = timings.get("geometry", {})
        shadow = geometry.get("shadow", 0) // 2
        offsets = title_offsets(data.get("title_offsets"))

        def place(key, position, layer):
            if layer is None:
                return
            if layer.width > new_w or layer.height > new_h:
                layer.thumbnail((new_w, new_h), Image.Resampling.LANCZOS)
            x0 = (new_w-layer.width)//2
            y0 = position[1]-layer.height//2
            dx, dy = offsets.get(key, (0, 0))
            x = max(0, min(new_w-layer.width, x0+round(dx*new_w)))
            y = max(0, min(new_h-layer.height, y0+round(dy*new_h)))
            if data.get("_editable_titles"):
                geometry.setdefault("titles", {})[key] = dict(
                    image=layer, origin=(x0+shadow, y0+shadow), xy=(x+shadow, y+shadow),
                    under=canvas.crop((x, y, x+layer.width, y+layer.height)).convert("RGB"))
            if canvas.mode == "RGBA":
                canvas.alpha_composite(layer, (x, y))
            else:
                canvas.paste(layer, (x, y), layer)

        def line(key, text, path, size, color):
            if not text and key == "main":
                return None
            if "1050" in str(path).upper():
                if not text:
                    return None
                colors = LensParser._get_zeiss_colors(text, color) if "T*" in text else color
                png = TypoEngine.draw_png_text(text, "assets/fonts/1050", spacing_ratio=0.15, color=colors)
                ratio = min(size/max(1, png.height), max(1, new_w-side_pad_left-side_pad_right-40)/max(1, png.width))
                return png.resize((max(1, int(png.width*ratio)), max(1, int(png.height*ratio))),
                                  Image.Resampling.LANCZOS).convert("RGBA")
            segments = ([{"type": "text", "content": text, "color": color}] if key == "main"
                        else LensParser.prepare_segments(data, color, data.get("use_lens_branding", True)))
            height = min(new_h, max(48, 3*size))
            strip = Image.new("RGBA", (new_w, height))
            painter = ImageDraw.Draw(strip)
            pos = new_w//2, height//2
            try:
                TypoEngine.draw_mixed_text(painter, pos, segments, path, size, color,
                                           timings=timings, key_prefix="text_"+key)
            except Exception:
                painter.text(pos, text, fill=color, anchor="mm")
            bounds = strip.getbbox()
            return strip.crop(bounds) if bounds else None

        place("main", main_draw_pos, logo if logo is not None else line("main", main_text, resolved_main, m_size, m_color))
        place("sub", sub_draw_pos, line("sub", sub_text, resolved_sub, s_size, s_color))
