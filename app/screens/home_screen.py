from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDFloatingActionButton
from kivymd.uix.textfield import MDTextField
from kivymd.uix.chip import MDChip
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.app import App
from kivy.metrics import dp
from app.widgets.song_card import SongCard
from app.services.song_service import SongService

class HomeScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.current_category_id = None
        self.build_ui()

    def build_ui(self):
        # Base container
        main_layout = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(12))
        
        # Search Bar
        self.search_field = MDTextField(
            hint_text="Rechercher un chant (numéro ou titre)...",
            mode="round",
            icon_left="magnify",
            size_hint_y=None,
            height=dp(48)
        )
        self.search_field.bind(text=self.on_search)
        main_layout.add_widget(self.search_field)
        
        # Category Filter Bar (Scrollable horizontally)
        self.category_bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(8))
        category_scroll = ScrollView(size_hint_y=None, height=dp(40), do_scroll_x=True, do_scroll_y=False)
        category_scroll.add_widget(self.category_bar)
        main_layout.add_widget(category_scroll)
        
        # Songs List (Scrollable vertically)
        self.songs_layout = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        self.songs_layout.bind(minimum_height=self.songs_layout.setter('height'))
        
        songs_scroll = ScrollView(do_scroll_y=True)
        songs_scroll.add_widget(self.songs_layout)
        main_layout.add_widget(songs_scroll)
        
        # Floating Action Button to Add Song
        fab = MDFloatingActionButton(
            icon="plus",
            pos_hint={"right": 0.95, "bottom": 0.05},
            elevation=4,
            on_release=self.go_to_add_song
        )
        
        # We wrap layouts
        self.add_widget(main_layout)
        self.add_widget(fab)

    def on_pre_enter(self, *args):
        # Refresh categories and songs list on entering screen
        self.refresh_categories()
        self.refresh_songs()

    def refresh_categories(self):
        self.category_bar.clear_widgets()
        app = App.get_running_app()
        if not app.current_choir:
            return
            
        # Add "Toutes" (All) chip
        all_chip = MDChip(
            text="Toutes",
            icon="",
            on_release=lambda x: self.select_category(None)
        )
        self.category_bar.add_widget(all_chip)
        
        categories = self.song_service.list_categories(app.current_choir.id)
        for cat in categories:
            cat_id = cat["id"]
            chip = MDChip(
                text=cat["name"],
                icon="",
                on_release=lambda x, cid=cat_id: self.select_category(cid)
            )
            self.category_bar.add_widget(chip)

    def select_category(self, category_id):
        self.current_category_id = category_id
        self.refresh_songs()

    def refresh_songs(self, search_text=""):
        self.songs_layout.clear_widgets()
        app = App.get_running_app()
        if not app.current_choir:
            return
            
        songs = self.song_service.search_songs(
            app.current_choir.id, 
            search_text, 
            self.current_category_id
        )
        
        # Resolve category names for rendering
        categories = {c["id"]: c["name"] for c in self.song_service.list_categories(app.current_choir.id)}
        for s in songs:
            if s.category_id in categories:
                s.category_name = categories[s.category_id]
            else:
                s.category_name = ""
                
            card = SongCard(song=s, on_click=self.go_to_song_detail)
            self.songs_layout.add_widget(card)

    def on_search(self, instance, text):
        self.refresh_songs(text)

    def go_to_song_detail(self, song):
        app = App.get_running_app()
        app.current_song = song
        app.open_screen("song_detail")

    def go_to_add_song(self, instance):
        app = App.get_running_app()
        app.current_song = None  # indicates new song creation
        app.open_screen("song_edit")
