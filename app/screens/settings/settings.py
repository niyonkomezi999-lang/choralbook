"""
SettingsScreen — Logique métier uniquement
Design séparé dans settings.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/settings/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivy.app import App
from kivy.clock import Clock
import os
import shutil
from datetime import datetime

from app.core.app_config import AppConfig
from app.themes.theme_manager import ThemeManager
from app.services.song_service import SongService
from app.services.program_service import ProgramService
from app.core.choir_manager import CurrentChoirManager


class SettingsScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.theme_mgr = ThemeManager()
        self.song_service = SongService()
        self.program_service = ProgramService()

    def open_recycle(self, instance=None):
        App.get_running_app().open_screen("recycle")

    def open_history(self, instance=None):
        App.get_running_app().open_screen("history")

    def go_back(self, *args):
        App.get_running_app().return_to_chants()

    def on_pre_enter(self, *args):
        self.refresh_stats()
        CurrentChoirManager().bind(on_choir_changed=self._on_choir_changed)

    def on_leave(self, *args):
        CurrentChoirManager().unbind(on_choir_changed=self._on_choir_changed)

    def _on_choir_changed(self, manager, choir):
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

        stats_songs = self.ids.get("stats_songs")
        stats_categories = self.ids.get("stats_categories")
        stats_programs = self.ids.get("stats_programs")
        if stats_songs:
            stats_songs.text = str(len(songs))
        if stats_categories:
            stats_categories.text = str(len(categories))
        if stats_programs:
            stats_programs.text = str(programs_count)

    def toggle_dark_mode(self, instance=None):
        app = App.get_running_app()
        self.theme_mgr.toggle_theme(app)

    def center_action_button_text(self, button, *args):
        button.bind(width=self._center_action_button_text)
        Clock.schedule_once(
            lambda _dt: self._center_action_button_text(button), 0.21
        )

    @staticmethod
    def _center_action_button_text(button, *_args):
        label = getattr(button, "_button_text", None)
        if label:
            label.x = (button.width - label.width) / 2

    def create_backup(self, instance=None):
        db_path = AppConfig.get_db_path()
        if not os.path.exists(db_path):
            return

        backup_dir = AppConfig.get_backup_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_filename = f"choralbook_backup_{timestamp}.db"
        backup_path = os.path.join(backup_dir, backup_filename)

        backup_status = self.ids.get("backup_status")
        try:
            shutil.copy2(db_path, backup_path)
            if backup_status:
                backup_status.text = f"Dernière sauvegarde: {backup_filename}"
        except Exception as e:
            if backup_status:
                backup_status.text = f"Erreur de sauvegarde: {e}"

    def restore_backup(self, instance=None):
        backup_dir = AppConfig.get_backup_dir()
        if not os.path.exists(backup_dir):
            return

        backup_status = self.ids.get("backup_status")
        # Find latest backup file
        backups = [f for f in os.listdir(backup_dir) if f.startswith("choralbook_backup_") and f.endswith(".db")]
        if not backups:
            if backup_status:
                backup_status.text = "Aucune sauvegarde disponible."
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
            if backup_status:
                backup_status.text = f"Restauration réussie: {os.path.basename(latest_backup)}"
            # Re-init connection
            db_conn.get_connection()
            self.refresh_stats()
        except Exception as e:
            if backup_status:
                backup_status.text = f"Erreur de restauration: {e}"


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "settings.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)