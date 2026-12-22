
import os
import sys

if sys.platform == "win32":
    os.environ.setdefault("KIVY_GL_BACKEND", "angle_sdl2")

import uuid
import traceback

from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.utils import platform
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput

from app.core.app_config import AppConfig
from app.core.choir_manager import CurrentChoirManager
from app.core.lazy_screen_manager import LazyMDScreenManager, make_screen_factory
from app.themes.theme_manager import ThemeManager
from app.services.user_service import UserService
from app.services.choir_service import ChoirService
from app.services.song_service import SongService
from app.widgets.bottom_nav import LightGlassBottomNavBar

# Seul l'écran d'accueil initial est importé au démarrage ;
# les autres écrans et leurs fichiers KV sont chargés paresseusement à la demande.
from app.screens.home.home import HomeScreen

LAZY_TAB_SCREENS = (
    ("programs", "app.screens.programs.programs", "ProgramsScreen"),
    ("choirs", "app.screens.choir.choir", "ChoirScreen"),
    ("sync", "app.screens.sync.sync", "SyncScreen"),
)

LAZY_ROOT_SCREENS = (
    ("settings", "app.screens.settings.settings", "SettingsScreen"),
    ("song_detail", "app.screens.song_detail.song_detail", "SongDetailScreen"),
    ("song_edit", "app.screens.song_edit.song_edit", "SongEditScreen"),
    ("song_reader", "app.screens.song_reader.song_reader", "SongReaderScreen"),
    ("song_history", "app.screens.song_history.song_history", "SongHistoryScreen"),
    ("qr_scanner", "app.screens.qr_scanner.qr_scanner", "QRScannerScreen"),
    ("program_edit", "app.screens.program_edit.program_edit", "ProgramEditScreen"),
    ("program_detail", "app.screens.program_detail.program_detail", "ProgramDetailScreen"),
    ("members", "app.screens.members.members", "MembersScreen"),
    ("recycle", "app.screens.recycle.recycle", "RecycleScreen"),
    ("history", "app.screens.history.history", "HistoryScreen"),
)


NAV_TABS = [
    ("home",     "music-note",            "Chants"),
    ("programs", "format-list-bulleted",  "Programmes"),
    ("choirs",   "account-group",         "Chorales"),
    ("sync",     "sync",                  "Synchro"),
]


