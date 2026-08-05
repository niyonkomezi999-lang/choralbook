from kivy.utils import platform
from kivy.event import EventDispatcher
from kivy.properties import StringProperty
from kivy.core.window import Window

class ThemeManager(EventDispatcher):
    theme_style = StringProperty("Light")  # Light or Dark

    _instance = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(ThemeManager, cls).__new__(cls, *args, **kwargs)
        return cls._instance

    def toggle_theme(self, app):
        if self.theme_style == "Light":
            self.theme_style = "Dark"
        else:
            self.theme_style = "Light"
        self.apply_theme(app)

    def apply_theme(self, app):
        app.theme_cls.theme_style = self.theme_style
        app.theme_cls.primary_palette = "Blue"
        app.theme_cls.accent_palette = "Green"
        if self.theme_style == "Light":
            Window.clearcolor = (0.98, 0.98, 1.0, 1.0)
            if hasattr(app.theme_cls, "backgroundColor"):
                app.theme_cls.backgroundColor = (0.98, 0.98, 1.0, 1.0)
        else:
            Window.clearcolor = (0.055, 0.063, 0.094, 1.0)
            if hasattr(app.theme_cls, "backgroundColor"):
                app.theme_cls.backgroundColor = (0.055, 0.063, 0.094, 1.0)

    def get_chorus_color(self):
        """
        Returns the hex color code for refrains (green) adjusted for light or dark mode.
        """
        if self.theme_style == "Light":
            return "#1B5E20"  # Dark green for readability on light backgrounds
        else:
            return "#A5D6A7"  # Soft green for readability on dark backgrounds

    def get_text_color(self):
        if self.theme_style == "Light":
            return "#000000"
        else:
            return "#FFFFFF"

    def get_background_color(self):
        if self.theme_style == "Light":
            return "#F5F5F5"
        else:
            return "#121212"
