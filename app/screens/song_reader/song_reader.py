"""
SongReaderScreen — Lecteur plein écran des paroles avec zoom
Design séparé dans song_reader.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/song_reader/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivy.app import App
from app.widgets.chorus_label import ChorusLabel, CoupletBlockWidget, RefrainBlockWidget
from app.themes.theme_manager import ThemeManager


class SongReaderScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.font_size_val = 22  # default large font for reading

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        if not app.current_song:
            self.exit_reader()
            return

        self.refresh_lyrics()

    def refresh_lyrics(self):
        lyrics_layout = self.ids.get("lyrics_layout")
        if not lyrics_layout:
            return
        lyrics_layout.clear_widgets()
        app = App.get_running_app()
        if not app or not app.current_song:
            return
        song = app.current_song

        # Title Header in Reader
        title_label = ChorusLabel(
            block_type="INTRO",
            text_content=song.title,
            font_size_val=self.font_size_val + 4,
            bold=True,
            halign="center"
        )
        lyrics_layout.add_widget(title_label)

        # Display each block in real order with automatic verse numbering
        couplet_count = 0
        for block in song.blocks:
            raw_type = str(block.type).strip().lower()
            b_type = "refrain" if raw_type in ("refrain", "chorus") else "couplet"

            if b_type == "couplet":
                couplet_count += 1
                body = CoupletBlockWidget(
                    verse_number=couplet_count,
                    text_content=block.content,
                    font_size_val=self.font_size_val
                )
            else:
                body = RefrainBlockWidget(
                    text_content=block.content,
                    font_size_val=self.font_size_val
                )
            lyrics_layout.add_widget(body)

    def apply_font_size_update(self):
        lyrics_layout = self.ids.get("lyrics_layout")
        if not lyrics_layout or not lyrics_layout.children:
            self.refresh_lyrics()
            return

        for child in lyrics_layout.children:
            if isinstance(child, ChorusLabel):
                child.update_font_size(self.font_size_val + 4)
            elif hasattr(child, "update_font_size"):
                child.update_font_size(self.font_size_val)
        
        lyrics_layout.do_layout()

    def zoom_in(self, *args):
        if self.font_size_val < 40:
            self.font_size_val += 2
            self.apply_font_size_update()

    def zoom_out(self, *args):
        if self.font_size_val > 14:
            self.font_size_val -= 2
            self.apply_font_size_update()

    def exit_reader(self, *args):
        self.manager.current = "song_detail"


# Chargement automatique du fichier KV (design séparé — Doc 10 §5)
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "song_reader.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)