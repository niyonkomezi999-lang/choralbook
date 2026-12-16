"""
SongCard — Carte officielle des chants ChoralBook (Mode clair & Mode sombre)
Design System ChoralBook v3 — Material Design 3 Dark Velvet Premium
Conforme à la charte graphique ChoralBook et cohérente avec :
  - GlassSearchBar (home.kv)
  - LightGlassBottomNavBar (app/widgets/bottom_nav.py)
  - ThemeManager (app/themes/theme_manager.py)
"""

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.widget import Widget
from kivy.uix.recycleview.views import RecycleDataViewBehavior
from kivy.graphics import Color, RoundedRectangle, Line, Ellipse
from kivy.metrics import dp
from kivy.animation import Animation
from kivy.properties import BooleanProperty
from kivymd.uix.label import MDLabel
from kivymd.uix.button import MDIconButton

from app.themes.theme_manager import ThemeManager
from app.widgets.card_lifecycle import ThemeBoundCardMixin
import zlib


# ── Palette Mode Clair (ChoralBook Design System — STRICTEMENT IDENTIQUE) ───
C_CARD_BG_LIGHT        = (1.0, 1.0, 1.0, 1.0)              # #FFFFFF  Fond carte
C_CARD_BORDER_LIGHT    = (226/255, 232/255, 240/255, 1.0)   # #E2E8F0  Bordure 1dp
C_SHADOW_LIGHT         = (0, 0, 0, 0.06)                    # Ombre légère Apple-style
C_BADGE_BG_LIGHT       = (238/255, 242/255, 255/255, 1.0)   # #EEF2FF  Fond badge numéro
C_TITLE_LIGHT          = (15/255, 23/255, 42/255, 1.0)      # #0F172A  Titre
C_TEXT_MUTED_LIGHT     = (100/255, 116/255, 139/255, 1.0)   # #64748B  Catégorie
C_FAV_OFF_LIGHT        = (148/255, 163/255, 184/255, 1.0)   # #94A3B8  Favori inactif
C_CHEVRON_LIGHT        = (148/255, 163/255, 184/255, 1.0)   # #94A3B8  Chevron


# ── Palette Mode Sombre (Dark Velvet Design System — NOUVELLES SPÉCIFICATIONS) ─
C_CARD_BG_DARK        = (18/255, 20/255, 29/255, 1.0)      # #12141D  Fond carte sombre
C_CARD_BORDER_DARK    = (37/255, 42/255, 58/255, 0.60)     # #252A3A  Bordure subtile
C_SHADOW_DARK         = (0, 0, 0, 0.15)                    # Ombre extrêmement discrète
C_BADGE_BG_DARK       = (26/255, 29/255, 43/255, 1.0)      # #1A1D2B  Fond badge sombre
C_TITLE_DARK          = (244/255, 244/255, 245/255, 1.0)   # #F4F4F5  Titre clair lisible
C_TEXT_MUTED_DARK     = (138/255, 147/255, 168/255, 1.0)   # #8A93A8  Catégorie secondaire
C_FAV_OFF_DARK        = (138/255, 147/255, 168/255, 1.0)   # #8A93A8  Favori inactif
C_CHEVRON_DARK        = (148/255, 163/255, 184/255, 1.0)   # #94A3B8  Chevron


# ── Couleurs Communes et Invariables (Mode Clair & Mode Sombre) ───────────────
C_BADGE_TEXT          = (79/255, 70/255, 229/255, 1.0)     # #4F46E5  Texte numéro (STRICTEMENT INVARIABLE)
C_FAV_ON              = (124/255, 77/255, 255/255, 1.0)    # #7C4DFF  Violet d'accent ChoralBook (STRICTEMENT INVARIABLE)

# Alias de rétrocompatibilité pour le mode clair
C_CARD_BG = C_CARD_BG_LIGHT
C_CARD_BORDER = C_CARD_BORDER_LIGHT
C_SHADOW = C_SHADOW_LIGHT
C_SHADOW_PRESS = (0, 0, 0, 0.12)
C_BADGE_BG = C_BADGE_BG_LIGHT
C_TITLE = C_TITLE_LIGHT
C_TEXT_MUTED = C_TEXT_MUTED_LIGHT
C_FAV_OFF = C_FAV_OFF_LIGHT
C_CHEVRON = C_CHEVRON_LIGHT


