"""
ProgramsScreen — Logique métier uniquement
Design séparé dans programs.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/programs/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.app import App
from kivy.metrics import dp
from app.services.program_service import ProgramService
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER
from app.core.choir_manager import CurrentChoirManager
from app.screens.home.home import MDFabButton


class ProgramsScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.program_service = ProgramService()
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self.show_archived = False

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        can_edit = False
        if app.current_choir and app.current_user:
            role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
            can_edit = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]
        fab = self.ids.get("fab")
        if fab:
            fab.disabled = not can_edit
            fab.opacity = 1 if can_edit else 0
        self.refresh_list()
        CurrentChoirManager().bind(on_choir_changed=self._on_choir_changed)

    def on_leave(self, *args):
        CurrentChoirManager().unbind(on_choir_changed=self._on_choir_changed)

    def _on_choir_changed(self, manager, choir):
        self.refresh_list()

    def show_upcoming_tab(self, instance=None):
        self.show_archived = False
        btn_upcoming = self.ids.get("btn_upcoming")
        btn_archived = self.ids.get("btn_archived")
        app = App.get_running_app()
        if btn_upcoming:
            btn_upcoming.md_bg_color = app.theme_cls.primaryColor
        if btn_archived:
            btn_archived.md_bg_color = (0.5, 0.5, 0.5, 1)
        self.refresh_list()

    def show_archived_tab(self, instance=None):
        self.show_archived = True
        btn_upcoming = self.ids.get("btn_upcoming")
        btn_archived = self.ids.get("btn_archived")
        app = App.get_running_app()
        if btn_archived:
            btn_archived.md_bg_color = app.theme_cls.primaryColor
        if btn_upcoming:
            btn_upcoming.md_bg_color = (0.5, 0.5, 0.5, 1)
        self.refresh_list()

    def refresh_list(self):
        list_layout = self.ids.get("list_layout")
        if not list_layout:
            return
        list_layout.clear_widgets()
        app = App.get_running_app()
        if not app.current_choir:
            return
        programs = (self.program_service.get_archived_programs(app.current_choir.id)
                    if self.show_archived else
                    self.program_service.get_upcoming_programs(app.current_choir.id))
        for prog in programs:
            card = MDCard(orientation="vertical", size_hint_y=None, height=dp(110),
                          padding=dp(12), radius=[dp(12)] * 4, elevation=2, ripple_behavior=True)
            card.bind(on_release=lambda x, p=prog: self.view_program(p))
            card.add_widget(MDLabel(text=prog.title, font_style="Title", role="medium", bold=True))
            card.add_widget(MDLabel(text=f"Date: {prog.event_date}", font_style="Label", theme_text_color="Hint"))
            card.add_widget(MDLabel(text=f"{len(prog.songs)} chant(s)", font_style="Body", role="medium"))
            list_layout.add_widget(card)

    def view_program(self, program):
        app = App.get_running_app()
        app.current_program = program
        app.root_sm.current = "program_detail"

    def create_new_program(self, instance=None):
        app = App.get_running_app()
        app.current_program = None
        app.root_sm.current = "program_edit"


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "programs.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)