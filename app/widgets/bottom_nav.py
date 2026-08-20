from kivy.uix.boxlayout import BoxLayout
from kivy.uix.relativelayout import RelativeLayout
from kivy.graphics import Color, RoundedRectangle
from kivy.properties import StringProperty, BooleanProperty, ColorProperty, NumericProperty
from kivy.animation import Animation
from kivy.metrics import dp
from kivymd.uix.button import MDIconButton
from kivymd.uix.label import MDLabel
from kivymd.uix.boxlayout import MDBoxLayout

from app.themes.theme_manager import ThemeManager

NAV_ITEMS = [
    ("home",     "music-note-outline",     "Chants"),
    ("programs", "calendar-month-outline", "Programmes"),
    ("choirs",   "account-group-outline",  "Chorales"),
    ("sync",     "sync",                   "Synchro"),
]

# ── Couleurs ChoralBook Design System ──────────────────────────────
# 1. Violet d'accent EXISTANT (réutilisé exactement tel quel — STRICTEMENT NON MODIFIÉ)
COLOR_ACTIVE = [124/255.0, 77/255.0, 255/255.0, 1.0]          # #7C4DFF (Violet ChoralBook)

# 2. Mode Clair (STRICTEMENT NON MODIFIÉ — sans aucun trait de séparation)
COLOR_INACTIVE_LIGHT = [100/255.0, 116/255.0, 139/255.0, 1.0] # #64748B (Gris Slate)
COLOR_BG_LIGHT = [1.0, 1.0, 1.0, 0.85]                       # Verre Blanc (85% opacité)

# 3. Mode Sombre (Spécifications ChoralBook Dark Velvet)
COLOR_INACTIVE_DARK = [148/255.0, 157/255.0, 179/255.0, 1.0]  # #949DB3 (Icônes et textes inactifs: lisibilité et contraste améliorés)
COLOR_BG_DARK = [18/255.0, 20/255.0, 29/255.0, 1.0]          # #12141D (Fond de la barre de navigation)

# Alias de rétrocompatibilité
COLOR_INACTIVE = COLOR_INACTIVE_LIGHT


class NavTabItem(RelativeLayout):
    """
    Onglet individuel de la Bottom Navigation
    - Zone tactile >= 48x48dp
    - Espacement aéré de 5dp entre icône et texte
    - Indicateur actif supérieur violet (#7C4DFF) + élévation 2.5dp
    """
    tab_name = StringProperty("")
    icon = StringProperty("")
    label = StringProperty("")
    is_active = BooleanProperty(False)

    current_color = ColorProperty(COLOR_INACTIVE_LIGHT)
    icon_y_offset = NumericProperty(0)
    indicator_opacity = NumericProperty(0.0)

    def __init__(self, tab_name, icon, label, on_select, **kwargs):
        super().__init__(**kwargs)
        self.tab_name = tab_name
        self.icon_name = icon
        self.label_text = label
        self.on_select_cb = on_select
        self.size_hint = (0.25, 1)  # 4 colonnes distribuées à 25% chacune

        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        self.current_color = COLOR_ACTIVE if self.is_active else (
            COLOR_INACTIVE_DARK if theme_style == "Dark" else COLOR_INACTIVE_LIGHT
        )

        # ── Indicateur supérieur d'onglet actif (#7C4DFF) ─────────────
        with self.canvas.after:
            self.indicator_color_inst = Color(124/255.0, 77/255.0, 255/255.0, self.indicator_opacity)
            self.indicator_bar = RoundedRectangle(
                pos=(self.x + (self.width - dp(24)) / 2, self.top - dp(3)),
                size=(dp(24), dp(3)),
                radius=[dp(1.5)]
            )

        self.bind(pos=self._update_indicator, size=self._update_indicator)
        self.bind(indicator_opacity=self._update_indicator_opacity)

        # ── Conteneur intérieur avec respiration visuelle (spacing 5dp) ─────
        self.content_box = BoxLayout(
            orientation="vertical",
            size_hint=(1, 1),
            padding=[0, dp(8), 0, dp(6)],
            spacing=dp(5)  # 5dp d'espace entre icône et libellé
        )

        # Icône Material Design Outlined (24dp)
        self.icon_box = RelativeLayout(size_hint=(1, None), height=dp(28))
        self.icon_btn = MDIconButton(
            icon=self.icon_name,
            theme_icon_color="Custom",
            icon_color=self.current_color,
            font_size=dp(24),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            on_release=lambda x: self.select()
        )
        self.icon_box.add_widget(self.icon_btn)
        self.content_box.add_widget(self.icon_box)

        # Libellé parfaitement centré et lisible (13sp)
        self.lbl = MDLabel(
            text=self.label_text,
            halign="center",
            valign="center",
            font_size="13sp",
            theme_text_color="Custom",
            text_color=self.current_color,
            size_hint=(1, None),
            height=dp(18),
            shorten=False
        )
        self.content_box.add_widget(self.lbl)
        self.add_widget(self.content_box)

        self.bind(current_color=self._update_colors)
        self.bind(icon_y_offset=self._update_offset)

    def _update_indicator(self, *args):
        self.indicator_bar.pos = (self.x + (self.width - dp(24)) / 2, self.top - dp(3))
        self.indicator_bar.size = (dp(24), dp(3))

    def _update_indicator_opacity(self, instance, value):
        self.indicator_color_inst.a = value

    def select(self):
        if self.on_select_cb:
            self.on_select_cb(self.tab_name)

    def update_theme(self, theme_style):
        inactive_color = COLOR_INACTIVE_DARK if theme_style == "Dark" else COLOR_INACTIVE_LIGHT
        target_color = COLOR_ACTIVE if self.is_active else inactive_color
        self.current_color = target_color

    def set_active(self, active, animate=True):
        self.is_active = active
        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        inactive_color = COLOR_INACTIVE_DARK if theme_style == "Dark" else COLOR_INACTIVE_LIGHT
        target_color = COLOR_ACTIVE if active else inactive_color
        target_offset = dp(2.5) if active else 0
        target_opacity = 1.0 if active else 0.0

        if animate:
            anim = Animation(
                current_color=target_color,
                icon_y_offset=target_offset,
                indicator_opacity=target_opacity,
                duration=0.18,
                transition="out_quad"
            )
            anim.start(self)
        else:
            self.current_color = target_color
            self.icon_y_offset = target_offset
            self.indicator_opacity = target_opacity

    def _update_colors(self, instance, value):
        self.icon_btn.icon_color = value
        self.lbl.text_color = value

    def _update_offset(self, instance, value):
        self.icon_btn.pos_hint = {"center_x": 0.5, "center_y": 0.5 + (value / dp(60))}

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self.select()
            return True
        return super().on_touch_down(touch)


