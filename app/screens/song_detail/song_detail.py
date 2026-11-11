"""
SongDetailScreen — Logique métier uniquement
Design séparé dans song_detail.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/song_detail/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import BoxLayout
from app.screens.program_detail.program_detail import ConfirmDeleteModal
from kivy.app import App
from kivy.metrics import dp
from app.widgets.chorus_label import ChorusLabel, CoupletBlockWidget, RefrainBlockWidget
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER
from kivymd.uix.button import MDIconButton
from kivy.utils import get_color_from_hex
from app.widgets.song_card import (
    C_TITLE_LIGHT,
    C_TITLE_DARK,
    C_TEXT_MUTED_LIGHT,
    C_TEXT_MUTED_DARK,
    C_FAV_ON,
    C_FAV_OFF_LIGHT,
    C_FAV_OFF_DARK,
)


class SongDetailScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self.font_size_val = 22  # MÊME taille de police par défaut que la page reader (SongReaderScreen)

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        if not app.current_song:
            self.go_back()
            return

        song = self.song_service.get_song(app.current_song.id)
        app.current_song = song

        # AppBar ligne 1 : numéro (secondaire) + séparateur + titre (SemiBold principal).
        theme_style = app.theme_cls.theme_style
        title_color = C_TITLE_LIGHT if theme_style == "Light" else C_TITLE_DARK
        muted_color = C_TEXT_MUTED_LIGHT if theme_style == "Light" else C_TEXT_MUTED_DARK

        num_str = f"{song.number:03d}" if isinstance(song.number, int) else str(song.number)
        toolbar_number_label = self.ids.get("toolbar_number_label")
        toolbar_title = self.ids.get("toolbar_title")
        if toolbar_number_label:
            toolbar_number_label.text = num_str
            toolbar_number_label.text_color = muted_color
        if toolbar_title:
            toolbar_title.text = song.title
            toolbar_title.text_color = title_color
            toolbar_title.markup = True

        # ── Ligne 2 : 5 fonctions occupant 100% de la largeur horizontale ──
        action_bar_line = self.ids.get("action_bar_line")
        if action_bar_line:
            action_bar_line.clear_widgets()

            is_fav = self.song_service.is_favorite(app.current_user.id, song.id)
            fav_btn = MDIconButton(
                icon="heart" if is_fav else "heart-outline",
                font_size="20sp",
                size_hint=(None, None),
                size=(dp(36), dp(36)),
                pos_hint={"center_y": .5},
                theme_icon_color="Custom",
                icon_color=C_FAV_ON if is_fav else (
                    C_FAV_OFF_LIGHT if theme_style == "Light" else C_FAV_OFF_DARK
                ),
                on_release=lambda x: self.toggle_favorite(x)
            )

            buttons = [fav_btn]

            role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
            has_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]
            if has_write:
                edit_btn = MDIconButton(
                    icon="pencil",
                    theme_icon_color="Custom",
                    icon_color=muted_color,
                    on_release=self.go_to_edit,
                    size_hint=(None, None),
                    size=(dp(36), dp(36)),
                    font_size="20sp",
                    pos_hint={"center_y": .5}
                )
                delete_btn = MDIconButton(
                    icon="trash-can-outline",
                    theme_icon_color="Custom",
                    icon_color=(220/255, 80/255, 80/255, 0.7),
                    on_release=self.delete_song,
                    size_hint=(None, None),
                    size=(dp(36), dp(36)),
                    font_size="20sp",
                    pos_hint={"center_y": .5}
                )
                buttons.append(edit_btn)
                buttons.append(delete_btn)

            fullscreen_btn = MDIconButton(
                icon="fullscreen",
                font_size="20sp",
                size_hint=(None, None),
                size=(dp(36), dp(36)),
                pos_hint={"center_y": .5},
                theme_icon_color="Custom",
                icon_color=muted_color,
                on_release=self.go_to_reader
            )
            buttons.append(fullscreen_btn)

            history_btn = MDIconButton(
                icon="history",
                font_size="20sp",
                size_hint=(None, None),
                size=(dp(36), dp(36)),
                pos_hint={"center_y": .5},
                theme_icon_color="Custom",
                icon_color=muted_color,
                on_release=self.go_to_history
            )
            buttons.append(history_btn)

            from kivy.uix.widget import Widget
            action_bar_line.add_widget(Widget(size_hint_x=1))
            for btn in buttons:
                action_bar_line.add_widget(btn)
            action_bar_line.add_widget(Widget(size_hint_x=1))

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
                    block_body = CoupletBlockWidget(
                        verse_number=couplet_count,
                        text_content=block.content,
                        font_size_val=self.font_size_val
                    )
                else:
                    block_body = RefrainBlockWidget(
                        text_content=block.content,
                        font_size_val=self.font_size_val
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
        song = app.current_song
        if not song:
            return

        def _do_delete():
            self.song_service.logical_delete_song(song.id, app.current_user.id)
            if hasattr(app, "goto_tab"):
                app.goto_tab("home")
            else:
                self.go_back()

        modal = ConfirmDeleteModal(
            item_title=song.title,
            item_type="chant",
            on_confirm=_do_delete,
        )
        modal.open()

    def go_to_edit(self, instance):
        App.get_running_app().open_screen("song_edit")

    def go_to_reader(self, instance):
        App.get_running_app().open_screen("song_reader")

    def go_to_history(self, instance):
        App.get_running_app().open_screen("song_history")

    def go_back(self, *args):
        app = App.get_running_app()
        if hasattr(app, "go_back"):
            app.go_back()
        else:
            app.goto_tab("home")


# Chargement automatique du fichier KV (design séparé — Doc 10 §5)
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "song_detail.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)