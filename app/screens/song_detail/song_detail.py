"""
SongDetailScreen — Logique métier uniquement
Design séparé dans song_detail.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/song_detail/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import BoxLayout
from kivy.app import App
from kivy.metrics import dp
from app.widgets.chorus_label import ChorusLabel
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER
from kivymd.uix.button import MDIconButton
from kivy.utils import get_color_from_hex


class SongDetailScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.choir_service = ChoirService()

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        if not app.current_song:
            self.go_back()
            return

        song = self.song_service.get_song(app.current_song.id)
        app.current_song = song

        # Update toolbar title and number - update the label directly
        num_str = f"{song.number:03d}" if isinstance(song.number, int) else str(song.number)
        toolbar_number_label = self.ids.get("toolbar_number_label")
        toolbar_title = self.ids.get("toolbar_title")
        if toolbar_number_label:
            toolbar_number_label.text = num_str
            # The label already has the correct color (#4F46E5) set in KV, which is invariant
        if toolbar_title:
            if app.theme_cls.theme_style == "Light":
                title_color = (15/255, 23/255, 42/255, 1)  # #0F172A
            else:
                title_color = (244/255, 244/255, 245/255, 1)  # #F4F4F5
            toolbar_title.text = song.title
            toolbar_title.text_color = title_color
            toolbar_title.markup = True

        # Update favorite button state directly (using heart now)
        fav_btn = self.ids.get("fav_btn")
        if fav_btn:
            is_fav = self.song_service.is_favorite(app.current_user.id, song.id)
            fav_btn.icon = "heart" if is_fav else "heart-outline"
            if is_fav:
                fav_btn.icon_color = (124/255, 77/255, 255/255, 1)  # #7C4DFF - Violet ChoralBook
            else:
                if app.theme_cls.theme_style == "Light":
                    fav_btn.icon_color = (148/255, 163/255, 184/255, 1)  # #94A3B8
                else:
                    fav_btn.icon_color = (138/255, 147/255, 168/255, 1)  # #8A93A8

        # Update edit/delete buttons based on permissions
        edit_delete_container = self.ids.get("edit_delete_container")
        if edit_delete_container:
            edit_delete_container.clear_widgets()
            role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
            has_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]
            if has_write:
                edit_btn = MDIconButton(
                    icon="pencil",
                    theme_icon_color="Custom",
                    icon_color=(124/255, 77/255, 255/255, 1),  # #7C4DFF - Violet ChoralBook
                    on_release=self.go_to_edit
                )
                delete_btn = MDIconButton(
                    icon="trash-can",
                    theme_icon_color="Custom",
                    icon_color=(237/255, 69/255, 69/255, 1),  # #ED4545 - Red discreet
                    on_release=self.delete_song
                )
                edit_delete_container.add_widget(edit_btn)
                edit_delete_container.add_widget(delete_btn)

        # Set colors for fullscreen and history buttons (neutral)
        if app.theme_cls.theme_style == "Light":
            neutral_color = (57/255, 69/255, 89/255, 1)  # #394555
        else:
            neutral_color = (112/255, 117/255, 133/255, 1)  # #707585
        fullscreen_btn = self.ids.get("fullscreen_btn")
        history_btn = self.ids.get("history_btn")
        if fullscreen_btn:
            fullscreen_btn.icon_color = neutral_color
        if history_btn:
            history_btn.icon_color = neutral_color

        # Refresh lyrics display: clear the lyric container and rebuild
        lyric_container = self.ids.get("lyric_container")
        if lyric_container:
            lyric_container.clear_widgets()
            for block in song.blocks:
                # Block type label
                block_header = ChorusLabel(
                    block_type=block.type,
                    text_content=f"{block.type.capitalize()}:",
                    font_size_val=16,
                    bold=True
                )
                lyric_container.add_widget(block_header)

                # Block body lyrics
                block_body = ChorusLabel(
                    block_type=block.type,
                    text_content=block.content,
                    font_size_val=20
                )
                lyric_container.add_widget(block_body)

    def toggle_favorite(self, instance):
        app = App.get_running_app()
        song = app.current_song
        if not song:
            return
        
        current_is_fav = self.song_service.is_favorite(app.current_user.id, song.id)
        if current_is_fav:
            self.song_service.remove_favorite(app.current_user.id, song.id)
            instance.icon = "heart-outline"
            if app.theme_cls.theme_style == "Light":
                instance.icon_color = (148/255, 163/255, 184/255, 1)  # #94A3B8
            else:
                instance.icon_color = (138/255, 147/255, 168/255, 1)  # #8A93A8
        else:
            self.song_service.add_favorite(app.current_user.id, song.id)
            instance.icon = "heart"
            instance.icon_color = (124/255, 77/255, 255/255, 1)  # #7C4DFF - Violet ChoralBook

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


# Chargement automatique du fichier KV (design séparé — Doc 10 §5)
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "song_detail.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)