class LightGlassBottomNavBar(MDBoxLayout):
    """
    Barre de Navigation Inférieure ChoralBook (Minimaliste & Premium)
    - AUCUN TRAIT NI LIGNE DE SÉPARATION (Ni en mode sombre, ni en mode clair)
    - La séparation s'effectue purement par le contraste de couleur de surface
    - Mode Clair: Surface en verre blanc & translucide (85% opacité)
    - Mode Sombre: Surface fond #12141D, inactifs #949DB3, actif violet #7C4DFF
    - Hauteur: 72 dp, Coins supérieurs: 24 dp, 4 Onglets distribués à 25% chacun
    """

    def __init__(self, screen_manager, **kwargs):
        super().__init__(**kwargs)
        self.sm = screen_manager
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(72)
        self.padding = [0, 0, 0, 0]
        self.spacing = 0

        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        initial_bg = COLOR_BG_DARK if theme_style == "Dark" else COLOR_BG_LIGHT

        # Canvas pur et épuré (sans aucune ligne supérieure ni ombre de séparation)
        with self.canvas.before:
            self.bg_color = Color(*initial_bg)
            self.rect_bg = RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(24), dp(24), 0, 0]
            )

        self.bind(pos=self._update_graphics, size=self._update_graphics)

        # 4 Onglets distribués uniformément à 25% chacun
        self.tabs = {}
        for tab_name, icon, label in NAV_ITEMS:
            tab_item = NavTabItem(
                tab_name=tab_name,
                icon=icon,
                label=label,
                on_select=self.switch_tab
            )
            self.add_widget(tab_item)
            self.tabs[tab_name] = tab_item

        # Écouter les changements de thème globaux
        ThemeManager().bind(theme_style=self.on_theme_style_changed)

        self.highlight("home", animate=False)

    def on_theme_style_changed(self, instance, value):
        self.update_theme(value)

    def update_theme(self, theme_style):
        if theme_style == "Dark":
            self.bg_color.rgba = COLOR_BG_DARK
        else:
            self.bg_color.rgba = COLOR_BG_LIGHT

        for tab_item in self.tabs.values():
            tab_item.update_theme(theme_style)

    def _update_graphics(self, *args):
        self.rect_bg.pos = self.pos
        self.rect_bg.size = self.size

    def switch_tab(self, name):
        if self.sm and hasattr(self.sm, "current"):
            self.sm.current = name
        self.highlight(name, animate=True)

    def highlight(self, active_name, animate=True):
        for name, tab_item in self.tabs.items():
            is_active = (name == active_name)
            tab_item.set_active(is_active, animate=animate)


# Alias pour main.py
BottomNavBar = LightGlassBottomNavBar
