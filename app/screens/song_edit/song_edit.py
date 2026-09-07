"""
SongEditScreen — Logique métier et composants UI dynamiques
Design moderne v3 — Material Design 3 / Dark Velvet Premium
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/song_edit/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDIconButton, MDButtonText
from kivymd.uix.textfield import MDTextField
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.popup import Popup
from kivy.app import App
from kivy.metrics import dp
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.utils import get_color_from_hex
from app.services.song_service import SongService
from app.themes.theme_manager import ThemeManager


class LyricBlockEditCard(BoxLayout):
    """
    Carte individuelle pour un bloc de paroles (Couplet / Refrain).
    Chaque carte gère son propre type, sa hauteur dynamique sans aucun chevauchement,
    ses couleurs selon le thème actif, et un bouton de suppression élégant.
    """
    def __init__(self, block_type="Couplet", content="", on_delete=None, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("spacing", dp(10))
        kwargs.setdefault("padding", [dp(14), dp(12), dp(14), dp(12)])
        super().__init__(**kwargs)

        self.theme_mgr = ThemeManager()
        self.theme_mgr.bind(theme_style=self._on_theme_change)

        # En-tête de la carte : Bouton Type (Pilule Violette Arrondie) + Bouton Supprimer
        header = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(36), spacing=dp(8))

        raw_type = str(block_type).strip().lower()
        init_type = "Refrain" if raw_type in ("refrain", "chorus") else "Couplet"

        self.type_btn = Button(
            text=init_type,
            size_hint=(None, None),
            size=(dp(96), dp(32)),
            font_size="13sp",
            bold=True,
            background_normal="",
            background_color=(0, 0, 0, 0),
            pos_hint={"center_y": 0.5}
        )
        self.type_btn.bind(on_release=self.toggle_type)
        self.type_btn.bind(pos=self._update_type_btn_canvas, size=self._update_type_btn_canvas)
        header.add_widget(self.type_btn)

        header.add_widget(Widget())  # Spacer

        self.delete_btn = MDIconButton(
            icon="trash-can-outline",
            theme_icon_color="Custom",
            icon_color=(237/255, 69/255, 69/255, 0.85),
            size_hint=(None, None),
            size=(dp(34), dp(34)),
            font_size="18sp",
            pos_hint={"center_y": 0.5}
        )
        if on_delete:
            self.delete_btn.bind(on_release=on_delete)
        header.add_widget(self.delete_btn)

        self.add_widget(header)

        # Champ de texte multiligne pour le contenu des paroles
        clean_content = content or ""
        self.text_input = TextInput(
            text=clean_content,
            hint_text="Saisissez les paroles du bloc ici...",
            multiline=True,
            size_hint=(1, None),
            height=dp(90),
            font_size="15sp",
            padding=[dp(12), dp(10), dp(12), dp(10)],
            background_normal="",
            background_active=""
        )
        self.text_input.bind(minimum_height=self._update_input_height, text=self._update_input_height)
        self.add_widget(self.text_input)

        self.bind(pos=self._update_canvas, size=self._update_canvas)
        self.bind(minimum_height=self.setter("height"))
        self._update_colors()
        self._update_input_height()

    def _update_input_height(self, *args):
        target_h = max(dp(90), self.text_input.minimum_height)
        if self.text_input.height != target_h:
            self.text_input.height = target_h

    def toggle_type(self, *args):
        if self.type_btn.text == "Couplet":
            self.type_btn.text = "Refrain"
        else:
            self.type_btn.text = "Couplet"
        self._update_type_btn_style()

    def _on_theme_change(self, instance, value):
        self._update_colors()

    def _update_colors(self):
        style = self.theme_mgr.theme_style
        if style == "Light":
            self.bg_color = (1, 1, 1, 1)
            self.border_color = (0.89, 0.91, 0.94, 1)
            input_bg = (0.97, 0.98, 1, 1)
            input_fg = (15/255, 23/255, 42/255, 1)
            hint_fg = (148/255, 163/255, 184/255, 1)
        else:
            self.bg_color = (18/255, 20/255, 29/255, 1)
            self.border_color = (26/255, 29/255, 43/255, 1)
            input_bg = (12/255, 14/255, 20/255, 1)
            input_fg = (241/255, 245/255, 249/255, 1)
            hint_fg = (100/255, 116/255, 139/255, 1)

        self.text_input.background_color = input_bg
        self.text_input.foreground_color = input_fg
        self.text_input.hint_text_color = hint_fg
        self.text_input.cursor_color = (124/255, 77/255, 255/255, 1)
        self._update_type_btn_style()
        self._update_canvas()

    def _update_type_btn_style(self):
        is_couplet = (self.type_btn.text == "Couplet")
        if is_couplet:
            self.btn_bg = (124/255, 77/255, 255/255, 1)
            self.type_btn.color = (1, 1, 1, 1)
        else:
            chorus_hex = self.theme_mgr.get_chorus_color()
            chorus_color = get_color_from_hex(chorus_hex)
            self.btn_bg = (chorus_color[0], chorus_color[1], chorus_color[2], 0.25)
            self.type_btn.color = chorus_color
        self._update_type_btn_canvas()

    def _update_type_btn_canvas(self, *args):
        self.type_btn.canvas.before.clear()
        bg = getattr(self, "btn_bg", (124/255, 77/255, 255/255, 1))
        with self.type_btn.canvas.before:
            Color(rgba=bg)
            RoundedRectangle(pos=self.type_btn.pos, size=self.type_btn.size, radius=[dp(8)])

    def _update_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(rgba=getattr(self, "bg_color", (1, 1, 1, 1)))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
            Color(rgba=getattr(self, "border_color", (0.89, 0.91, 0.94, 1)))
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(12)), width=1)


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
        content = BoxLayout(orientation="vertical", spacing=dp(12), padding=dp(16))
        name_field = MDTextField(
            hint_text="Nom de la nouvelle catégorie",
            mode="outlined",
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

        btn_layout = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(40))
        create_btn = MDButton(style="filled", on_release=_create_category)
        create_btn.add_widget(MDButtonText(text="Créer"))
        cancel_btn = MDButton(style="text", on_release=lambda x: popup.dismiss())
        cancel_btn.add_widget(MDButtonText(text="Annuler"))
        btn_layout.add_widget(create_btn)
        btn_layout.add_widget(cancel_btn)
        content.add_widget(btn_layout)

        popup = Popup(
            title="Nouvelle catégorie",
            content=content,
            size_hint=(0.88, 0.35),
            auto_dismiss=False,
        )
        popup.open()

    def add_empty_block(self, *args):
        self.add_block_widget("Couplet", "")

    def add_block_widget(self, block_type, content, uuid_val=None):
        def _on_delete(instance):
            self.remove_block_layout(card)

        card = LyricBlockEditCard(block_type=block_type, content=content, on_delete=_on_delete)

        # Store block data reference (exact contract for save_song)
        self.block_layouts.append({
            "layout": card,
            "spinner": card.type_btn,
            "field": card.text_input,
            "uuid": uuid_val
        })
        blocks_container = self.ids.get("blocks_container")
        if blocks_container:
            blocks_container.add_widget(card)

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