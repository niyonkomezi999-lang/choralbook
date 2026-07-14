from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDRaisedButton, MDIconButton
from kivymd.uix.toolbar import MDTopAppBar
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.app import App
from kivy.metrics import dp
from app.services.program_service import ProgramService
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER


class ProgramsScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.program_service = ProgramService()
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self.show_archived = False
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")

        self.toolbar = MDTopAppBar(title="Programmes de Célébration", elevation=4)
        main_layout.add_widget(self.toolbar)

        tab_layout = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), padding=dp(4), spacing=dp(4))
        self.btn_upcoming = MDRaisedButton(text="À venir", on_release=self.show_upcoming_tab, size_hint_x=0.5)
        self.btn_archived = MDRaisedButton(text="Archives", on_release=self.show_archived_tab, size_hint_x=0.5)
        tab_layout.add_widget(self.btn_upcoming)
        tab_layout.add_widget(self.btn_archived)
        main_layout.add_widget(tab_layout)

        scroll = ScrollView(do_scroll_y=True)
        self.list_layout = GridLayout(cols=1, spacing=dp(10), padding=dp(12), size_hint_y=None)
        self.list_layout.bind(minimum_height=self.list_layout.setter('height'))
        scroll.add_widget(self.list_layout)
        main_layout.add_widget(scroll)

        self.fab = MDIconButton(
            icon="plus-circle", user_font_size="48sp",
            pos_hint={"right": 0.95, "bottom": 0.05},
            on_release=self.create_new_program
        )
        self.add_widget(main_layout)
        self.add_widget(self.fab)

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        can_edit = False
        if app.current_choir and app.current_user:
            role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
            can_edit = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]
        self.fab.disabled = not can_edit
        self.fab.opacity = 1 if can_edit else 0
        self.refresh_list()

    def show_upcoming_tab(self, instance):
        self.show_archived = False
        self.btn_upcoming.md_bg_color = App.get_running_app().theme_cls.primary_color
        self.btn_archived.md_bg_color = (0.5, 0.5, 0.5, 1)
        self.refresh_list()

    def show_archived_tab(self, instance):
        self.show_archived = True
        self.btn_archived.md_bg_color = App.get_running_app().theme_cls.primary_color
        self.btn_upcoming.md_bg_color = (0.5, 0.5, 0.5, 1)
        self.refresh_list()

    def refresh_list(self):
        self.list_layout.clear_widgets()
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
            card.add_widget(MDLabel(text=prog.title, font_style="Subtitle1", bold=True))
            card.add_widget(MDLabel(text=f"Date: {prog.event_date}", font_style="Caption", theme_text_color="Secondary"))
            card.add_widget(MDLabel(text=f"{len(prog.songs)} chant(s)", font_style="Body2"))
            self.list_layout.add_widget(card)

    def view_program(self, program):
        app = App.get_running_app()
        app.current_program = program
        app.root_sm.current = "program_detail"

    def create_new_program(self, instance):
        app = App.get_running_app()
        app.current_program = None
        app.root_sm.current = "program_edit"
