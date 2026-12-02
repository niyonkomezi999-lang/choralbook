"""
SongEditScreen — Logique métier et composants UI dynamiques
Design moderne v3 — Material Design 3 / Dark Velvet Premium
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/song_edit/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDIconButton, MDButtonText
from kivymd.uix.textfield import MDTextField
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.uix.modalview import ModalView
from kivy.app import App
from kivy.metrics import dp
from kivy.graphics import Color, RoundedRectangle, Line, Rectangle, Ellipse
from kivy.utils import get_color_from_hex
from kivy.factory import Factory
from app.services.song_service import SongService
from app.themes.theme_manager import ThemeManager
from app.widgets.song_card import _get_dot_color


class CategorySpinnerOption(SpinnerOption):
    """
    Option de menu déroulant pour le sélecteur de catégorie.
    Présentée sous forme de petits blocs / cartes individuelles successives,
    avec couleur de dot et style Dual Theme (Clair & Dark Velvet).
    """
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.font_size = "14sp"
        self.bold = True
        self.height = dp(48)
        self.size_hint_y = None
        self.halign = "left"
        self.valign = "center"
        self.padding = [dp(34), 0, dp(14), 0]

        self.bind(pos=self._redraw, size=self._redraw, text=self._redraw, state=self._redraw)
        ThemeManager().bind(theme_style=self._on_theme_change)
        self._update_theme()

    def _on_theme_change(self, instance, value):
        self._update_theme()

    def _update_theme(self):
        style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (style == "Dark")

        if self.state == "down":
            self.card_bg = (30/255, 25/255, 52/255, 1) if is_dark else (240/255, 235/255, 255/255, 1)
            self.border_color = (124/255, 77/255, 255/255, 1)
            self.color = (139/255, 92/255, 246/255, 1) if is_dark else (124/255, 77/255, 255/255, 1)
        else:
            self.card_bg = (24/255, 26/255, 37/255, 1) if is_dark else (241/255, 245/255, 249/255, 1)
            self.border_color = (37/255, 42/255, 58/255, 0.6) if is_dark else (226/255, 232/255, 240/255, 1)
            self.color = (244/255, 244/255, 245/255, 1) if is_dark else (15/255, 23/255, 42/255, 1)

        self.background_color = (0, 0, 0, 0)
        self._redraw()

    def _redraw(self, *args):
        self.canvas.before.clear()
        dot_color = _get_dot_color(self.text)

        # Keep category cards compact while retaining a small gap between them.
        block_x = self.x
        block_y = self.y + dp(1)
        block_w = self.width
        block_h = self.height - dp(2)

        with self.canvas.before:
            # Fond du petit bloc arrondi
            Color(*getattr(self, "card_bg", (1, 1, 1, 1)))
            RoundedRectangle(pos=(block_x, block_y), size=(block_w, block_h), radius=[dp(6)])

            # Bordure fine 1dp du bloc
            Color(*getattr(self, "border_color", (0.89, 0.91, 0.94, 1)))
            Line(rounded_rectangle=(block_x + 0.5, block_y + 0.5, block_w - 1, block_h - 1, dp(6)), width=1)

            # Dot colorée de la catégorie à gauche
            Color(*dot_color)
            Ellipse(pos=(block_x + dp(14), self.center_y - dp(3)), size=(dp(6), dp(6)))


Factory.register('CategorySpinnerOption', cls=CategorySpinnerOption)


class AddCategoryModal(ModalView):
    """
    Boîte de dialogue modale élégante pour ajouter une nouvelle catégorie.
    Design Dual Theme (Clair & Dark Velvet) conforme au système ChoralBook v3.
    """
    def __init__(self, on_create=None, **kwargs):
        kwargs.setdefault("size_hint", (0.88, None))
        kwargs.setdefault("auto_dismiss", True)
        kwargs.setdefault("background", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("overlay_color", (0, 0, 0, 0.55))
        super().__init__(**kwargs)
        self.on_create_callback = on_create
        self.height = dp(210)

        app = App.get_running_app()
        if app and hasattr(app, "theme_cls"):
            style = app.theme_cls.theme_style
        else:
            style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (style == "Dark")

        bg_color = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        border_color = (37/255, 42/255, 58/255, 0.8) if is_dark else (226/255, 232/255, 240/255, 1)
        title_color = (244/255, 244/255, 245/255, 1) if is_dark else (15/255, 23/255, 42/255, 1)
        input_bg = (13/255, 14/255, 21/255, 1) if is_dark else (241/255, 245/255, 249/255, 1)
        input_fg = (244/255, 244/255, 245/255, 1) if is_dark else (15/255, 23/255, 42/255, 1)
        hint_fg = (138/255, 147/255, 168/255, 1) if is_dark else (100/255, 116/255, 139/255, 1)

        main_layout = BoxLayout(orientation="vertical", spacing=dp(14), padding=dp(20))

        with main_layout.canvas.before:
            Color(*bg_color)
            self._rect = RoundedRectangle(pos=main_layout.pos, size=main_layout.size, radius=[dp(18)])
            Color(*border_color)
            self._border = Line(rounded_rectangle=(main_layout.x + 0.5, main_layout.y + 0.5, main_layout.width - 1, main_layout.height - 1, dp(18)), width=1)

        main_layout.bind(pos=self._update_rect, size=self._update_rect)

        # En-tête (Titre + Icône)
        title_hex = "#F4F4F5" if is_dark else "#0F172A"
        header = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(32))

        icon = MDIconButton(
            icon="folder-plus-outline",
            theme_icon_color="Custom",
            icon_color=(124/255, 77/255, 255/255, 1),
            size_hint=(None, None),
            size=(dp(32), dp(32)),
            font_size="22sp",
            pos_hint={"center_y": .5}
        )

        lbl_title = Label(
            text=f"[color={title_hex}][b]Nouvelle catégorie[/b][/color]",
            markup=True,
            font_size="17sp",
            halign="left",
            valign="center",
            pos_hint={"center_y": .5}
        )
        lbl_title.bind(size=lbl_title.setter("text_size"))

        header.add_widget(icon)
        header.add_widget(lbl_title)
        main_layout.add_widget(header)

        # Champ de saisie pour le nom de la catégorie
        self.name_input = TextInput(
            hint_text="Nom de la catégorie (ex: Psaume, Communion...)",
            multiline=False,
            size_hint_y=None,
            height=dp(44),
            font_size="14sp",
            padding=[dp(14), dp(10), dp(14), dp(10)],
            background_normal="",
            background_active="",
            background_color=input_bg,
            foreground_color=input_fg,
            hint_text_color=hint_fg,
            cursor_color=(124/255, 77/255, 255/255, 1)
        )
        main_layout.add_widget(self.name_input)

        # Boutons d'action
        btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(42))

        cancel_btn = MDButton(
            style="outlined",
            size_hint=(0.4, 1),
            on_release=lambda x: self.dismiss(),
            theme_bg_color="Custom",
            md_bg_color=(0, 0, 0, 0),
            radius=[dp(12)]
        )
        cancel_btn.add_widget(MDButtonText(
            text="Annuler",
            font_size="13sp",
            bold=True,
            theme_text_color="Custom",
            text_color=(138/255, 147/255, 168/255, 1) if is_dark else (100/255, 116/255, 139/255, 1)
        ))

        create_btn = MDButton(
            style="filled",
            size_hint=(0.6, 1),
            on_release=self._submit,
            theme_bg_color="Custom",
            md_bg_color=(124/255, 77/255, 255/255, 1),
            radius=[dp(12)]
        )
        create_btn.add_widget(MDButtonText(
            text="Créer la catégorie",
            font_size="13sp",
            bold=True,
            theme_text_color="Custom",
            text_color=(1, 1, 1, 1)
        ))

        btn_box.add_widget(cancel_btn)
        btn_box.add_widget(create_btn)
        main_layout.add_widget(btn_box)

        self.add_widget(main_layout)

    def _submit(self, *args):
        text = self.name_input.text.strip()
        if text and self.on_create_callback:
            self.on_create_callback(text)
        self.dismiss()

    def _update_rect(self, instance, *args):
        self._rect.pos = instance.pos
        self._rect.size = instance.size
        self._border.rounded_rectangle = (instance.x + 0.5, instance.y + 0.5, instance.width - 1, instance.height - 1, dp(18))


class LyricBlockEditCard(BoxLayout):
    """
    Carte individuelle pour un bloc de paroles (Couplet / Refrain).
    Chaque carte gère son propre type, sa hauteur dynamique sans aucun chevauchement,
    ses couleurs selon le thème actif, et un bouton de suppression élégant.
    """
    def __init__(self, block_type="Couplet", content="", on_delete=None, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("spacing", dp(12))
        kwargs.setdefault("padding", [dp(16), dp(14), dp(16), dp(14)])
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
            icon_color=(237/255, 69/255, 69/255, 0.75),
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
            height=dp(96),
            font_size="15sp",
            padding=[dp(14), dp(12), dp(14), dp(12)],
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
        target_h = max(dp(96), self.text_input.minimum_height)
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
            self.border_color = (226/255, 232/255, 240/255, 1)
            input_bg = (241/255, 245/255, 249/255, 1)
            input_fg = (15/255, 23/255, 42/255, 1)
            hint_fg = (148/255, 163/255, 184/255, 1)
        else:
            self.bg_color = (18/255, 20/255, 29/255, 1)
            self.border_color = (37/255, 42/255, 58/255, 0.6)
            input_bg = (13/255, 14/255, 21/255, 1)
            input_fg = (244/255, 244/255, 245/255, 1)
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
            self.btn_bg = (chorus_color[0], chorus_color[1], chorus_color[2], 0.22)
            self.type_btn.color = chorus_color
        self._update_type_btn_canvas()

    def _update_type_btn_canvas(self, *args):
        self.type_btn.canvas.before.clear()
        bg = getattr(self, "btn_bg", (124/255, 77/255, 255/255, 1))
        with self.type_btn.canvas.before:
            Color(rgba=bg)
            RoundedRectangle(pos=self.type_btn.pos, size=self.type_btn.size, radius=[dp(10)])

    def _update_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(rgba=getattr(self, "bg_color", (1, 1, 1, 1)))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            Color(rgba=getattr(self, "border_color", (226/255, 232/255, 240/255, 1)))
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(14)), width=1)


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

        categories = self.song_service.list_all_categories(app.current_choir.id)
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

            # Resolve category name.
            # Si la catégorie du chant n'existe plus dans cette chorale (référence orpheline),
            # on bascule sur la première catégorie disponible plutôt que sur "Général" —
            # "Général" n'étant pas dans la liste des valeurs du spinner, cela évitait de
            # créer silencieusement une catégorie fantôme lors de la sauvegarde.
            cat_name = cat_names[0] if cat_names else ""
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
        def _on_create(cat_name):
            app = App.get_running_app()
            self.song_service.create_category(app.current_choir.id, cat_name, app.current_user.id)
            categories = self.song_service.list_all_categories(app.current_choir.id)
            cat_names = [c["name"] for c in categories]
            category_spinner = self.ids.get("category_spinner")
            if category_spinner:
                category_spinner.values = tuple(cat_names)
                category_spinner.text = cat_name

        modal = AddCategoryModal(on_create=_on_create)
        modal.open()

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
        categories = self.song_service.list_all_categories(app.current_choir.id)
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
            app.current_song = self.song_service.get_song(app.current_song.id)
            if hasattr(app, "go_back") and hasattr(app, "navigation_stack") and app.navigation_stack:
                app.go_back()
            else:
                app.open_screen("song_detail")
        else:
            # Create mode
            self.song_service.create_song(app.current_choir.id, title, blocks_data, category_id, app.current_user.id)
            app.goto_tab("home")

    def go_back(self, *args):
        app = App.get_running_app()
        if hasattr(app, "go_back") and hasattr(app, "navigation_stack") and app.navigation_stack:
            app.go_back()
        elif app.current_song:
            app.open_screen("song_detail")
        else:
            app.goto_tab("home")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "song_edit.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)