# ── 20 Couleurs officielles pour les catégories (calculées par hash) ───────────
CATEGORY_DOT_COLORS = [
    (124/255, 77/255, 255/255, 1.0),   # 1. Violet Indigo
    (59/255, 130/255, 246/255, 1.0),   # 2. Bleu Royal
    (16/255, 185/255, 129/255, 1.0),   # 3. Vert Émeraude
    (236/255, 72/255, 153/255, 1.0),   # 4. Rose Magenta
    (245/255, 158/255, 11/255, 1.0),   # 5. Orange Ambre
    (20/255, 184/255, 166/255, 1.0),   # 6. Cyan / Teal
    (249/255, 115/255, 22/255, 1.0),   # 7. Orange Profond
    (168/255, 85/255, 247/255, 1.0),   # 8. Pourpre
    (14/255, 165/255, 233/255, 1.0),   # 9. Bleu Ciel
    (132/255, 204/255, 22/255, 1.0),   # 10. Vert Lime
    (239/255, 68/255, 68/255, 1.0),    # 11. Rouge Crayon
    (251/255, 113/255, 133/255, 1.0),  # 12. Rose Corail
    (234/255, 179/255, 8/255, 1.0),    # 13. Jaune Or
    (52/255, 211/255, 153/255, 1.0),   # 14. Vert Menthe
    (99/255, 102/255, 241/255, 1.0),   # 15. Bleu Indigo
    (217/255, 70/255, 239/255, 1.0),   # 16. Fuchsia
    (45/255, 212/255, 191/255, 1.0),   # 17. Turquoise
    (217/255, 119/255, 6/255, 1.0),    # 18. Orange Brûlé
    (100/255, 116/255, 139/255, 1.0),  # 19. Gris Ardoise
    (139/255, 92/255, 246/255, 1.0),   # 20. Violet ChoralBook
]

C_DOT_DEFAULT = CATEGORY_DOT_COLORS[18]   # Gris ardoise par défaut


def _normalize(s: str) -> str:
    """Normalise une chaîne : minuscules + suppression des accents courants."""
    s = s.lower().strip()
    replacements = {
        "é": "e", "è": "e", "ê": "e", "ë": "e",
        "à": "a", "â": "a", "ä": "a",
        "ô": "o", "ö": "o", "î": "i", "ï": "i",
        "ù": "u", "û": "u", "ü": "u", "ç": "c",
    }
    for accented, plain in replacements.items():
        s = s.replace(accented, plain)
    return s


def _get_dot_color(category_name: str) -> tuple:
    """
    Retourne la couleur du dot calculée de manière déterministe par hash parmi 20 couleurs.
    Les mêmes catégories ont toujours strictement la même couleur en mode clair comme en mode sombre.
    """
    if not category_name:
        return C_DOT_DEFAULT
    key = _normalize(category_name)
    if not key:
        return C_DOT_DEFAULT
    idx = zlib.crc32(key.encode('utf-8')) % len(CATEGORY_DOT_COLORS)
    return CATEGORY_DOT_COLORS[idx]


