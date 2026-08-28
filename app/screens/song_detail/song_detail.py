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
from app.widgets.song_card import (
    C_TITLE_LIGHT,
    C_TITLE_DARK,
    C_FAV_ON,
    C_FAV_OFF_LIGHT,
    C_FAV_OFF_DARK,
)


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

        # AppBar ligne 1 : numéro et titre partagent EXACTEMENT la même couleur.
        # La hiérarchie vient uniquement de la typographie (numéro Medium / titre SemiBold).
        theme_style = app.theme_cls.theme_style
        title_color = C_TITLE_LIGHT if theme_style == "Light" else C_TITLE_DARK

        num_str = f"{song.number:03d}" if isinstance(song.number, int) else str(song.number)
        toolbar_number_label = self.ids.get("toolbar_number_label")
        toolbar_title = self.ids.get("toolbar_title")
        if toolbar_number_label:
            toolbar_number_label.text = num_str
            toolbar_number_label.text_color = title_color
        if toolbar_title:
            toolbar_title.text = song.title
            toolbar_title.text_color = title_color
            toolbar_title.markup = True

        # Favori — cœur STRICTEMENT identique à celui de la page d'accueil (SongCard)
        # Mêmes icônes, mêmes couleurs et même taille visuelle (20sp)
        fav_btn = self.ids.get("fav_btn")
        if fav_btn:
            is_fav = self.song_service.is_favorite(app.current_user.id, song.id)
            fav_btn.icon = "heart" if is_fav else "heart-outline"
            fav_btn.icon_color = C_FAV_ON if is_fav else (
                C_FAV_OFF_LIGHT if theme_style == "Light" else C_FAV_OFF_DARK
            )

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
                    icon_color=C_FAV_ON,  # #7C4DFF - Violet ChoralBook
                    on_release=self.go_to_edit,
                    size_hint=(None, None),
                    size=(dp(36), dp(36)),
                    font_size="20sp",
                    pos_hint={"center_y": .5}
                )
                delete_btn = MDIconButton(
                    icon="trash-can-outline",
                    theme_icon_color="Custom",
                    icon_color=(237/255, 69/255, 69/255, 0.85),  # #ED4545 - Rouge discret
                    on_release=self.delete_song,
                    size_hint=(None, None),
                    size=(dp(36), dp(36)),
                    font_size="20sp",
                    pos_hint={"center_y": .5}
                )
                edit_delete_container.add_widget(edit_btn)
                edit_delete_container.add_widget(delete_btn)

        # Refresh lyrics display: clear the lyric container and rebuild
        lyric_container = self.ids.get("lyric_container")
        if lyric_container:
            lyric_container.clear_widgets()
            couplet_count = 0
            for block in song.blocks:
                raw_type = str(block.type).strip().lower()
                b_type = "refrain" if raw_type in ("refrain", "chorus") else "couplet"

                if b_type == "couplet":
                    couplet_count += 1
                    header_text = f"Couplet {couplet_count}"
                else:
                    header_text = "Refrain"

                # Block header (Couplet 1, Couplet 2... ou Refrain)
                block_header = ChorusLabel(
                    block_type=b_type,
                    text_content=header_text,
                    font_size_val=16,
                    bold=True
                )
                lyric_container.add_widget(block_header)

                # Block body lyrics
                block_body = ChorusLabel(
                    block_type=b_type,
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
            instance.icon_color = (
                C_FAV_OFF_LIGHT if app.theme_cls.theme_style == "Light" else C_FAV_OFF_DARK
            )
        else:
            self.song_service.add_favorite(app.current_user.id, song.id)
            instance.icon = "heart"
            instance.icon_color = C_FAV_ON  # #7C4DFF - Violet ChoralBook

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