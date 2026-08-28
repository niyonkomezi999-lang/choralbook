from kivymd.uix.label import MDLabel
from app.themes.theme_manager import ThemeManager

class ChorusLabel(MDLabel):
    def __init__(self, block_type, text_content, font_size_val=16, **kwargs):
        super().__init__(**kwargs)
        self.markup = True
        self.theme_mgr = ThemeManager()
        self.theme_mgr.bind(theme_style=self._on_theme_change)
        
        self.block_type = block_type
        self.text_content = text_content
        self.font_size_val = font_size_val
        
        self.font_style = "Body"
        self.font_size = f"{self.font_size_val}sp"
        self.adaptive_height = True
        self.halign = "left"
        
        self._render_text()

    def _render_text(self):
        if self.block_type in ("refrain", "CHORUS", "REFRAIN"):
            color = self.theme_mgr.get_chorus_color()
            self.text = f"[color={color}][i]{self.text_content}[/i][/color]"
        else:
            color = self.theme_mgr.get_text_color()
            # Wrap in normal color tags to handle theme switches correctly
            self.text = f"[color={color}]{self.text_content}[/color]"

    def _on_theme_change(self, instance, value):
        self._render_text()
        
    def update_font_size(self, new_size):
        self.font_size_val = new_size
        self.font_size = f"{new_size}sp"
        self._render_text()
