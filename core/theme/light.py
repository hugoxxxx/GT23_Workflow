"""兼容原有浅色和深色主题入口。"""
from .classic import ClassicTheme


class LightRenderer(ClassicTheme):
    pass


class DarkRenderer(ClassicTheme):
    def __init__(self):
        super().__init__("dark")
