"""
HistoryScreen — Historique d'activité, synchronisation et conflits
Design séparé dans history.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/history/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.label import MDLabel
from kivy.app import App
from app.services.song_service import SongService
from app.sync.conflict import ConflictManager
from app.core.choir_manager import CurrentChoirManager


class HistoryScreen(MDScreen):
    """Historique d'activité, de synchronisation et conflits (Doc 5 §15, Doc 2 F080/F081)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.conflict_mgr = ConflictManager()

    def on_pre_enter(self, *args):
        self.refresh()
        CurrentChoirManager().bind(on_choir_changed=self._on_choir_changed)

    def on_leave(self, *args):
        CurrentChoirManager().unbind(on_choir_changed=self._on_choir_changed)

    def _on_choir_changed(self, manager, choir):
        self.refresh()

    def refresh(self):
        content = self.ids.get("content")
        if not content:
            return
        content.clear_widgets()
        app = App.get_running_app()
        if not app.current_choir:
            return

        # Activity log
        content.add_widget(MDLabel(text="Activité de la chorale", font_style="Title", bold=True))
        logs = self.song_service.get_activity_logs(app.current_choir.id)
        if logs:
            for log in logs[:30]:
                content.add_widget(MDLabel(
                    text=f"{log['created_at']} — {log.get('user_name') or '?'}: {log['action']} ({log['object_type']})",
                    font_style="Label", theme_text_color="Secondary"))
        else:
            content.add_widget(MDLabel(text="Aucune activité enregistrée.", font_style="Label", theme_text_color="Secondary"))

        # Sync history
        content.add_widget(MDLabel(text="Synchronisations", font_style="Title", bold=True))
        syncs = self.song_service.get_sync_history(app.current_choir.id)
        if syncs:
            for s in syncs:
                content.add_widget(MDLabel(
                    text=f"{s['finished_at']} — +{s['added_count']} / ~{s['updated_count']} / conflits {s['conflict_count']}",
                    font_style="Label", theme_text_color="Secondary"))
        else:
            content.add_widget(MDLabel(text="Aucune synchronisation enregistrée.", font_style="Label", theme_text_color="Secondary"))

        # Pending conflicts
        content.add_widget(MDLabel(text="Conflits en attente", font_style="Title", bold=True))
        conflicts = self.conflict_mgr.get_pending_conflicts()
        if conflicts:
            for c in conflicts:
                content.add_widget(MDLabel(
                    text=f"{c['type']} — {c['object_uuid'][:8]} ({c['status']})",
                    font_style="Label", theme_text_color="Error"))
        else:
            content.add_widget(MDLabel(text="Aucun conflit en attente.", font_style="Label", theme_text_color="Secondary"))

    def go_back(self, *args):
        App.get_running_app().goto_tab("settings")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "history.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)