import os

# Force SDL2 backend instead of ANGLE to avoid DLL error 1114
os.environ["KIVY_GL_BACKEND"] = "sdl2"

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
from app.themes.theme_manager import ThemeManager
from app.services.user_service import UserService
from app.services.choir_service import ChoirService
from app.services.song_service import SongService

# Import Screens
from app.screens.home_screen import HomeScreen
from app.screens.song_detail_screen import SongDetailScreen
from app.screens.song_edit_screen import SongEditScreen
from app.screens.song_reader_screen import SongReaderScreen
from app.screens.song_history_screen import SongHistoryScreen
from app.screens.qr_scanner_screen import QRScannerScreen
from app.screens.programs_screen import ProgramsScreen
from app.screens.program_edit_screen import ProgramEditScreen
from app.screens.program_detail_screen import ProgramDetailScreen
from app.screens.choir_screen import ChoirScreen
from app.screens.members_screen import MembersScreen
from app.screens.sync_screen import SyncScreen
from app.screens.settings_screen import SettingsScreen
from app.screens.recycle_screen import RecycleScreen
from app.screens.history_screen import HistoryScreen


NAV_TABS = [
    ("home",     "music-note",            "Chants"),
    ("programs", "format-list-bulleted",  "Programmes"),
    ("choirs",   "account-group",         "Chorales"),
    ("sync",     "sync",                  "Synchro"),
    ("settings", "cog",                   "Paramètres"),
]


class BottomNavBar(BoxLayout):
    """Barre de navigation inférieure personnalisée."""

    def __init__(self, screen_manager, **kwargs):
        super().__init__(**kwargs)
        self.sm = screen_manager
        self.orientation = "horizontal"
        self.size_hint_y = None
        self.height = "56dp"
        self.md_bg_color = (0.12, 0.12, 0.12, 1)

        self.buttons = {}
        for name, icon, label in NAV_TABS:
            col = BoxLayout(orientation="vertical", padding="2dp")
            btn = MDIconButton(
                icon=icon,
                theme_icon_color="Custom",
                icon_color=(1, 1, 1, 0.6),
                on_release=lambda x, n=name: self.switch(n),
            )
            lbl = MDLabel(
                text=label,
                halign="center",
                font_style="Caption",
                theme_text_color="Custom",
                text_color=(1, 1, 1, 0.6),
                size_hint_y=None,
                height="14dp",
            )
            col.add_widget(btn)
            col.add_widget(lbl)
            self.add_widget(col)
            self.buttons[name] = (btn, lbl)

        self.highlight("home")

    def switch(self, name):
        self.sm.current = name
        self.highlight(name)

    def highlight(self, active):
        for name, (btn, lbl) in self.buttons.items():
            color = (0.4, 0.8, 0.6, 1) if name == active else (1, 1, 1, 0.6)
            btn.icon_color = color
            lbl.text_color = color


class ChoralBookApp(MDApp):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.current_user = None
        self.current_choir = None
        self.current_song = None
        self.current_program = None
        self.local_device_uuid = None

        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.song_service = SongService()

    def build(self):
        try:
            return self._build_inner()
        except Exception:
            traceback.print_exc()
            raise

    def _build_inner(self):
        # Taille de fenêtre bureau
        if platform != "android":
            Window.size = (400, 750)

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

        # Chorale par défaut
        choirs = self.choir_service.list_user_choirs(self.current_user.id)
        if not choirs:
            self.current_choir = self.choir_service.create_choir(
                name="Chorale Saint Paul",
                description="Bibliothèque par défaut",
                owner_id=self.current_user.id,
            )
            blocks_data = [
                {"type": "VERSE",  "content": "Dieu nous appelle aujourd'hui à proclamer sa bonne nouvelle."},
                {"type": "CHORUS", "content": "Gloire au Seigneur dans les cieux, paix sur la terre aux hommes qu'il aime !"},
                {"type": "VERSE",  "content": "Marchons ensemble vers sa lumière pour chanter sa louange."},
            ]
            self.song_service.create_song(
                choir_id=self.current_choir.id,
                title="Dieu Nous Appelle",
                blocks_data=blocks_data,
                created_by=self.current_user.id,
            )
        else:
            self.current_choir = choirs[0]

        # Thème
        theme_mgr = ThemeManager()
        theme_mgr.apply_theme(self)

        # ── Screen Manager (onglets principaux) ──────────────────────────
        tab_sm = MDScreenManager()
        tab_sm.add_widget(HomeScreen(name="home"))
        tab_sm.add_widget(ProgramsScreen(name="programs"))
        tab_sm.add_widget(ChoirScreen(name="choirs"))
        tab_sm.add_widget(SyncScreen(name="sync"))
        tab_sm.add_widget(SettingsScreen(name="settings"))

        # Barre de navigation inférieure
        nav_bar = BottomNavBar(screen_manager=tab_sm)

        # Layout principal : onglets + barre nav
        main_layout = BoxLayout(orientation="vertical")
        main_layout.add_widget(tab_sm)
        main_layout.add_widget(nav_bar)

        # ── Screen Manager global (avec écrans plein écran) ──────────────
        root_sm = MDScreenManager()

        # Écran conteneur principal
        main_screen = MDScreen(name="main")
        main_screen.add_widget(main_layout)
        root_sm.add_widget(main_screen)

        # Écrans plein écran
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

        return root_sm

    def open_screen(self, name):
        """Affiche un écran plein écran (hors des onglets)."""
        self.root_sm.current = name

    def goto_tab(self, name):
        """Revient à un onglet principal (intégré dans l'écran 'main')."""
        self.tab_sm.current = name
        self.root_sm.current = "main"


if __name__ == "__main__":
    ChoralBookApp().run()
