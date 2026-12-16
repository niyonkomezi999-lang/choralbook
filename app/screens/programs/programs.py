"""
ProgramsScreen — Logique métier uniquement
Design séparé dans programs.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/programs/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.label import MDLabel, MDIcon
from kivy.uix.label import Label
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.behaviors import ButtonBehavior
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.factory import Factory
from kivy.app import App
from kivy.metrics import dp
from app.services.program_service import ProgramService
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.choir_manager import CurrentChoirManager
from app.screens.home.home import MDFabButton
from app.themes.theme_manager import ThemeManager
from app.widgets.card_lifecycle import ThemeBoundCardMixin, clear_layout_cards
from app.widgets.song_card import (
    C_TITLE_LIGHT, C_TITLE_DARK,
    C_TEXT_MUTED_LIGHT, C_TEXT_MUTED_DARK,
    C_CARD_BORDER_LIGHT, C_CARD_BORDER_DARK,
)


# Couleurs des onglets
_TAB_ACTIVE_BG = (124/255, 77/255, 255/255, 1)   # Violet ChoralBook
_TAB_ACTIVE_TEXT = (1, 1, 1, 1)                    # Blanc
_TAB_INACTIVE_BG_LIGHT = (241/255, 245/255, 249/255, 1)
_TAB_INACTIVE_BG_DARK = (26/255, 29/255, 43/255, 1)


class TabButton(Button):
    """Bouton d'onglet stylisé avec fond arrondi dynamique."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        with self.canvas.before:
            self._bg_color = Color(0, 0, 0, 0)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(pos=self._update_rect, size=self._update_rect)

    def _update_rect(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def set_active(self, active, is_dark):
        if active:
            self._bg_color.rgba = _TAB_ACTIVE_BG
            self.color = _TAB_ACTIVE_TEXT
        else:
            inactive_bg = _TAB_INACTIVE_BG_DARK if is_dark else _TAB_INACTIVE_BG_LIGHT
            inactive_text = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT
            self._bg_color.rgba = inactive_bg
            self.color = inactive_text


Factory.register("TabButton", cls=TabButton)


class ProgramCard(ThemeBoundCardMixin, ButtonBehavior, BoxLayout):
    """Carte de programme conforme au Design System ChoralBook v3 (Dual Theme)."""

    def __init__(self, program, on_click=None, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("padding", [dp(16), dp(12), dp(16), dp(12)])
        kwargs.setdefault("spacing", dp(6))
        super().__init__(**kwargs)

        self.program = program
        self.on_click_callback = on_click

        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (theme_style == "Dark")

        bg = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        bord = C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
        title_c = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        muted_c = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT
        accent_c = (124/255, 77/255, 255/255, 1)

        with self.canvas.before:
            self._bg_color = Color(*bg)
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            self._border_color = Color(*bord)
            self._border = Line(rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(14)), width=1)

        self.bind(pos=self._redraw, size=self._redraw)

        # Titre du programme
        self.title_lbl = Label(
            text=program.title,
            font_size="16sp",
            bold=True,
            halign="left",
            valign="center",
            color=title_c,
            size_hint_y=None,
            height=dp(24),
        )
        self.title_lbl.bind(size=self.title_lbl.setter("text_size"))
        self.add_widget(self.title_lbl)

        # Ligne de métadonnées avec MDIcon vectoriels
        meta_row = BoxLayout(
            orientation="horizontal",
            spacing=dp(16),
            size_hint_y=None,
            height=dp(22),
        )

        # Date
        date_item = BoxLayout(orientation="horizontal", spacing=dp(4), size_hint=(None, 1))
        self.date_icon = MDIcon(
            icon="calendar-outline",
            theme_icon_color="Custom",
            icon_color=accent_c,
            size_hint=(None, None),
            size=(dp(16), dp(16)),
            font_size="14sp",
            pos_hint={"center_y": .5},
        )
        date_str = program.event_date if program.event_date else "Date non définie"
        self.date_lbl = Label(
            text=date_str,
            font_size="13sp",
            color=muted_c,
            size_hint=(None, 1),
            pos_hint={"center_y": .5},
        )
        self.date_lbl.bind(texture_size=lambda inst, val: setattr(inst, 'width', val[0]))
        date_item.add_widget(self.date_icon)
        date_item.add_widget(self.date_lbl)
        date_item.bind(minimum_width=date_item.setter("width"))

        # Nombre de chants
        songs_count = len(program.songs) if hasattr(program, "songs") and program.songs else 0
        songs_item = BoxLayout(orientation="horizontal", spacing=dp(4), size_hint=(None, 1))
        self.songs_icon = MDIcon(
            icon="music-note-outline",
            theme_icon_color="Custom",
            icon_color=accent_c,
            size_hint=(None, None),
            size=(dp(16), dp(16)),
            font_size="14sp",
            pos_hint={"center_y": .5},
        )
        self.songs_lbl = Label(
            text=f"{songs_count} chant(s)",
            font_size="13sp",
            color=muted_c,
            size_hint=(None, 1),
            pos_hint={"center_y": .5},
        )
        self.songs_lbl.bind(texture_size=lambda inst, val: setattr(inst, 'width', val[0]))
        songs_item.add_widget(self.songs_icon)
        songs_item.add_widget(self.songs_lbl)
        songs_item.bind(minimum_width=songs_item.setter("width"))

        meta_row.add_widget(date_item)
        meta_row.add_widget(songs_item)

        self.add_widget(meta_row)
        self.height = dp(76)

        if on_click:
            self.bind(on_release=lambda *a: on_click(self.program))

    def _apply_theme(self, style):
        self._update_theme(style)

    def _redraw(self, *args):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size
        self._border.rounded_rectangle = (self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(14))

    def _on_theme(self, instance, value):
        self._update_theme(value)

    def _update_theme(self, style):
        is_dark = (style == "Dark")
        if hasattr(self, "_bg_color"):
            self._bg_color.rgba = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        if hasattr(self, "_border_color"):
            self._border_color.rgba = C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
        if hasattr(self, "title_lbl") and self.title_lbl:
            self.title_lbl.color = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        if hasattr(self, "date_lbl") and self.date_lbl:
            self.date_lbl.color = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT
        if hasattr(self, "songs_lbl") and self.songs_lbl:
            self.songs_lbl.color = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT


class ProgramsScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.program_service = ProgramService()
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self.show_archived = False

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        can_create = False
        current_choir = getattr(app, "current_choir", None)
        current_user = getattr(app, "current_user", None)
        if current_choir and current_user:
            can_create = self.choir_service.get_user_role(
                current_choir.id, current_user.id
            ) is not None
        fab = self.ids.get("fab")
        if fab:
            fab.disabled = not can_create
            fab.opacity = 1 if can_create else 0

        # Forcer l'onglet "À venir" actif par défaut
        self.show_archived = False
        self._update_tab_styles(active="upcoming")
        self.refresh_list()
        CurrentChoirManager().bind(on_choir_changed=self._on_choir_changed)

    def on_leave(self, *args):
        CurrentChoirManager().unbind(on_choir_changed=self._on_choir_changed)

    def _on_choir_changed(self, manager, choir):
        self.refresh_list()

    def _update_tab_styles(self, active="upcoming"):
        """Met à jour le style visuel (pill actif/inactif) des deux onglets."""
        btn_upcoming = self.ids.get("btn_upcoming")
        btn_archived = self.ids.get("btn_archived")
        is_dark = (getattr(ThemeManager(), "theme_style", "Light") == "Dark")

        if btn_upcoming and hasattr(btn_upcoming, "set_active"):
            btn_upcoming.set_active(active == "upcoming", is_dark)
        if btn_archived and hasattr(btn_archived, "set_active"):
            btn_archived.set_active(active == "archived", is_dark)

    def show_upcoming_tab(self, instance=None):
        self.show_archived = False
        self._update_tab_styles(active="upcoming")
        self.refresh_list()

    def show_archived_tab(self, instance=None):
        self.show_archived = True
        self._update_tab_styles(active="archived")
        self.refresh_list()

    def refresh_list(self):
        list_layout = self.ids.get("list_layout")
        if not list_layout:
            return
        clear_layout_cards(list_layout)
        app = App.get_running_app()
        current_choir = getattr(app, "current_choir", None)
        if not current_choir:
            return

        programs = (
            self.program_service.get_archived_programs(current_choir.id)
            if self.show_archived else
            self.program_service.get_upcoming_programs(current_choir.id)
        )

        if not programs:
            empty_lbl = Label(
                text="Aucun programme" if not self.show_archived else "Aucune archive",
                font_size="15sp",
                color=C_TEXT_MUTED_DARK if getattr(ThemeManager(), "theme_style", "Light") == "Dark" else C_TEXT_MUTED_LIGHT,
                size_hint_y=None,
                height=dp(60),
                halign="center",
                valign="center",
            )
            empty_lbl.bind(size=empty_lbl.setter("text_size"))
            list_layout.add_widget(empty_lbl)
            return

        for prog in programs:
            card = ProgramCard(program=prog, on_click=self.view_program)
            list_layout.add_widget(card)

    def view_program(self, program):
        app = App.get_running_app()
        app.current_program = program
        if hasattr(app, "open_screen"):
            app.open_screen("program_detail")
        elif hasattr(app, "root_sm"):
            app.root_sm.current = "program_detail"

    def create_new_program(self, instance=None):
        app = App.get_running_app()
        app.current_program = None
        if hasattr(app, "open_screen"):
            app.open_screen("program_edit")
        elif hasattr(app, "root_sm"):
            app.root_sm.current = "program_edit"


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "programs.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)