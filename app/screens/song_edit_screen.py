from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDRaisedButton, MDIconButton, MDFillRoundFlatButton
from kivymd.uix.textfield import MDTextField
from kivymd.uix.toolbar import MDTopAppBar
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.app import App
from kivy.metrics import dp
from app.services.song_service import SongService
from app.core.constants import BLOCK_VERSE, BLOCK_CHORUS, BLOCK_BRIDGE, BLOCK_INTRO, ALL_BLOCKS

class SongEditScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.block_layouts = []
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")
        
        # Toolbar
        self.toolbar = MDTopAppBar(
            title="Ajouter un chant",
            elevation=4,
            left_action_items=[["arrow-left", self.go_back]]
        )
        main_layout.add_widget(self.toolbar)
        
        scroll = ScrollView(do_scroll_y=True)
        self.content_layout = BoxLayout(orientation="vertical", spacing=dp(16), padding=dp(16), size_hint_y=None)
        self.content_layout.bind(minimum_height=self.content_layout.setter('height'))
        
        # Song Title field
        self.title_field = MDTextField(
            hint_text="Titre du chant",
            mode="outlined",
            size_hint_y=None,
            height=dp(56)
        )
        self.content_layout.add_widget(self.title_field)
        
        # Category Spinner (Simple category selection)
        self.category_spinner = Spinner(
            text='Choisir Catégorie',
            values=('Messe', 'Noël', 'Mariage', 'Louange', 'Général'),
            size_hint=(1, None),
            height=dp(48)
        )
        self.content_layout.add_widget(self.category_spinner)
        
        # Container for dynamic lyric blocks
        self.blocks_container = BoxLayout(orientation="vertical", spacing=dp(12), size_hint_y=None)
        self.blocks_container.bind(minimum_height=self.blocks_container.setter('height'))
        self.content_layout.add_widget(self.blocks_container)
        
        # Buttons to Add Block
        buttons_layout = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(48))
        add_block_btn = MDFillRoundFlatButton(
            text="+ Ajouter un Bloc",
            on_release=self.add_empty_block
        )
        save_btn = MDRaisedButton(
            text="Enregistrer",
            on_release=self.save_song
        )
        buttons_layout.add_widget(add_block_btn)
        buttons_layout.add_widget(save_btn)
        self.content_layout.add_widget(buttons_layout)
        
        scroll.add_widget(self.content_layout)
        main_layout.add_widget(scroll)
        self.add_widget(main_layout)

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        # Populate categories spinner
        categories = self.song_service.list_categories(app.current_choir.id)
        cat_names = [c["name"] for c in categories]
        if not cat_names:
            cat_names = ['Général']
        self.category_spinner.values = tuple(cat_names)
        
        # Clear old blocks
        self.blocks_container.clear_widgets()
        self.block_layouts = []
        
        if app.current_song:
            self.toolbar.title = "Modifier le chant"
            self.title_field.text = app.current_song.title
            
            # Resolve category name
            cat_name = "Général"
            if app.current_song.category_id:
                for c in categories:
                    if c["id"] == app.current_song.category_id:
                        cat_name = c["name"]
                        break
            self.category_spinner.text = cat_name
            
            # Add existing blocks
            for block in app.current_song.blocks:
                self.add_block_widget(block.type, block.content, block.uuid)
        else:
            self.toolbar.title = "Ajouter un chant"
            self.title_field.text = ""
            self.category_spinner.text = cat_names[0] if cat_names else "Général"
            # Add one initial empty block
            self.add_empty_block()

    def add_empty_block(self, *args):
        self.add_block_widget(BLOCK_VERSE, "")

    def add_block_widget(self, block_type, content, uuid_val=None):
        block_layout = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(100))
        
        # Spinner for block type selection
        spinner = Spinner(
            text=block_type,
            values=(BLOCK_INTRO, BLOCK_VERSE, BLOCK_CHORUS, BLOCK_BRIDGE),
            size_hint=(None, None),
            width=dp(100),
            height=dp(44)
        )
        
        # Multiline text field for lyrics content
        field = MDTextField(
            text=content,
            hint_text="Paroles...",
            multiline=True,
            size_hint=(1, None),
            height=dp(80)
        )
        
        # Delete block button
        delete_btn = MDIconButton(
            icon="close",
            on_release=lambda x: self.remove_block_layout(block_layout)
        )
        
        block_layout.add_widget(spinner)
        block_layout.add_widget(field)
        block_layout.add_widget(delete_btn)
        
        # Store block data reference
        self.block_layouts.append({
            "layout": block_layout,
            "spinner": spinner,
            "field": field,
            "uuid": uuid_val
        })
        self.blocks_container.add_widget(block_layout)

    def remove_block_layout(self, layout_obj):
        self.blocks_container.remove_widget(layout_obj)
        self.block_layouts = [b for b in self.block_layouts if b["layout"] != layout_obj]

    def save_song(self, instance):
        app = App.get_running_app()
        title = self.title_field.text.strip()
        cat_name = self.category_spinner.text
        
        # Resolve category ID
        category_id = None
        categories = self.song_service.list_categories(app.current_choir.id)
        for c in categories:
            if c["name"] == cat_name:
                category_id = c["id"]
                break
        if category_id is None and cat_name != "Choisir Catégorie":
            # Auto-create category if doesn't exist
            category_id = self.song_service.create_category(app.current_choir.id, cat_name, app.current_user.id)

        # Assemble blocks data
        blocks_data = []
        for b_item in self.block_layouts:
            b_type = b_item["spinner"].text
            b_content = b_item["field"].text.strip()
            b_uuid = b_item["uuid"]
            
            if b_content:
                blocks_data.append({
                    "uuid": b_uuid,
                    "type": b_type,
                    "content": b_content
                })
                
        if app.current_song:
            # Edit mode
            self.song_service.update_song(app.current_song.id, title, blocks_data, category_id, app.current_user.id)
            app.open_screen("song_detail")
        else:
            # Create mode
            self.song_service.create_song(app.current_choir.id, title, blocks_data, category_id, app.current_user.id)
            app.goto_tab("home")

    def go_back(self, *args):
        app = App.get_running_app()
        if app.current_song:
            app.open_screen("song_detail")
        else:
            app.goto_tab("home")
