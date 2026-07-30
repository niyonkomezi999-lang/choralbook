"""
SongDetailScreen — Logique métier uniquement
Design séparé dans song_detail.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/song_detail/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDIconButton
from kivy.app import App
from app.widgets.chorus_label import ChorusLabel
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER


class SongDetailScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self.fav_btn = None

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        if not app.current_song:
            self.go_back()
            return

        song = self.song_service.get_song(app.current_song.id)
        app.current_song = song

        # Update toolbar title
        num_str = f"{song.number:03d}" if isinstance(song.number, int) else str(song.number)
        toolbar_title = self.ids.get("toolbar_title")
        if toolbar_title:
            toolbar_title.text = f"{num_str} - {song.title}"

        # Clear previous contents
        content_layout = self.ids.get("content_layout")
        if not content_layout:
            return
        content_layout.clear_widgets()

        # Action toolbar (Favorite, Edit, Delete, Fullscreen, History)
        action_bar = self.ids.get("action_bar")
        if action_bar:
            action_bar.clear_widgets()

            # Favorite Button
            is_fav = self.song_service.is_favorite(app.current_user.id, song.id)
            fav_icon = "star" if is_fav else "star-outline"
            self.fav_btn = MDIconButton(
                icon=fav_icon,
                theme_icon_color="Custom",
                icon_color=(1, 0.75, 0, 1) if is_fav else (0.5, 0.5, 0.5, 1),
                on_release=self.toggle_favorite
            )
            action_bar.add_widget(self.fav_btn)

            # Check permissions for Edit/Delete
            role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
            has_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]

            if has_write:
                edit_btn = MDIconButton(
                    icon="pencil",
                    on_release=self.go_to_edit
                )
                delete_btn = MDIconButton(
                    icon="trash-can",
                    theme_icon_color="Custom",
                    icon_color=(0.9, 0.2, 0.2, 1),
                    on_release=self.delete_song
                )
                action_bar.add_widget(edit_btn)
                action_bar.add_widget(delete_btn)

            # Fullscreen reader button
            fullscreen_btn = MDIconButton(
                icon="fullscreen",
                on_release=self.go_to_reader
            )
            action_bar.add_widget(fullscreen_btn)

            # Version history button
            history_btn = MDIconButton(
                icon="history",
                on_release=self.go_to_history
            )
            action_bar.add_widget(history_btn)

        # Lyrics blocks
        for block in song.blocks:
            # Block type label
            block_header = ChorusLabel(
                block_type=block.type,
                text_content=f"{block.type.capitalize()}:",
                font_size_val=14,
                bold=True
            )
            content_layout.add_widget(block_header)

            # Block body lyrics
            block_body = ChorusLabel(
                block_type=block.type,
                text_content=block.content,
                font_size_val=18
            )
            content_layout.add_widget(block_body)

    def toggle_favorite(self, instance):
        app = App.get_running_app()
        song = app.current_song
        is_fav = self.song_service.is_favorite(app.current_user.id, song.id)
        if is_fav:
            self.song_service.remove_favorite(app.current_user.id, song.id)
            if self.fav_btn:
                self.fav_btn.icon = "star-outline"
                self.fav_btn.icon_color = (0.5, 0.5, 0.5, 1)
        else:
            self.song_service.add_favorite(app.current_user.id, song.id)
            if self.fav_btn:
                self.fav_btn.icon = "star"
                self.fav_btn.icon_color = (1, 0.75, 0, 1)

    def delete_song(self, instance):
        app = App.get_running_app()
        self.song_service.logical_delete_song(app.current_song.id, app.current_user.id)
        self.go_back()

    def go_to_edit(self, instance):
        App.get_running_app().open_screen("song_edit")

    def go_to_reader(self, instance):
        App.get_running_app().open_screen("song_reader")

    def go_to_history(self, instance):
        App.get_running_app().open_screen("song_history")

    def go_back(self, *args):
        App.get_running_app().goto_tab("home")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "song_detail.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)