class _NumberBadge(Widget):
    """
    Badge carré du numéro de chant.
    - Dimensions : 36 × 36 dp
    - Coins : 10 dp
    - Fond Mode Clair : #EEF2FF
    - Fond Mode Sombre : #1A1D2B
    - Texte : #4F46E5, 14sp SemiBold (STRICTEMENT INVARIABLE)
    """

    def __init__(self, number_str: str, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = (dp(36), dp(36))

        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        badge_bg = C_BADGE_BG_DARK if theme_style == "Dark" else C_BADGE_BG_LIGHT

        with self.canvas.before:
            self._c_bg = Color(*badge_bg)
            self._rect = RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(10)]
            )

        self.bind(pos=self._redraw, size=self._redraw)

        # Label numéro — C_BADGE_TEXT (#4F46E5) est strictement conservé en mode clair et sombre !
        self._lbl = MDLabel(
            text=number_str,
            font_size="14sp",
            bold=True,
            halign="center",
            valign="center",
            theme_text_color="Custom",
            text_color=C_BADGE_TEXT,
            size_hint=(None, None),
            size=(dp(36), dp(36)),
        )
        self._lbl.pos = self.pos
        self.bind(pos=self._lbl.setter("pos"))

    def update_theme(self, theme_style):
        badge_bg = C_BADGE_BG_DARK if theme_style == "Dark" else C_BADGE_BG_LIGHT
        self._c_bg.rgba = badge_bg

    def set_number(self, number_str: str):
        self._lbl.text = number_str

    def _redraw(self, *args):
        self._rect.pos  = self.pos
        self._rect.size = self.size
        self._lbl.pos   = self.pos
        self._lbl.size  = self.size