class ChoralBookApp(MDApp):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.current_user = None
        self.current_song = None
        self.current_program = None
        self.local_device_uuid = None
        self.navigation_stack = []

        self.choir_manager = CurrentChoirManager()
        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.song_service = SongService()

    def on_stop(self):
        """Called when the application exits - ensures DB connection is closed."""
        from app.database.connection import DatabaseConnection
        DatabaseConnection().close()
        return super().on_stop()

    @property
    def current_choir(self):
        return self.choir_manager.current_choir

    @current_choir.setter
    def current_choir(self, value):
        self.choir_manager.set_choir(value)

    def toggle_theme(self, *args):
        """Bascule entre les thèmes clair/sombre via le ThemeManager (utilisé par le KV)."""
        theme_mgr = ThemeManager()
        theme_mgr.toggle_theme(self)

    def show_menu(self, *args):
        """Ouvre le menu/panneau latéral de l'écran courant (appelé depuis le KV)."""
        screen = getattr(self, "tab_sm", None)
        if screen and screen.current_screen:
            handler = getattr(screen.current_screen, "show_menu", None)
            if handler:
                handler(*args)
                return

    def build(self):
        try:
            return self._build_inner()
        except Exception:
            error_report = traceback.format_exc()
            traceback.print_exc()
            screen = MDScreen()
            layout = BoxLayout(
                orientation="vertical",
                padding=12,
                spacing=8,
            )
            layout.add_widget(Label(
                text="ChoralBook n'a pas pu demarrer. Copiez ce rapport et envoyez-le.",
                size_hint_y=None,
                height=56,
                halign="left",
                valign="middle",
            ))
            details = TextInput(
                text=error_report,
                readonly=True,
                multiline=True,
                font_size=12,
            )
            layout.add_widget(details)
            copy_button = Button(
                text="Copier le rapport",
                size_hint_y=None,
                height=48,
            )
            copy_button.bind(
                on_release=lambda *_: self._copy_startup_error(error_report)
            )
            layout.add_widget(copy_button)
            screen.add_widget(layout)
            return screen

    @staticmethod
    def _copy_startup_error(error_report):
        from kivy.core.clipboard import Clipboard

        Clipboard.copy(error_report)

    def _build_inner(self):
        # Taille de fenêtre bureau / gestion du clavier virtuel Android
        if platform != "android":
            Window.size = (400, 750)
        else:
            Window.softinput_mode = "below_target"

        # UUID appareil
        uuid_file = os.path.join(AppConfig.get_data_dir(), "device_uuid.txt")
        if os.path.exists(uuid_file):
            with open(uuid_file, "r") as f:
                self.local_device_uuid = f.read().strip()
        else:
            self.local_device_uuid = str(uuid.uuid4())
            with open(uuid_file, "w") as f:
                f.write(self.local_device_uuid)

        # Utilisateur local
        self.current_user = self.user_service.get_or_create_local_user(name="Boaz")

        # Chorale active via CurrentChoirManager
        self.choir_manager._user_id = self.current_user.id
        # Ne pas créer de chorale par défaut — laisser l'écran d'accueil
        # gérer l'affichage de la boîte de dialogue de bienvenue.

        # Thème
        theme_mgr = ThemeManager()
        theme_mgr.apply_theme(self)

        # ── Screen Manager (onglets principaux) ──────────────────────────
        tab_sm = LazyMDScreenManager()
        tab_sm.add_widget(HomeScreen(name="home"))
        for name, module_path, class_name in LAZY_TAB_SCREENS:
            tab_sm.register_lazy(name, make_screen_factory(module_path, class_name))

        # Barre de navigation inférieure
        nav_bar = LightGlassBottomNavBar(screen_manager=tab_sm)

        # Layout principal : onglets + barre nav
        main_layout = BoxLayout(orientation="vertical")
        with main_layout.canvas.before:
            main_layout_bg = Color(0.98, 0.98, 1.0, 1.0)
            main_layout_rect = Rectangle(
                pos=main_layout.pos,
                size=main_layout.size,
            )

        def update_main_layout_background(*_args):
            if ThemeManager().theme_style == "Dark":
                main_layout_bg.rgba = (9/255, 10/255, 15/255, 1)
            else:
                main_layout_bg.rgba = (0.98, 0.98, 1.0, 1.0)

        def update_main_layout_rect(*_args):
            main_layout_rect.pos = main_layout.pos
            main_layout_rect.size = main_layout.size

        main_layout.bind(
            pos=update_main_layout_rect,
            size=update_main_layout_rect,
        )
        ThemeManager().bind(
            theme_style=update_main_layout_background
        )
        update_main_layout_background()
        main_layout.add_widget(tab_sm)
        main_layout.add_widget(nav_bar)

        # ── Screen Manager global (avec écrans plein écran) ──────────────
        root_sm = LazyMDScreenManager()

        # Écran conteneur principal
        main_screen = MDScreen(name="main")
        main_screen.add_widget(main_layout)

        def _on_main_screen_pre_enter(*args):
            cur = getattr(tab_sm, "current_screen", None)
            if cur and hasattr(cur, "refresh_after_return"):
                cur.refresh_after_return()
            elif cur and hasattr(cur, "refresh_list"):
                cur.refresh_list()

        main_screen.bind(on_pre_enter=_on_main_screen_pre_enter)
        root_sm.add_widget(main_screen)

        # Écrans plein écran chargés à la première navigation
        for name, module_path, class_name in LAZY_ROOT_SCREENS:
            root_sm.register_lazy(name, make_screen_factory(module_path, class_name))

        # Références aux gestionnaires d'écrans pour la navigation globale
        self.tab_sm = tab_sm
        self.root_sm = root_sm
        self.nav_bar = nav_bar

        return root_sm

    def open_screen(self, name):
        """Affiche un écran plein écran (hors des onglets) en sauvegardant l'écran actuel."""
        if not hasattr(self, "navigation_stack"):
            self.navigation_stack = []
        current = self.root_sm.current if hasattr(self, "root_sm") and self.root_sm else None
        if current and current != name and (not self.navigation_stack or self.navigation_stack[-1] != current):
            self.navigation_stack.append(current)
        if hasattr(self, "root_sm") and self.root_sm:
            self.root_sm.current = name

    def go_back(self):
        """Revient à l'écran précédent dans la pile de navigation."""
        if hasattr(self, "navigation_stack") and self.navigation_stack:
            prev = self.navigation_stack.pop()
            if prev == "main":
                self.root_sm.current = "main"
                cur = getattr(self.tab_sm, "current_screen", None)
                if cur and hasattr(cur, "refresh_after_return"):
                    cur.refresh_after_return()
                elif cur and hasattr(cur, "refresh_list"):
                    cur.refresh_list()
            else:
                self.root_sm.current = prev
        else:
            self.goto_tab("home")

    def goto_tab(self, name):
        """Revient à un onglet principal (intégré dans l'écran 'main')."""
        if hasattr(self, "navigation_stack"):
            self.navigation_stack.clear()
        self.tab_sm.current = name
        self.root_sm.current = "main"
        if name == "home":
            home = self.tab_sm.get_screen("home")
            if home:
                home.on_pre_enter()

    def return_to_chants(self):
        """Rafraîchit puis réaffiche l'instance Chants existante."""
        self.navigation_stack.clear()
        self.tab_sm.current = "home"
        home = self.tab_sm.get_screen("home")
        if home:
            home.refresh_after_return()
        self.nav_bar.highlight("home", animate=False)
        self.root_sm.current = "main"


if __name__ == "__main__":
    app = ChoralBookApp()
    app.run()