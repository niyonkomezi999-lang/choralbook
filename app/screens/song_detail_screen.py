from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDIconButton, MDRaisedButton
from kivymd.uix.toolbar import MDTopAppBar
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.app import App
from kivy.metrics import dp
from app.widgets.chorus_label import ChorusLabel
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER

class SongDetailScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self.build_ui()

    def build_ui(self):
        self.main_layout = BoxLayout(orientation="vertical")
        
        # Toolbar
        self.toolbar = MDTopAppBar(
            title="Détails du Chant",
            anchor_title="left",
            elevation=4,
            left_action_items=[["arrow-left", self.go_back]]
        )
        self.main_layout.add_widget(self.toolbar)
        
        # Content Layout
        self.content_layout = BoxLayout(orientation="vertical", spacing=dp(16), padding=dp(16))
        scroll = ScrollView(do_scroll_y=True)
        scroll.add_widget(self.content_layout)
        
        self.main_layout.add_widget(scroll)
        self.add_widget(self.main_layout)

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        if not app.current_song:
            self.go_back()
            return
            
        song = self.song_service.get_song(app.current_song.id)
        app.current_song = song
        
        # Update toolbar title
        num_str = f"{song.number:03d}" if isinstance(song.number, int) else str(song.number)
        self.toolbar.title = f"{num_str} - {song.title}"
        
        # Clear previous contents
        self.content_layout.clear_widgets()
        
        # Action Toolbar (Favorite, Edit, Delete, Fullscreen)
        action_bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(48), spacing=dp(10))
        
        # Favorite Button
        is_fav = self.song_service.is_favorite(app.current_user.id, song.id)
        fav_icon = "star" if is_fav else "star-outline"
        self.fav_btn = MDIconButton(
            icon=fav_icon,
            theme_text_color="Custom",
            text_color=(1, 0.75, 0, 1) if is_fav else (0.5, 0.5, 0.5, 1),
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
                theme_text_color="Error",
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

        # Version history button (RM081)
        history_btn = MDIconButton(
            icon="history",
            on_release=self.go_to_history
        )
        action_bar.add_widget(history_btn)
        self.content_layout.add_widget(action_bar)
        
        # Lyrics blocks
        for block in song.blocks:
            # Block type label
            block_header = ChorusLabel(
                block_type=block.type,
                text_content=f"{block.type.capitalize()}:",
                font_size_val=14,
                bold=True
            )
            self.content_layout.add_widget(block_header)
            
            # Block body lyrics
            block_body = ChorusLabel(
                block_type=block.type,
                text_content=block.content,
                font_size_val=18
            )
            self.content_layout.add_widget(block_body)

    def toggle_favorite(self, instance):
        app = App.get_running_app()
        song = app.current_song
        is_fav = self.song_service.is_favorite(app.current_user.id, song.id)
        if is_fav:
            self.song_service.remove_favorite(app.current_user.id, song.id)
            self.fav_btn.icon = "star-outline"
            self.fav_btn.text_color = (0.5, 0.5, 0.5, 1)
        else:
            self.song_service.add_favorite(app.current_user.id, song.id)
            self.fav_btn.icon = "star"
            self.fav_btn.text_color = (1, 0.75, 0, 1)

    def delete_song(self, instance):
        # Trigger logic deletion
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
