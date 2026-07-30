"""
SongCard — Widget carte de chant pour ChoralBook
Design : Neumorphism + Glassmorphism ultra-professionnel
Conservation complète du callback on_click_callback.
"""

from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.button import MDIconButton
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.widget import Widget
from kivy.graphics import Color, RoundedRectangle, Line, Ellipse
from kivy.metrics import dp
from kivy.animation import Animation


# ── Palette (synchronisée avec home_screen.py) ────────────────────────────────
C_SURFACE      = (0.106, 0.118, 0.165, 1)    # #1B1E2A
C_SURFACE_ALT  = (0.133, 0.145, 0.196, 1)    # #222533
C_ACCENT_1     = (0.486, 0.302, 1.0, 1)      # #7C4DFF violet
C_ACCENT_2     = (0.267, 0.541, 1.0, 1)      # #448AFF bleu
C_ACCENT_GLOW  = (0.486, 0.302, 1.0, 0.12)
C_GLASS        = (1, 1, 1, 0.04)
C_BORDER_GLASS = (1, 1, 1, 0.07)
C_TEXT_PRIMARY = (0.92, 0.93, 0.96, 1)
C_TEXT_SECOND  = (0.55, 0.58, 0.68, 1)
C_TEXT_MUTED   = (0.35, 0.38, 0.48, 1)
C_SUCCESS      = (0.18, 0.82, 0.56, 1)       # #2ED090 vert


