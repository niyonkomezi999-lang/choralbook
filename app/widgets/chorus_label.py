from kivymd.uix.label import MDLabel
from app.themes.theme_manager import ThemeManager

class ChorusLabel(MDLabel):
    def __init__(self, block_type, text_content, font_size_val=16, verse_number=None, **kwargs):
        halign_val = kwargs.pop("halign", "left")
        super().__init__(**kwargs)
        self.markup = True
        self.theme_mgr = ThemeManager()
        self.theme_mgr.bind(theme_style=self._on_theme_change)
        
        self.block_type = block_type
        self.text_content = text_content
        self.font_size_val = font_size_val
        self.verse_number = verse_number
        
        self.font_style = "Body"
        self.font_size = f"{self.font_size_val}sp"
        self.adaptive_height = True
        self.halign = halign_val
        
        self._render_text()

    def _render_text(self):
        b_type = str(self.block_type).strip().lower()
        clean_content = (self.text_content or "").strip()
        if b_type in ("refrain", "chorus"):
            color = self.theme_mgr.get_chorus_color()
            self.text = f"[color={color}][i]{clean_content}[/i][/color]"
        else:
            text_color = self.theme_mgr.get_text_color()
            if self.verse_number is not None:
                chorus_color = self.theme_mgr.get_chorus_color()
                num_size = int(self.font_size_val + 2)
                prefix = f"[color={chorus_color}][b][size={num_size}sp]{self.verse_number}[/size][/b][/color]  "
                self.text = f"{prefix}[color={text_color}]{clean_content}[/color]"
            else:
                self.text = f"[color={text_color}]{clean_content}[/color]"

    def _on_theme_change(self, instance, value):
        self._render_text()
        
    def update_font_size(self, new_size):
        self.font_size_val = new_size
        self.font_size = f"{new_size}sp"
        self._render_text()


from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.widget import Widget
from kivy.metrics import dp

class CoupletBlockWidget(BoxLayout):
    """
    Widget horizontal pour un couplet.
    Place le numéro (violet bold) sur la PREMIÈRE LIGNE (anchor_y="top")
    dans une colonne de gauche dédiée, et les paroles dans la colonne de droite.
    """
    def __init__(self, verse_number, text_content, font_size_val=22, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("spacing", dp(8))
        super().__init__(**kwargs)

        self.verse_number = verse_number
        self.text_content = text_content
        self.font_size_val = font_size_val
        self.theme_mgr = ThemeManager()
        self.theme_mgr.bind(theme_style=self._on_theme_change)

        clean_content = (text_content or "").strip()
        num_width = dp(24) if verse_number < 10 else dp(36)
        if font_size_val > 20:
            num_width = max(num_width, dp((font_size_val + 2) * (1.1 if verse_number < 10 else 1.7)))

        # Ancre haut-gauche pour verrouiller STRICTEMENT le numéro sur la 1ère ligne
        self.num_anchor = AnchorLayout(
            anchor_x="left",
            anchor_y="top",
            size_hint=(None, 1),
            width=num_width
        )
        self.num_label = MDLabel(
            text=str(verse_number),
            font_size=f"{font_size_val + 2}sp",
            bold=True,
            theme_text_color="Custom",
            text_color=self.theme_mgr.get_chorus_color(),
            size_hint_y=None,
            adaptive_height=True,
            halign="left",
            valign="top"
        )
        self.num_anchor.add_widget(self.num_label)

        self.body_label = MDLabel(
            text=clean_content,
            font_size=f"{font_size_val}sp",
            theme_text_color="Custom",
            text_color=self.theme_mgr.get_text_color(),
            size_hint_x=1,
            size_hint_y=None,
            adaptive_height=True,
            halign="left",
            valign="top"
        )

        self.add_widget(self.num_anchor)
        self.add_widget(self.body_label)
        self.bind(minimum_height=self.setter("height"))

    def _on_theme_change(self, instance, value):
        if hasattr(self, "num_label") and hasattr(self, "body_label"):
            self.num_label.text_color = self.theme_mgr.get_chorus_color()
            self.body_label.text_color = self.theme_mgr.get_text_color()

    def update_font_size(self, new_size):
        self.font_size_val = new_size
        if hasattr(self, "num_label") and hasattr(self, "body_label"):
            self.num_label.font_size = f"{new_size + 2}sp"
            self.body_label.font_size = f"{new_size}sp"
            num_width = dp(24) if self.verse_number < 10 else dp(36)
            if new_size > 20:
                num_width = max(num_width, dp((new_size + 2) * (1.1 if self.verse_number < 10 else 1.7)))
            self.num_anchor.width = num_width


class RefrainBlockWidget(BoxLayout):
    """
    Widget horizontal pour un refrain.
    Aligné horizontalement sur la même marge que les paroles de couplet.
    """
    def __init__(self, text_content, font_size_val=22, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("spacing", dp(8))
        super().__init__(**kwargs)

        self.text_content = text_content
        self.font_size_val = font_size_val
        self.theme_mgr = ThemeManager()
        self.theme_mgr.bind(theme_style=self._on_theme_change)

        clean_content = (text_content or "").strip()
        indent_width = dp(24)
        if font_size_val > 20:
            indent_width = max(indent_width, dp((font_size_val + 2) * 1.1))

        self.spacer = Widget(
            size_hint=(None, 1),
            width=indent_width
        )

        self.body_label = MDLabel(
            text=f"[i]{clean_content}[/i]",
            markup=True,
            font_size=f"{font_size_val}sp",
            theme_text_color="Custom",
            text_color=self.theme_mgr.get_chorus_color(),
            size_hint_x=1,
            size_hint_y=None,
            adaptive_height=True,
            halign="left",
            valign="top"
        )

        self.add_widget(self.spacer)
        self.add_widget(self.body_label)
        self.bind(minimum_height=self.setter("height"))

    def _on_theme_change(self, instance, value):
        if hasattr(self, "body_label"):
            self.body_label.text_color = self.theme_mgr.get_chorus_color()

    def update_font_size(self, new_size):
        self.font_size_val = new_size
        if hasattr(self, "body_label"):
            self.body_label.font_size = f"{new_size}sp"
            indent_width = dp(24)
            if new_size > 20:
                indent_width = max(indent_width, dp((new_size + 2) * 1.1))
            self.spacer.width = indent_width