class _CategoryDot(Widget):
    """
    Point coloré de 6dp indiquant la catégorie du chant.
    """

    def __init__(self, color: tuple, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = (dp(6), dp(6))

        with self.canvas:
            self._c_dot = Color(*color)
            self._dot = Ellipse(pos=self.pos, size=self.size)

        self.bind(pos=self._redraw, size=self._redraw)

        self._dot.pos = self.pos
        self._dot.size = self.size

    def set_color(self, color: tuple):
        self._c_dot.rgba = color

    def _redraw(self, *args):
        self._dot.pos  = self.pos
        self._dot.size = self.size


class SongCard(ThemeBoundCardMixin, RecycleDataViewBehavior, BoxLayout):
    """
    Carte officielle des chants ChoralBook — Dual Theme (Mode Clair & Mode Sombre Dark Velvet).

    Structure :
    ┌──────────────────────────────────────────────────────┐
    │ ┌─────┐  Dieu Nous Appelle                 ♡          │
    │ │ 001 │                                     >         │
    │ └─────┘  ● Général                                    │
    └──────────────────────────────────────────────────────┘

    - Dimensions & Layout : Strictement identiques en clair et sombre (Hauteur 72dp, radius 18dp, padding 12/10/10/10)
    - Mode Clair : Fond #FFFFFF, Bordure #E2E8F0, Badge #EEF2FF, Numéro #4F46E5, Titre #0F172A
    - Mode Sombre : Fond #12141D, Bordure #252A3A, Badge #1A1D2B, Numéro #4F46E5 (invariable), Titre #F4F4F5
    """

    is_favorite = BooleanProperty(False)

    def __init__(self, song=None, on_click=None, **kwargs):
        super().__init__(**kwargs)
        self.song = song
        self.on_click_callback = on_click
        self._on_favorite_toggle = None
        self._touch_start_pos = None
        self._song_service = None

        if song is not None:
            if hasattr(song, "is_favorite"):
                self.is_favorite = bool(song.is_favorite)
            else:
                from kivy.app import App
                app = App.get_running_app()
                if app and app.current_user and hasattr(song, "id"):
                    self.is_favorite = self._get_song_service().is_favorite(
                        app.current_user.id, song.id
                    )

        # Layout racine horizontal (Spécifications de structure inchangées)
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = dp(72)
        self.padding = [dp(12), dp(10), dp(10), dp(10)]
        self.spacing = dp(12)

        theme_style = getattr(ThemeManager(), "theme_style", "Light")

        initial_bg = C_CARD_BG_DARK if theme_style == "Dark" else C_CARD_BG_LIGHT
        initial_border = C_CARD_BORDER_DARK if theme_style == "Dark" else C_CARD_BORDER_LIGHT
        initial_shadow = C_SHADOW_DARK if theme_style == "Dark" else C_SHADOW_LIGHT

        # ── Canvas : ombre + fond + bordure ──────────────────────────────────
        with self.canvas.before:
            # 1. Ombre légère Apple-style (adapte opacité selon thème)
            self.shadow_color_inst = Color(*initial_shadow)
            self._shadow = RoundedRectangle(
                pos=(self.x, self.y - dp(2)),
                size=self.size,
                radius=[dp(18)]
            )
            # 2. Fond (#FFFFFF en mode clair, #12141D en mode sombre)
            self.bg_color_inst = Color(*initial_bg)
            self._bg = RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(18)]
            )
            # 3. Bordure fine 1dp (#E2E8F0 en mode clair, #252A3A en mode sombre)
            self.border_color_inst = Color(*initial_border)
            self._border = Line(
                rounded_rectangle=(
                    self.x + 0.5, self.y + 0.5,
                    self.width - 1, self.height - 1, dp(18)
                ),
                width=dp(1)
            )

        self.bind(pos=self._redraw, size=self._redraw)
        self._build_content()
        self.update_theme(theme_style)

    def _get_song_service(self):
        if self._song_service is None:
            from app.services.song_service import SongService
            self._song_service = SongService()
        return self._song_service

    def _apply_theme(self, theme_style):
        self.update_theme(theme_style)

    def refresh_view_attrs(self, rv, index, data):
        """Met à jour la carte recyclée sans recréer ni détruire de widgets."""
        Animation.cancel_all(self, "opacity")
        self.opacity = 1.0
        self._touch_start_pos = None
        if hasattr(self, "shadow_color_inst"):
            theme_style = getattr(ThemeManager(), "theme_style", "Light")
            self.shadow_color_inst.a = (
                C_SHADOW_DARK[3] if theme_style == "Dark" else C_SHADOW_LIGHT[3]
            )

        self.song = data.get("song")
        self.on_click_callback = data.get("on_click_callback")
        self._on_favorite_toggle = data.get("on_favorite_toggle")

        num_str = data.get("num_str", "—")
        title_text = data.get("title_text", "")
        cat_text = data.get("cat_text", "Général")
        dot_color = data.get("dot_color", C_DOT_DEFAULT)
        self.is_favorite = bool(data.get("is_favorite", False))

        if hasattr(self, "_badge") and self._badge:
            self._badge.set_number(num_str)
        if hasattr(self, "_title_lbl") and self._title_lbl:
            self._title_lbl.text = title_text
        if hasattr(self, "_cat_lbl") and self._cat_lbl:
            self._cat_lbl.text = cat_text
        if hasattr(self, "_dot") and self._dot:
            self._dot.set_color(dot_color)
        if hasattr(self, "_fav_btn") and self._fav_btn:
            self._update_fav_style()

        super().refresh_view_attrs(rv, index, data)

    def update_theme(self, theme_style=None):
        if theme_style is None:
            theme_style = getattr(ThemeManager(), "theme_style", "Light")

        if theme_style == "Dark":
            self.bg_color_inst.rgba = C_CARD_BG_DARK
            self.border_color_inst.rgba = C_CARD_BORDER_DARK
            self.shadow_color_inst.rgba = C_SHADOW_DARK
            if hasattr(self, "_title_lbl") and self._title_lbl:
                self._title_lbl.text_color = C_TITLE_DARK
            if hasattr(self, "_cat_lbl") and self._cat_lbl:
                self._cat_lbl.text_color = C_TEXT_MUTED_DARK
            if hasattr(self, "_chevron") and self._chevron:
                self._chevron.icon_color = C_CHEVRON_DARK
        else:
            self.bg_color_inst.rgba = C_CARD_BG_LIGHT
            self.border_color_inst.rgba = C_CARD_BORDER_LIGHT
            self.shadow_color_inst.rgba = C_SHADOW_LIGHT
            if hasattr(self, "_title_lbl") and self._title_lbl:
                self._title_lbl.text_color = C_TITLE_LIGHT
            if hasattr(self, "_cat_lbl") and self._cat_lbl:
                self._cat_lbl.text_color = C_TEXT_MUTED_LIGHT
            if hasattr(self, "_chevron") and self._chevron:
                self._chevron.icon_color = C_CHEVRON_LIGHT

        if hasattr(self, "_badge") and self._badge:
            self._badge.update_theme(theme_style)

        if hasattr(self, "_fav_btn") and self._fav_btn:
            self._update_fav_style()

    # ── Mise à jour du canvas ────────────────────────────────────────────────
    def _redraw(self, *args):
        self._shadow.pos  = (self.x, self.y - dp(2))
        self._shadow.size = self.size
        self._bg.pos      = self.pos
        self._bg.size     = self.size
        self._border.rounded_rectangle = (
            self.x + 0.5, self.y + 0.5,
            self.width - 1, self.height - 1, dp(18)
        )

    # ── Construction du contenu ──────────────────────────────────────────────
    def _build_content(self):
        song = self.song

        # Numéro formaté sur 3 chiffres (ex: 001, 024, 100)
        num_str = (
            f"{song.number:03d}"
            if song is not None and isinstance(song.number, int)
            else (str(song.number or "—") if song is not None else "000")
        )

        # Catégorie (fallback "Général")
        cat_text = (
            "Général"
            if song is None or not hasattr(song, "category_name") or not song.category_name
            else song.category_name
        )
        dot_color = _get_dot_color(cat_text)
        title_text = song.title if song is not None else ""

        # ── 1. Badge numéro (gauche, centré verticalement) ───────────────────
        badge_container = AnchorLayout(
            anchor_x="center",
            anchor_y="center",
            size_hint=(None, 1),
            width=dp(36),
        )
        self._badge = _NumberBadge(number_str=num_str)
        badge_container.add_widget(self._badge)
        badge_container.add_widget(self._badge._lbl)
        self.add_widget(badge_container)

        # ── 2. Zone centrale (titre + catégorie) ─────────────────────────────
        center_col = BoxLayout(
            orientation="vertical",
            spacing=dp(4),
            size_hint_x=1,
        )

        # Titre du chant (17sp SemiBold — #0F172A en clair, #F4F4F5 en sombre)
        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        title_color = C_TITLE_DARK if theme_style == "Dark" else C_TITLE_LIGHT
        muted_color = C_TEXT_MUTED_DARK if theme_style == "Dark" else C_TEXT_MUTED_LIGHT
        chevron_color = C_CHEVRON_DARK if theme_style == "Dark" else C_CHEVRON_LIGHT

        self._title_lbl = MDLabel(
            text=title_text,
            font_size="17sp",
            bold=True,
            halign="left",
            valign="center",
            theme_text_color="Custom",
            text_color=title_color,
            shorten=True,
            shorten_from="right",
            max_lines=2,
            size_hint_y=None,
            height=dp(26),
        )

        # Catégorie : ● dot coloré + texte 13sp (#64748B clair / #8A93A8 sombre)
        cat_row = BoxLayout(
            orientation="horizontal",
            spacing=dp(5),
            size_hint_y=None,
            height=dp(16),
        )
        dot_anchor = AnchorLayout(
            anchor_x="center",
            anchor_y="center",
            size_hint=(None, 1),
            width=dp(10),
        )
        self._dot = _CategoryDot(color=dot_color)
        dot_anchor.add_widget(self._dot)

        self._cat_lbl = MDLabel(
            text=cat_text,
            font_size="13sp",
            halign="left",
            valign="center",
            theme_text_color="Custom",
            text_color=muted_color,
        )
        cat_row.add_widget(dot_anchor)
        cat_row.add_widget(self._cat_lbl)

        center_col.add_widget(self._title_lbl)
        center_col.add_widget(cat_row)
        self.add_widget(center_col)

        # ── 3. Zone droite : favori (haut) + chevron (bas) ───────────────────
        right_col = BoxLayout(
            orientation="vertical",
            size_hint=(None, 1),
            width=dp(32),
            spacing=dp(2),
        )

        # Favori (aligné avec le titre, 32dp x 32dp)
        fav_anchor = AnchorLayout(
            anchor_x="center",
            anchor_y="center",
            size_hint=(1, None),
            height=dp(32),
        )
        fav_color = C_FAV_ON if self.is_favorite else (C_FAV_OFF_DARK if theme_style == "Dark" else C_FAV_OFF_LIGHT)

        self._fav_btn = MDIconButton(
            icon="heart" if self.is_favorite else "heart-outline",
            theme_text_color="Custom",
            text_color=fav_color,
            theme_icon_color="Custom",
            icon_color=fav_color,
            font_size="20sp",
            size_hint=(None, None),
            size=(dp(32), dp(32)),
            on_release=self._toggle_favorite,
        )
        fav_anchor.add_widget(self._fav_btn)
        right_col.add_widget(fav_anchor)

        # Chevron (groupé juste en dessous du favori, 20dp)
        chevron_anchor = AnchorLayout(
            anchor_x="center",
            anchor_y="center",
            size_hint=(1, None),
            height=dp(20),
        )
        self._chevron = MDIconButton(
            icon="chevron-right",
            theme_icon_color="Custom",
            icon_color=chevron_color,
            font_size=dp(18),
            size_hint=(None, None),
            size=(dp(22), dp(22)),
        )
        chevron_anchor.add_widget(self._chevron)
        right_col.add_widget(chevron_anchor)

        self.add_widget(right_col)

    # ── Toggle favori ────────────────────────────────────────────────────────
    def _toggle_favorite(self, *args):
        """Bascule l'état favori en base via SongService et met à jour la couleur du cœur."""
        from kivy.app import App
        app = App.get_running_app()
        if not (app and app.current_user and self.song):
            return
        user_id = app.current_user.id
        song_id = self.song.id
        song_service = self._get_song_service()

        current_fav = song_service.is_favorite(user_id, song_id)
        if current_fav:
            song_service.remove_favorite(user_id, song_id)
            self.is_favorite = False
        else:
            song_service.add_favorite(user_id, song_id)
            self.is_favorite = True

        if hasattr(self.song, "is_favorite"):
            self.song.is_favorite = self.is_favorite
        if self._on_favorite_toggle:
            self._on_favorite_toggle(song_id, self.is_favorite)

        self._update_fav_style()

    def _update_fav_style(self):
        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        fav_off_color = C_FAV_OFF_DARK if theme_style == "Dark" else C_FAV_OFF_LIGHT

        if self.is_favorite:
            self._fav_btn.icon = "heart"
            self._fav_btn.theme_text_color = "Custom"
            self._fav_btn.text_color = C_FAV_ON
            self._fav_btn.theme_icon_color = "Custom"
            self._fav_btn.icon_color = C_FAV_ON
        else:
            self._fav_btn.icon = "heart-outline"
            self._fav_btn.theme_text_color = "Custom"
            self._fav_btn.text_color = fav_off_color
            self._fav_btn.theme_icon_color = "Custom"
            self._fav_btn.icon_color = fav_off_color

    # ── Gestion du toucher (animation 150ms + callback) ──────────────────────
    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            if self._fav_btn.collide_point(*touch.pos):
                return self._fav_btn.on_touch_down(touch)
            self._touch_start_pos = touch.pos
            # Ombre renforcée + légère élévation (opacité)
            self.shadow_color_inst.a = C_SHADOW_PRESS[3]
            Animation(opacity=0.82, duration=0.08).start(self)
            return True
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if self.collide_point(*touch.pos) and self._touch_start_pos is not None:
            dx = touch.pos[0] - self._touch_start_pos[0]
            dy = touch.pos[1] - self._touch_start_pos[1]
            distance = (dx ** 2 + dy ** 2) ** 0.5
            self._touch_start_pos = None
            if distance < dp(10):
                self.shadow_color_inst.a = C_SHADOW[3]
                anim = Animation(opacity=1.0, duration=0.15)
                anim.bind(on_complete=lambda *a: self._fire_callback())
                anim.start(self)
                return True
        self._touch_start_pos = None
        self.shadow_color_inst.a = C_SHADOW[3]
        Animation(opacity=1.0, duration=0.10).start(self)
        return super().on_touch_up(touch)

    def _fire_callback(self):
        if self.on_click_callback:
            self.on_click_callback(self.song)
