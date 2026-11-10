"""
HistoryScreen — Historique d'activité, synchronisation et conflits
Design séparé dans history.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/history/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDIcon, MDLabel
from kivy.app import App
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.utils import get_color_from_hex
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

        colors = self._colors()
        content.add_widget(MDLabel(
            text="Suivez les changements et les échanges de votre chorale.",
            size_hint_y=None,
            height=dp(22),
            font_size="12sp",
            theme_text_color="Custom",
            text_color=colors["muted"],
        ))

        logs = self.song_service.get_activity_logs(app.current_choir.id)
        if logs:
            activity_rows = [
                f"{log['action']} ({log['object_type']})\n"
                f"{log['created_at']} · {log['user_name'] or '?'}"
                for log in logs[:30]
            ]
        else:
            activity_rows = ["Aucune activité enregistrée."]
        self._add_section(
            content, "Activité de la chorale", "history", activity_rows
        )

        syncs = self.song_service.get_sync_history(app.current_choir.id)
        if syncs:
            sync_rows = [
                f"+{sync['added_count']} ajoutés · "
                f"~{sync['updated_count']} modifiés\n"
                f"{sync['finished_at']} · {sync['conflict_count']} conflits"
                for sync in syncs
            ]
        else:
            sync_rows = ["Aucune synchronisation enregistrée."]
        self._add_section(content, "Synchronisations", "sync", sync_rows)

        conflicts = self.conflict_mgr.get_pending_conflicts()
        if conflicts:
            error_color = colors["error"]
            conflict_rows = [
                (f"{conflict['type']}\n"
                 f"{conflict['object_uuid'][:8]} · {conflict['status']}",
                 error_color)
                for conflict in conflicts
            ]
        else:
            conflict_rows = ["Aucun conflit en attente."]
        self._add_section(
            content, "Conflits en attente", "alert-circle-outline",
            conflict_rows,
        )

    @staticmethod
    def _colors():
        is_dark = App.get_running_app().theme_cls.theme_style == "Dark"
        return {
            "title": get_color_from_hex("#F4F4F5" if is_dark else "#0F172A"),
            "text": get_color_from_hex("#C4C8D4" if is_dark else "#475569"),
            "muted": get_color_from_hex("#8A93A8" if is_dark else "#64748B"),
            "card": get_color_from_hex("#12141D" if is_dark else "#FFFFFF"),
            "error": get_color_from_hex("#F87171" if is_dark else "#DC2626"),
        }

    def _add_section(self, content, title, icon, rows):
        colors = self._colors()
        heading = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(28),
            spacing=dp(8),
        )
        heading.add_widget(MDIcon(
            icon=icon,
            size_hint=(None, None),
            size=(dp(20), dp(20)),
            pos_hint={"center_y": 0.5},
            theme_icon_color="Custom",
            icon_color=get_color_from_hex("#7C4DFF"),
        ))
        heading.add_widget(MDLabel(
            text=title,
            font_size="16sp",
            bold=True,
            theme_text_color="Custom",
            text_color=colors["title"],
        ))
        content.add_widget(heading)

        card = MDCard(
            orientation="vertical",
            size_hint=(1, None),
            height=dp(1),
            padding=[dp(14), dp(12), dp(14), dp(12)],
            spacing=dp(8),
            radius=[dp(16)],
            elevation=0,
            md_bg_color=colors["card"],
        )
        card.bind(minimum_height=card.setter("height"))

        for row in rows:
            if isinstance(row, tuple):
                text, text_color = row
            else:
                text = row
                text_color = colors["muted"] if text.startswith("Aucune") or text.startswith("Aucun") else colors["text"]

            label = MDLabel(
                text=text,
                size_hint_y=None,
                height=dp(28),
                font_size="12sp",
                theme_text_color="Custom",
                text_color=text_color,
                halign="left",
                valign="middle",
            )
            label.bind(width=self._update_row_text_size)
            label.bind(texture_size=self._update_row_height)
            card.add_widget(label)

        content.add_widget(card)

    @staticmethod
    def _update_row_text_size(label, width):
        label.text_size = (width, None)

    @staticmethod
    def _update_row_height(label, texture_size):
        label.height = max(dp(24), texture_size[1] + dp(6))

    def go_back(self, *args):
        App.get_running_app().goto_tab("settings")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "history.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)