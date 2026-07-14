from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDRaisedButton, MDIconButton
from kivymd.uix.toolbar import MDTopAppBar
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.app import App
from kivy.metrics import dp
import os
import shutil
from datetime import datetime

from app.core.app_config import AppConfig
from app.themes.theme_manager import ThemeManager
from app.services.song_service import SongService
from app.services.program_service import ProgramService

class SettingsScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.theme_mgr = ThemeManager()
        self.song_service = SongService()
        self.program_service = ProgramService()
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")
        
        # Toolbar
        self.toolbar = MDTopAppBar(
            title="Paramètres & Statistiques",
            elevation=4
        )
        main_layout.add_widget(self.toolbar)
        
        scroll = ScrollView(do_scroll_y=True)
        content = BoxLayout(orientation="vertical", spacing=dp(16), padding=dp(12), size_hint_y=None)
        content.bind(minimum_height=content.setter('height'))
        
        # 1. Dark Mode Panel
        theme_card = MDCard(
            orientation="horizontal",
            padding=dp(12),
            spacing=dp(10),
            size_hint_y=None,
            height=dp(60),
            radius=[dp(12), dp(12), dp(12), dp(12)]
        )
        theme_lbl = MDLabel(text="Mode Sombre", font_style="Subtitle1", bold=True)
        theme_btn = MDIconButton(
            icon="brightness-6",
            on_release=self.toggle_dark_mode
        )
        theme_card.add_widget(theme_lbl)
        theme_card.add_widget(theme_btn)
        content.add_widget(theme_card)
        
        # 2. Backup & Restore Panel
        backup_card = MDCard(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(10),
            size_hint_y=None,
            height=dp(150),
            radius=[dp(12), dp(12), dp(12), dp(12)]
        )
        backup_lbl = MDLabel(text="Sauvegarde & Restauration", font_style="Subtitle1", bold=True)
        self.backup_status = MDLabel(text="Dernière opération: --", font_style="Caption", theme_text_color="Secondary")
        
        btns_layout = BoxLayout(orientation="horizontal", spacing=dp(10))
        btn_backup = MDRaisedButton(
            text="Créer Sauvegarde",
            on_release=self.create_backup
        )
        btn_restore = MDRaisedButton(
            text="Restaurer Sauvegarde",
            on_release=self.restore_backup
        )
        btns_layout.add_widget(btn_backup)
        btns_layout.add_widget(btn_restore)
        
        backup_card.add_widget(backup_lbl)
        backup_card.add_widget(self.backup_status)
        backup_card.add_widget(btns_layout)
        content.add_widget(backup_card)
        
        # 3. Statistics Panel
        stats_card = MDCard(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(8),
            size_hint_y=None,
            height=dp(160),
            radius=[dp(12), dp(12), dp(12), dp(12)]
        )
        stats_lbl = MDLabel(text="Statistiques Chorale active", font_style="Subtitle1", bold=True)
        self.stats_songs = MDLabel(text="Nombre de chants: --", font_style="Body2")
        self.stats_categories = MDLabel(text="Nombre de catégories: --", font_style="Body2")
        self.stats_programs = MDLabel(text="Nombre de programmes: --", font_style="Body2")
        
        stats_card.add_widget(stats_lbl)
        stats_card.add_widget(self.stats_songs)
        stats_card.add_widget(self.stats_categories)
        stats_card.add_widget(self.stats_programs)
        content.add_widget(stats_card)

        # Navigation card (Corbeille / Historique)
        nav_card = MDCard(
            orientation="vertical", padding=dp(12), spacing=dp(10),
            size_hint_y=None, height=dp(120), radius=[dp(12)] * 4)
        nav_card.add_widget(MDLabel(text="Gestion avancée", font_style="Subtitle1", bold=True))
        nav_btns = BoxLayout(orientation="horizontal", spacing=dp(10))
        nav_btns.add_widget(MDRaisedButton(text="Corbeille", on_release=self.open_recycle))
        nav_btns.add_widget(MDRaisedButton(text="Historique", on_release=self.open_history))
        nav_card.add_widget(nav_btns)
        content.add_widget(nav_card)

        scroll.add_widget(content)
        main_layout.add_widget(scroll)
        self.add_widget(main_layout)

    def open_recycle(self, instance):
        App.get_running_app().open_screen("recycle")

    def open_history(self, instance):
        App.get_running_app().open_screen("history")

    def on_pre_enter(self, *args):
        self.refresh_stats()

    def refresh_stats(self):
        app = App.get_running_app()
        if not app.current_choir:
            return
            
        songs = self.song_service.get_songs_by_choir(app.current_choir.id)
        categories = self.song_service.list_categories(app.current_choir.id)
        # Combine upcoming and archived programs to get full count
        upcoming = self.program_service.get_upcoming_programs(app.current_choir.id)
        archived = self.program_service.get_archived_programs(app.current_choir.id)
        programs_count = len(upcoming) + len(archived)
        
        self.stats_songs.text = f"Nombre de chants actifs: {len(songs)}"
        self.stats_categories.text = f"Nombre de catégories: {len(categories)}"
        self.stats_programs.text = f"Nombre de programmes: {programs_count}"

    def toggle_dark_mode(self, instance):
        app = App.get_running_app()
        self.theme_mgr.toggle_theme(app)

    def create_backup(self, instance):
        db_path = AppConfig.get_db_path()
        if not os.path.exists(db_path):
            return
            
        backup_dir = AppConfig.get_backup_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_filename = f"choralbook_backup_{timestamp}.db"
        backup_path = os.path.join(backup_dir, backup_filename)
        
        try:
            shutil.copy2(db_path, backup_path)
            self.backup_status.text = f"Dernière sauvegarde: {backup_filename}"
        except Exception as e:
            self.backup_status.text = f"Erreur de sauvegarde: {e}"

    def restore_backup(self, instance):
        backup_dir = AppConfig.get_backup_dir()
        if not os.path.exists(backup_dir):
            return
            
        # Find latest backup file
        backups = [f for f in os.listdir(backup_dir) if f.startswith("choralbook_backup_") and f.endswith(".db")]
        if not backups:
            self.backup_status.text = "Aucune sauvegarde disponible."
            return
            
        backups.sort()
        latest_backup = os.path.join(backup_dir, backups[-1])
        db_path = AppConfig.get_db_path()
        
        # Close connection before restoring to avoid file lock
        from app.database.connection import DatabaseConnection
        db_conn = DatabaseConnection()
        db_conn.close()
        
        try:
            shutil.copy2(latest_backup, db_path)
            self.backup_status.text = f"Restauration réussie: {os.path.basename(latest_backup)}"
            # Re-init connection
            db_conn.get_connection()
            self.refresh_stats()
        except Exception as e:
            self.backup_status.text = f"Erreur de restauration: {e}"
