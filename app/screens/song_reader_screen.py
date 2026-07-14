from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDIconButton
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.app import App
from kivy.metrics import dp
from app.widgets.chorus_label import ChorusLabel

class SongReaderScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.font_size_val = 22  # default large font for reading
        self.build_ui()

    def build_ui(self):
        # Main layout
        self.main_layout = BoxLayout(orientation="vertical")
        
        # Reader control bar (Zoom buttons and Close button)
        control_bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), padding=dp(10), spacing=dp(15))
        
        zoom_in_btn = MDIconButton(
            icon="magnify-plus",
            on_release=self.zoom_in
        )
        zoom_out_btn = MDIconButton(
            icon="magnify-minus",
            on_release=self.zoom_out
        )
        close_btn = MDIconButton(
            icon="fullscreen-exit",
            on_release=self.exit_reader
        )
        
        control_bar.add_widget(zoom_out_btn)
        control_bar.add_widget(zoom_in_btn)
        control_bar.add_widget(BoxLayout()) # Spacer
        control_bar.add_widget(close_btn)
        
        self.main_layout.add_widget(control_bar)
        
        # Scrollable lyrics area
        scroll = ScrollView(do_scroll_y=True)
        self.lyrics_layout = BoxLayout(orientation="vertical", spacing=dp(20), padding=dp(20), size_hint_y=None)
        self.lyrics_layout.bind(minimum_height=self.lyrics_layout.setter('height'))
        
        scroll.add_widget(self.lyrics_layout)
        self.main_layout.add_widget(scroll)
        
        self.add_widget(self.main_layout)

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        if not app.current_song:
            self.exit_reader()
            return
            
        self.refresh_lyrics()

    def refresh_lyrics(self):
        self.lyrics_layout.clear_widgets()
        app = App.get_running_app()
        song = app.current_song
        
        # Title Header in Reader
        title_label = ChorusLabel(
            block_type="INTRO",
            text_content=song.title,
            font_size_val=self.font_size_val + 4,
            bold=True,
            halign="center"
        )
        self.lyrics_layout.add_widget(title_label)
        
        # Display each block
        for block in song.blocks:
            body = ChorusLabel(
                block_type=block.type,
                text_content=block.content,
                font_size_val=self.font_size_val
            )
            self.lyrics_layout.add_widget(body)

    def zoom_in(self, instance):
        if self.font_size_val < 40:
            self.font_size_val += 2
            self.refresh_lyrics()

    def zoom_out(self, instance):
        if self.font_size_val > 14:
            self.font_size_val -= 2
            self.refresh_lyrics()

    def exit_reader(self, *args):
        self.manager.current = "song_detail"
