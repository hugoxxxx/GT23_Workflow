from .gradient import gradient
from .base import BaseTheme
from ..effects.texture import TextureEngine

class SlateTealTheme(BaseTheme):
    """
    EN: Premium Slate-Teal Gradient theme.
    CN: 顶级石板青渐变主题。
    """
    def get_colors(self, index=0):
        # EN: Luminous Air / Breathable Slate
        return (210, 222, 228), (245, 245, 250), (215, 222, 228), (180, 190, 200)

    def create_canvas(self, w, h, **kwargs):
        c_top = (210, 222, 228)
        c_bottom = (125, 142, 152)
        
        canvas = gradient(w, h, c_top, c_bottom, vertical=True, gamma=1.6)
        canvas = TextureEngine.apply_matte_texture(canvas, intensity=0.06)
        return canvas

    def draw_photo(self, canvas, img, x, y, line_color):
        # EN: Floating Photo Effect
        from ..effects.shadow import ShadowEngine
        ShadowEngine.apply_floating_shadow(canvas, img, x, y)
