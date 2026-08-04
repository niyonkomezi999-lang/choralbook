"""
RecycleScreen — Corbeille : restauration et suppression définitive
Design séparé dans recycle.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/recycle/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.app import App
from kivy.metrics import dp
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER
from app.core.choir_manager import CurrentChoirManager


class RecycleScreen(MDScreen):
    """Corbeille : restauration et suppression définitive (Doc 5 §16, RM070/072)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.choir_service = ChoirService()

    def on_pre_enter(self, *args):
        self.refresh()
        CurrentChoirManager().bind(on_choir_changed=self._on_choir_changed)

    def on_leave(self, *args):
        CurrentChoirManager().unbind(on_choir_changed=self._on_choir_changed)

    def _on_choir_changed(self, manager, choir):
        self.refresh()

    def refresh(self):
        list_layout = self.ids.get("list_layout")
        if not list_layout:
            return
        list_layout.clear_widgets()
        app = App.get_running_app()
        if not app.current_choir:
            return
        role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
        can_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]
        can_admin = role == ROLE_ADMIN

        purge_old_btn = self.ids.get("purge_old_btn")
        if purge_old_btn:
            purge_old_btn.disabled = not can_admin
        empty_btn = self.ids.get("empty_btn")
        if empty_btn:
            empty_btn.disabled = not can_admin

        items = self.song_service.get_recycle_bin_songs(app.current_choir.id)
        if not items:
            list_layout.add_widget(MDLabel(text="Corbeille vide.", font_style="Body"))
            return

        for item in items:
            song = item["song"]
            card = MDCard(orientation="vertical", spacing=dp(6), padding=dp(10),
                          size_hint_y=None, height=dp(110), radius=[dp(8)] * 4)
            card.add_widget(MDLabel(text=f"{song.number:03d} - {song.title}", font_style="Title", bold=True))
            who = item.get("deleted_by_name") or "?"
            card.add_widget(MDLabel(text=f"Supprimé le {item['deleted_at']} par {who}",
                                    font_style="Label", theme_text_color="Secondary"))
            btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(36))
            if can_write:
                btn = MDButton(on_release=lambda x, u=song.uuid: self.do_restore(u))
                btn.add_widget(MDButtonText(text="Restaurer"))
                btn_box.add_widget(btn)
            if can_admin:
                btn = MDButton(on_release=lambda x, u=song.uuid: self.do_purge(u))
                btn.add_widget(MDButtonText(text="Supprimer définitivement"))
                btn_box.add_widget(btn)
            card.add_widget(btn_box)
            list_layout.add_widget(card)

    def do_restore(self, song_uuid):
        app = App.get_running_app()
        self.song_service.restore_song(song_uuid, app.current_user.id)
        self.refresh()

    def do_purge(self, song_uuid):
        app = App.get_running_app()
        list_layout = self.ids.get("list_layout")
        try:
            self.song_service.permanently_delete_song(app.current_choir.id, song_uuid, app.current_user.id)
        except Exception as e:
            if list_layout:
                list_layout.add_widget(MDLabel(text=f"Erreur: {e}", theme_text_color="Error"))
        self.refresh()

    def do_purge_old(self, *args):
        app = App.get_running_app()
        list_layout = self.ids.get("list_layout")
        try:
            count = self.song_service.purge_recycle_bin(app.current_choir.id, app.current_user.id, days_old=30)
            self.refresh()
            if count and list_layout:
                list_layout.add_widget(MDLabel(text=f"{count} chant(s) purgé(s)."))
        except Exception as e:
            if list_layout:
                list_layout.add_widget(MDLabel(text=f"Erreur: {e}", theme_text_color="Error"))

    def do_empty(self, *args):
        app = App.get_running_app()
        list_layout = self.ids.get("list_layout")
        try:
            count = self.song_service.empty_recycle_bin_completely(app.current_choir.id, app.current_user.id)
            self.refresh()
            if list_layout:
                list_layout.add_widget(MDLabel(text=f"{count} chant(s) supprimé(s) définitivement."))
        except Exception as e:
            if list_layout:
                list_layout.add_widget(MDLabel(text=f"Erreur: {e}", theme_text_color="Error"))

    def go_back(self, *args):
        App.get_running_app().goto_tab("settings")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "recycle.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)