# ── Badge numéro de chant ─────────────────────────────────────────────────────
class NumberBadge(Widget):
    """
    Badge neumorphique avec numéro de chant en gras,
    fond translucide avec bordure lumineuse.
    """

    def __init__(self, number_str, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = (dp(50), dp(50))
        self._number_str = number_str

        with self.canvas:
            # Fond principal translucide
            Color(*C_ACCENT_GLOW)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            # Bordure lumineuse fine (effet neumorphique haut-gauche)
            Color(*C_ACCENT_2[:3], 0.30)
            self._border_outer = Line(
                rounded_rectangle=(self.x + 0.5, self.y + 0.5,
                                   self.width - 1, self.height - 1, dp(14)),
                width=1.0
            )
            # Ombre interne sombre (effet neumorphique bas-droite)
            Color(0, 0, 0, 0.25)
            self._shadow = Line(
                rounded_rectangle=(self.x + 1.5, self.y + 1.5,
                                   self.width - 3, self.height - 3, dp(12)),
                width=0.8
            )

        self.bind(pos=self._redraw, size=self._redraw)

        # Label du numéro
        anchor = AnchorLayout(
            anchor_x="center", anchor_y="center",
            size_hint=(None, None), size=self.size,
            pos=self.pos,
        )
        self.bind(pos=anchor.setter("pos"), size=anchor.setter("size"))
        self._num_label = MDLabel(
            text=number_str,
            font_size="14sp",
            bold=True,
            halign="center",
            valign="center",
            theme_text_color="Custom",
            text_color=C_ACCENT_2,
        )
        anchor.add_widget(self._num_label)
        # Ajouter l'ancre comme enfant du parent (boxing trick)
        self._anchor = anchor

    def _redraw(self, *args):
        self._bg.pos = self.pos
        self._bg.size = self.size
        self._border_outer.rounded_rectangle = (
            self.x + 0.5, self.y + 0.5,
            self.width - 1, self.height - 1, dp(14)
        )
        self._shadow.rounded_rectangle = (
            self.x + 1.5, self.y + 1.5,
            self.width - 3, self.height - 3, dp(12)
        )
        self._anchor.pos = self.pos
        self._anchor.size = self.size


# ── Indicateur de catégorie coloré ────────────────────────────────────────────
class CategoryDot(Widget):
    """Petit dot de couleur indiquant la catégorie."""

    COLORS = [
        (0.486, 0.302, 1.0, 1),   # violet
        (0.267, 0.541, 1.0, 1),   # bleu
        (0.18, 0.82, 0.56, 1),    # vert
        (1.0, 0.58, 0.0, 1),      # orange
        (1.0, 0.27, 0.51, 1),     # rose
    ]

    def __init__(self, category_name="", **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = (dp(7), dp(7))
        # Couleur basée sur le hash du nom de catégorie
        idx = hash(category_name) % len(self.COLORS) if category_name else 0
        color = self.COLORS[idx]
        with self.canvas:
            Color(*color)
            self._dot = Ellipse(pos=self.pos, size=self.size)
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *args):
        self._dot.pos = self.pos
        self._dot.size = self.size


# ── Carte principale ──────────────────────────────────────────────────────────
class SongCard(BoxLayout):
    """
    Carte de chant avec design neumorphique/glassmorphique :
    - Fond surface avec bordure lumineuse fine (glass)
    - Badge de numéro neumorphique
    - Typographie hiérarchisée (titre + catégorie)
    - Dot de catégorie coloré
    - Chevron droit avec opacité subtile
    - Animation ripple au toucher
    - Conservation intégrale du callback on_click_callback
    """

    def __init__(self, song, on_click=None, **kwargs):
        super().__init__(**kwargs)
        self.song = song
        self.on_click_callback = on_click
        self._touch_start_pos = None

        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(76)
        self.padding = [dp(14), dp(10), dp(10), dp(10)]
        self.spacing = dp(12)

        # ── Fond neumorphique ──────────────────────────────────────────────────
        with self.canvas.before:
            # Ombre portée douce (décalée vers le bas-droite)
            Color(0, 0, 0, 0.28)
            self._shadow = RoundedRectangle(
                pos=(self.x + dp(2), self.y - dp(2)),
                size=self.size,
                radius=[dp(18)],
            )
            # Fond surface principal
            Color(*C_SURFACE)
            self._bg = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(18)])
            # Overlay glass léger
            Color(*C_GLASS)
            self._glass = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(18)])
            # Bordure lumineuse fine (glass border)
            Color(*C_BORDER_GLASS)
            self._border = Line(
                rounded_rectangle=(self.x + 0.5, self.y + 0.5,
                                   self.width - 1, self.height - 1, dp(18)),
                width=0.8,
            )
            # Micro-ligne lumineuse haut gauche (neumorphism light source)
            Color(1, 1, 1, 0.06)
            self._top_glare = Line(
                points=[self.x + dp(18), self.top - 0.5,
                        self.x + self.width * 0.55, self.top - 0.5],
                width=1.0,
            )

        self.bind(pos=self._redraw, size=self._redraw)

        # ── Contenu ────────────────────────────────────────────────────────────
        self._build_content()

    def _redraw(self, *args):
        self._shadow.pos  = (self.x + dp(2), self.y - dp(2))
        self._shadow.size = self.size
        self._bg.pos      = self.pos
        self._bg.size     = self.size
        self._glass.pos   = self.pos
        self._glass.size  = self.size
        self._border.rounded_rectangle = (
            self.x + 0.5, self.y + 0.5,
            self.width - 1, self.height - 1, dp(18)
        )
        self._top_glare.points = [
            self.x + dp(18), self.top - 0.5,
            self.x + self.width * 0.55, self.top - 0.5,
        ]

    def _build_content(self):
        song = self.song

        # 1. Badge numéro ────────────────────────────────────────────────────
        num_str = (
            f"{song.number:03d}"
            if isinstance(song.number, int)
            else str(song.number)
        )
        badge = NumberBadge(number_str=num_str)
        badge_anchor = AnchorLayout(
            anchor_x="center", anchor_y="center",
            size_hint=(None, 1),
            width=dp(54),
        )
        badge_anchor.add_widget(badge)
        badge_anchor.add_widget(badge._anchor)
        self.add_widget(badge_anchor)

        # 2. Détails texte ───────────────────────────────────────────────────
        details = BoxLayout(
            orientation="vertical",
            spacing=dp(4),
        )

        # Titre du chant
        title_label = MDLabel(
            text=song.title,
            font_size="15sp",
            bold=True,
            halign="left",
            valign="center",
            theme_text_color="Custom",
            text_color=C_TEXT_PRIMARY,
            shorten=True,
            shorten_from="right",
            size_hint_y=None,
            height=dp(22),
        )

        # Ligne sous-titre : dot + catégorie
        cat_text = (
            "Général"
            if not hasattr(song, "category_name") or not song.category_name
            else song.category_name
        )
        cat_row = BoxLayout(
            orientation="horizontal",
            spacing=dp(6),
            size_hint_y=None,
            height=dp(16),
        )
        dot = CategoryDot(category_name=cat_text)
        dot_anchor = AnchorLayout(
            anchor_x="center", anchor_y="center",
            size_hint=(None, None),
            size=(dp(12), dp(16)),
        )
        dot_anchor.add_widget(dot)

        cat_label = MDLabel(
            text=cat_text,
            font_size="11sp",
            halign="left",
            valign="center",
            theme_text_color="Custom",
            text_color=C_TEXT_SECOND,
        )
        cat_row.add_widget(dot_anchor)
        cat_row.add_widget(cat_label)

        details.add_widget(title_label)
        details.add_widget(cat_row)
        self.add_widget(details)

        # 3. Chevron droit ───────────────────────────────────────────────────
        chevron_box = AnchorLayout(
            anchor_x="center", anchor_y="center",
            size_hint=(None, 1),
            width=dp(32),
        )
        chevron = MDIconButton(
            icon="chevron-right",
            theme_icon_color="Custom",
            icon_color=(*C_TEXT_MUTED[:3], 0.7),
            size_hint=(None, None),
            size=(dp(28), dp(28)),
        )
        chevron_box.add_widget(chevron)
        self.add_widget(chevron_box)

    # ── Gestion des touches ───────────────────────────────────────────────────
    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._touch_start_pos = touch.pos
            Animation(opacity=0.75, duration=0.06).start(self)
            return True
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if self.collide_point(*touch.pos) and self._touch_start_pos is not None:
            dx = touch.pos[0] - self._touch_start_pos[0]
            dy = touch.pos[1] - self._touch_start_pos[1]
            distance = (dx ** 2 + dy ** 2) ** 0.5
            self._touch_start_pos = None
            if distance < dp(10):
                anim = Animation(opacity=1.0, duration=0.12)
                anim.bind(on_complete=lambda *a: self._fire_callback())
                anim.start(self)
                return True
        self._touch_start_pos = None
        return super().on_touch_up(touch)

    def _fire_callback(self):
        if self.on_click_callback:
            self.on_click_callback(self.song)
