
import os
import sys

if sys.platform == "win32":
    os.environ.setdefault("KIVY_GL_BACKEND", "angle_sdl2")

import uuid
import traceback

from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen
from kivymd.uix.screenmanager import MDScreenManager
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.button import MDIconButton
from kivymd.uix.label import MDLabel
from kivy.core.window import Window
from kivy.utils import platform
from kivy.uix.boxlayout import BoxLayout

from app.core.app_config import AppConfig
from app.core.choir_manager import CurrentChoirManager
from app.themes.theme_manager import ThemeManager
from app.services.user_service import UserService
from app.services.choir_service import ChoirService
from app.services.song_service import SongService
from app.widgets.bottom_nav import LightGlassBottomNavBar

# Import Screens
from app.screens.home.home import HomeScreen
from app.screens.song_detail.song_detail import SongDetailScreen
from app.screens.song_edit.song_edit import SongEditScreen
from app.screens.song_reader.song_reader import SongReaderScreen
from app.screens.song_history.song_history import SongHistoryScreen
from app.screens.qr_scanner.qr_scanner import QRScannerScreen
from app.screens.programs.programs import ProgramsScreen
from app.screens.program_edit.program_edit import ProgramEditScreen
from app.screens.program_detail.program_detail import ProgramDetailScreen
from app.screens.choir.choir import ChoirScreen
from app.screens.members.members import MembersScreen
from app.screens.sync.sync import SyncScreen
from app.screens.settings.settings import SettingsScreen
from app.screens.recycle.recycle import RecycleScreen
from app.screens.history.history import HistoryScreen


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
            traceback.print_exc()
            raise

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
        tab_sm = MDScreenManager()
        tab_sm.add_widget(HomeScreen(name="home"))
        tab_sm.add_widget(ProgramsScreen(name="programs"))
        tab_sm.add_widget(ChoirScreen(name="choirs"))
        tab_sm.add_widget(SyncScreen(name="sync"))

        # Barre de navigation inférieure
        nav_bar = LightGlassBottomNavBar(screen_manager=tab_sm)

        # Layout principal : onglets + barre nav
        main_layout = BoxLayout(orientation="vertical")
        main_layout.add_widget(tab_sm)
        main_layout.add_widget(nav_bar)

        # ── Screen Manager global (avec écrans plein écran) ──────────────
        root_sm = MDScreenManager()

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

        # Écrans plein écran
        root_sm.add_widget(SettingsScreen(name="settings"))
        root_sm.add_widget(SongDetailScreen(name="song_detail"))
        root_sm.add_widget(SongEditScreen(name="song_edit"))
        root_sm.add_widget(SongReaderScreen(name="song_reader"))
        root_sm.add_widget(SongHistoryScreen(name="song_history"))
        root_sm.add_widget(QRScannerScreen(name="qr_scanner"))
        root_sm.add_widget(ProgramEditScreen(name="program_edit"))
        root_sm.add_widget(ProgramDetailScreen(name="program_detail"))
        root_sm.add_widget(MembersScreen(name="members"))
        root_sm.add_widget(RecycleScreen(name="recycle"))
        root_sm.add_widget(HistoryScreen(name="history"))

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