"""
SongEditScreen — Logique métier uniquement
Design séparé dans song_edit.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/song_edit/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDIconButton, MDButtonText
from kivymd.uix.textfield import MDTextField
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.spinner import Spinner
from kivy.uix.popup import Popup
from kivy.app import App
from kivy.metrics import dp
from app.services.song_service import SongService
from app.core.constants import BLOCK_VERSE, BLOCK_CHORUS, BLOCK_BRIDGE, BLOCK_INTRO, ALL_BLOCKS


class SongEditScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.block_layouts = []

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        category_spinner = self.ids.get("category_spinner")
        blocks_container = self.ids.get("blocks_container")
        title_field = self.ids.get("title_field")
        toolbar_title = self.ids.get("toolbar_title")
        if not category_spinner or not blocks_container:
            return

        categories = self.song_service.list_categories(app.current_choir.id)
        cat_names = [c["name"] for c in categories]
        if not cat_names:
            cat_names = ['Général']
        category_spinner.values = tuple(cat_names)

        # Clear old blocks
        blocks_container.clear_widgets()
        self.block_layouts = []

        if app.current_song:
            if toolbar_title:
                toolbar_title.text = "Modifier le chant"
            if title_field:
                title_field.text = app.current_song.title

            # Resolve category name
            cat_name = "Général"
            if app.current_song.category_id:
                for c in categories:
                    if c["id"] == app.current_song.category_id:
                        cat_name = c["name"]
                        break
            category_spinner.text = cat_name

            # Add existing blocks
            for block in app.current_song.blocks:
                self.add_block_widget(block.type, block.content, block.uuid)
        else:
            if toolbar_title:
                toolbar_title.text = "Ajouter un chant"
            if title_field:
                title_field.text = ""
            category_spinner.text = cat_names[0] if cat_names else "Général"
            self.add_empty_block()

    def show_add_category_dialog(self, *args):
        content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12))
        name_field = MDTextField(
            hint_text="Nom de la nouvelle catégorie",
            mode="filled",
            size_hint_y=None,
            height=dp(48),
        )
        content.add_widget(name_field)

        def _create_category(instance):
            name = name_field.text.strip()
            if not name:
                return
            app = App.get_running_app()
            self.song_service.create_category(app.current_choir.id, name, app.current_user.id)
            categories = self.song_service.list_categories(app.current_choir.id)
            cat_names = [c["name"] for c in categories]
            category_spinner = self.ids.get("category_spinner")
            if category_spinner:
                category_spinner.values = tuple(cat_names)
                category_spinner.text = name
            popup.dismiss()

        btn_layout = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(40))
        create_btn = MDButton(style="elevated", on_release=_create_category)
        create_btn.add_widget(MDButtonText(text="Créer"))
        cancel_btn = MDButton(style="text", on_release=lambda x: popup.dismiss())
        cancel_btn.add_widget(MDButtonText(text="Annuler"))
        btn_layout.add_widget(create_btn)
        btn_layout.add_widget(cancel_btn)
        content.add_widget(btn_layout)

        popup = Popup(
            title="Nouvelle catégorie",
            content=content,
            size_hint=(0.85, 0.35),
            auto_dismiss=False,
        )
        popup.open()

    def add_empty_block(self, *args):
        self.add_block_widget("Couplet", "")

    def add_block_widget(self, block_type, content, uuid_val=None):
        raw_type = str(block_type).strip().lower()
        display_type = "Refrain" if raw_type in ("refrain", "chorus") else "Couplet"

        block_layout = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(100))

        # Spinner for block type selection (uniquement Couplet et Refrain)
        spinner = Spinner(
            text=display_type,
            values=("Couplet", "Refrain"),
            size_hint=(None, None),
            width=dp(110),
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
            theme_icon_color="Custom",
            icon_color=(0.9, 0.2, 0.2, 1),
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
        blocks_container = self.ids.get("blocks_container")
        if blocks_container:
            blocks_container.add_widget(block_layout)

    def remove_block_layout(self, layout_obj):
        blocks_container = self.ids.get("blocks_container")
        if blocks_container:
            blocks_container.remove_widget(layout_obj)
        self.block_layouts = [b for b in self.block_layouts if b["layout"] != layout_obj]

    def save_song(self, instance=None):
        app = App.get_running_app()
        title_field = self.ids.get("title_field")
        category_spinner = self.ids.get("category_spinner")
        if not title_field or not category_spinner:
            return
        title = title_field.text.strip()
        cat_name = category_spinner.text

        if not title:
            return

        # Resolve category ID
        category_id = None
        categories = self.song_service.list_categories(app.current_choir.id)
        for c in categories:
            if c["name"] == cat_name:
                category_id = c["id"]
                break
        if category_id is None and cat_name not in ("Choisir Catégorie", ""):
            category_id = self.song_service.create_category(app.current_choir.id, cat_name, app.current_user.id)

        # Assemble blocks data (type strictly 'couplet' or 'refrain')
        blocks_data = []
        for b_item in self.block_layouts:
            ui_type = b_item["spinner"].text.strip().lower()
            b_type = "refrain" if ui_type == "refrain" else "couplet"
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


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "song_edit.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)