"""
HomeScreen — Logique métier uniquement
Design séparé dans home.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/home/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText, MDIconButton
from kivymd.uix.textfield import MDTextField
from kivymd.uix.label import MDLabel
from kivymd.uix.dialog import (
    MDDialog,
    MDDialogButtonContainer,
    MDDialogContentContainer,
    MDDialogHeadlineText,
    MDDialogSupportingText,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.app import App
from kivy.metrics import dp
from kivy.clock import Clock
from kivy.properties import StringProperty, BooleanProperty, ListProperty, NumericProperty
from app.core.song_search import SongSearchIndex
from app.widgets.song_card import SongCard, _get_dot_color
from app.services.song_service import SongService
from app.services.choir_service import ChoirService


# ── Widgets (définitions minimales, design dans home.kv) ─────────────────────

class GradientBackground(Widget):
    """Fond dégradé — design dans home.kv"""
    pass


class MDFabButton(MDIconButton):
    """Bouton flottant d'ajout (+), carré 56x56 avec coins arrondis 16dp — design ChoralBook #7C3AED"""
    pass


class CategoryChip(BoxLayout):
    """Pilule de filtre catégorie — design dans home.kv"""
    text = StringProperty("")
    is_active = BooleanProperty(False)

    def __init__(self, text="", is_active=False, on_select=None, **kwargs):
        self.text = text
        self.is_active = is_active
        self._on_select = on_select
        self._pressed = False
        self._press_pos = (0, 0)
        super().__init__(**kwargs)

    def on_touch_down(self, touch):
        # Ne consomme PAS le toucher ici pour permettre à la ScrollView
        # de capter le geste de glissement horizontal. On mémorise simplement
        # la position du press pour détecter un vrai "tap" à la relâche.
        if self.collide_point(*touch.pos):
            self._pressed = True
            self._press_pos = touch.pos
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        # Si le toucher était un simple tap (peu de mouvement), on déclenche
        # la sélection. Sinon (glissement horizontal), on laisse défiler.
        if self._pressed and self.collide_point(*touch.pos):
            self._pressed = False
            dx = abs(touch.pos[0] - self._press_pos[0])
            dy = abs(touch.pos[1] - self._press_pos[1])
            if dx + dy < dp(10):
                if self._on_select:
                    self._on_select()
        return super().on_touch_up(touch)


class GlassChoirHeader(BoxLayout):
    """Header chorale glassmorphique — design dans home.kv"""
    def __init__(self, on_tap=None, **kwargs):
        self._on_tap = on_tap
        super().__init__(**kwargs)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            if self._on_tap:
                self._on_tap()
            return True
        return super().on_touch_down(touch)

    def pulse_dot(self, *args):
        """Animation du dot de statut"""
        dot = self.ids.get("status_dot")
        if dot:
            from kivy.animation import Animation
            anim = Animation(opacity=0.3, duration=0.9) + Animation(opacity=1.0, duration=0.9)
            anim.repeat = True
            anim.start(dot)


class GlassSearchBar(BoxLayout):
    """Barre de recherche glassmorphique premium 10/10 — Design System ChoralBook"""
    is_focused = BooleanProperty(False)
    border_color = ListProperty([0.886, 0.910, 0.941, 1.0])  # #E2E8F0 (Normal)
    shadow_alpha = NumericProperty(0.035)                    # Ombre extrêmement douce Apple (Normal)
    text = StringProperty("")

    def __init__(self, on_text=None, **kwargs):
        self._on_text = on_text
        super().__init__(**kwargs)

    def on_kv_post(self, base_widget):
        """Appelé après que le KV a été chargé"""
        super().on_kv_post(base_widget)
        field = self.ids.get("search_field")
        if field:
            field.bind(text=self._on_field_text_change)
            field.bind(focus=self._on_focus_change)
            if self._on_text:
                field.bind(text=self._on_text)
        app = App.get_running_app()
        if app and hasattr(app, "theme_cls"):
            app.theme_cls.bind(theme_style=self.update_theme_colors)
        self.update_theme_colors()

    def update_theme_colors(self, *args):
        """
        Appelée lors du changement de thème.
        Annule TOUTES les animations en cours (focus/unfocus) avant d'appliquer
        la couleur neutre non-focalisée du thème courant. Cela évite que l'animation
        de focus (couleur violette) ne s'exécute APRÈS le changement de thème
        et n'écrase la couleur neutre qu'on vient d'appliquer.
        """
        from kivy.animation import Animation
        from kivy.utils import get_color_from_hex as C
        # Annuler toutes les animations en cours sur ces propriétés
        Animation.cancel_all(self, 'border_color', 'shadow_alpha')
        app = App.get_running_app()
        is_dark = app and hasattr(app, "theme_cls") and app.theme_cls.theme_style == "Dark"
        if is_dark:
            self.border_color = C('#252938')   # Couleur neutre sombre — non-focalisée
            self.shadow_alpha = 0.0
        else:
            self.border_color = [0.886, 0.910, 0.941, 1.0]   # Couleur neutre clair — non-focalisée
            self.shadow_alpha = 0.035

    def _on_field_text_change(self, instance, value):
        self.text = value
        if self._on_text:
            self._on_text(instance, value)

    def _on_focus_change(self, instance, value):
        from kivy.animation import Animation
        from kivy.app import App
        from kivy.utils import get_color_from_hex as C
        self.is_focused = value
        app = App.get_running_app()
        is_dark = app and hasattr(app, "theme_cls") and app.theme_cls.theme_style == "Dark"
        if is_dark:
            target_border = C('#7C3AED') if value else C('#252938')
            target_shadow = 0.0
        else:
            target_border = [124/255.0, 77/255.0, 255/255.0, 1.0] if value else [0.886, 0.910, 0.941, 1.0]
            target_shadow = 0.065 if value else 0.035
        anim = Animation(border_color=target_border, shadow_alpha=target_shadow, duration=0.18, transition="out_quad")
        anim.start(self)


# ── Écran principal ─────────────────────────────────────────────────────────

class HomeScreen(MDScreen):

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self.current_category_id = None
        self._choir_dialog = None
        self._last_choir_id = None  # Suivi de la chorale active pour détecter un changement
        self._category_chips = {}
        self._search_index = SongSearchIndex(dot_color_fn=_get_dot_color)

    def on_kv_post(self, base_widget):
        """Appelé après que le KV a été entièrement chargé"""
        super().on_kv_post(base_widget)
        # Connecter la barre de recherche
        search_bar = self.ids.get("search_bar")
        if search_bar:
            search_bar._on_text = self._on_search_text

    def _get_search_text(self):
        search_bar = self.ids.get("search_bar")
        if search_bar:
            field = search_bar.ids.get("search_field")
            if field:
                return field.text
        return ""

    def _on_search_text(self, instance, text):
        """Filtrage instantané en mémoire à chaque frappe clavier."""
        self._apply_live_filter(text, preserve_scroll=False)

    def _set_choir_ui_state(self, has_choir):
        """Affiche/masque les éléments selon la présence d'une chorale"""
        for name in ["search_bar", "category_scroll", "fab", "songs_rv", "songs_layout"]:
            widget = self.ids.get(name)
            if widget:
                widget.opacity = 1 if has_choir else 0
                widget.disabled = not has_choir if hasattr(widget, "disabled") else False

        no_choir = self.ids.get("no_choir_label")
        if no_choir:
            no_choir.opacity = 0 if has_choir else 1
            no_choir.height = 0 if has_choir else dp(60)
            if not has_choir:
                no_choir.text = self._get_no_choir_message()

    def _get_no_choir_message(self):
        app = App.get_running_app()
        choirs = (
            self.choir_service.list_user_choirs(app.current_user.id)
            if app.current_user else []
        )
        if choirs:
            return (
                "Aucune chorale active.\n"
                "Sélectionnez une chorale pour continuer."
            )
        return (
            "Aucune chorale n'existe encore.\n"
            "Créez votre première chorale pour commencer."
        )

    def on_pre_enter(self, *args):
        from app.core.choir_manager import CurrentChoirManager
        CurrentChoirManager().bind(on_choir_changed=self._on_choir_changed)
        app = App.get_running_app()
        if not app.current_choir:
            self._set_choir_ui_state(False)
            self.show_welcome_dialog()
            return
        # Si la chorale a changé depuis la dernière fois (ex. : changement depuis l'onglet Chorales)
        new_choir_id = app.current_choir.id if app.current_choir else None
        if new_choir_id != self._last_choir_id:
            self.current_category_id = None
            self._last_choir_id = new_choir_id
        self._set_choir_ui_state(True)
        self.update_choir_selector()
        self.refresh_categories()
        self.refresh_songs(self._get_search_text())
        header = self.ids.get("choir_header")
        if header:
            Clock.schedule_once(header.pulse_dot, 0.4)

    def on_leave(self, *args):
        from app.core.choir_manager import CurrentChoirManager
        CurrentChoirManager().unbind(on_choir_changed=self._on_choir_changed)

    def _on_choir_changed(self, manager, choir):
        """Callback déclenché dès que la chorale active change — remet le filtre à 'Toutes'."""
        self.current_category_id = None
        new_choir_id = choir.id if choir else None
        self._last_choir_id = new_choir_id

    def update_choir_selector(self):
        app = App.get_running_app()
        name = app.current_choir.name if app.current_choir else "Aucune chorale"
        header = self.ids.get("choir_header")
        if header:
            lbl = header.ids.get("choir_name_lbl")
            if lbl:
                lbl.text = name

    # ── Dialogues ────────────────────────────────────────────────────────────

    def show_choir_switch_dialog(self, *args):
        app = App.get_running_app()
        if not app.current_choir:
            self.show_welcome_dialog()
            return

        dialog_content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12))
        dialog_content.add_widget(MDLabel(
            text=f"Chorale active : {app.current_choir.name}",
            font_style="Title", bold=True, theme_text_color="Primary"))

        choirs = self.choir_service.list_user_choirs(app.current_user.id)
        for choir in choirs:
            is_active = choir.id == app.current_choir.id
            btn = MDButton(
                disabled=is_active,
                on_release=lambda x, c=choir: self.switch_choir(c),
                size_hint_y=None, height=dp(36))
            btn.add_widget(MDButtonText(text=f"{'✓ ' if is_active else ''}{choir.name}"))
            dialog_content.add_widget(btn)

        create_btn = MDButton(on_release=lambda x: self.show_create_choir_dialog())
        create_btn.add_widget(MDButtonText(text="Créer une chorale"))
        dialog_content.add_widget(create_btn)

        manage_btn = MDButton(on_release=lambda x: self.show_manage_choirs_dialog())
        manage_btn.add_widget(MDButtonText(text="Gérer les chorales"))
        dialog_content.add_widget(manage_btn)

        close_btn = MDButton(on_release=lambda x: self._choir_dialog.dismiss())
        close_btn.add_widget(MDButtonText(text="Fermer"))
        dialog_content.add_widget(close_btn)

        self._choir_dialog = MDDialog(
            MDDialogHeadlineText(text="Chorales"),
            MDDialogContentContainer(dialog_content),
            size_hint=(0.85, 0.8))
        self._choir_dialog.open()

    def show_create_choir_dialog(self):
        if self._choir_dialog:
            self._choir_dialog.dismiss()

        dialog_content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12))
        name_field = MDTextField(
            hint_text="Nom de la nouvelle chorale",
            mode="filled", size_hint_y=None, height=dp(48))
        dialog_content.add_widget(name_field)

        def _create_chorus(instance):
            name = name_field.text.strip()
            if not name:
                return
            app = App.get_running_app()
            new_choir = self.choir_service.create_choir(name=name, owner_id=app.current_user.id)
            app.current_choir = new_choir
            # AppConfig.set_active_choir_uuid() is called inside CurrentChoirManager.set_choir()
            self._set_choir_ui_state(True)
            self.update_choir_selector()
            self.refresh_categories()
            self.refresh_songs()
            self._choir_dialog.dismiss()

        btn_create = MDButton(on_release=_create_chorus)
        btn_create.add_widget(MDButtonText(text="Créer"))
        dialog_content.add_widget(btn_create)
        cancel_btn = MDButton(on_release=lambda x: self._choir_dialog.dismiss())
        cancel_btn.add_widget(MDButtonText(text="Annuler"))
        dialog_content.add_widget(cancel_btn)

        self._choir_dialog = MDDialog(
            MDDialogHeadlineText(text="Nouvelle chorale"),
            MDDialogContentContainer(dialog_content),
            size_hint=(0.85, 0.35))
        self._choir_dialog.open()

    def show_manage_choirs_dialog(self):
        if self._choir_dialog:
            self._choir_dialog.dismiss()

        app = App.get_running_app()
        dialog_content = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12))
        choirs = self.choir_service.list_user_choirs(app.current_user.id)
        for choir in choirs:
            is_active = choir.id == app.current_choir.id
            row = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(36))
            name_lbl = MDLabel(
                text=choir.name, bold=is_active,
                theme_text_color="Primary" if is_active else "Secondary", size_hint_x=0.7)
            if not is_active:
                row.add_widget(name_lbl)
                activate_btn = MDButton(
                    on_release=lambda x, c=choir: self.switch_choir(c), size_hint_x=0.3)
                activate_btn.add_widget(MDButtonText(text="Activer"))
                row.add_widget(activate_btn)
            else:
                row.add_widget(name_lbl)
                row.add_widget(MDLabel(text="● Active", theme_text_color="Primary", size_hint_x=0.3))
            dialog_content.add_widget(row)

        close_btn = MDButton(on_release=lambda x: self._choir_dialog.dismiss())
        close_btn.add_widget(MDButtonText(text="Fermer"))
        dialog_content.add_widget(close_btn)

        self._choir_dialog = MDDialog(
            MDDialogHeadlineText(text="Gérer les chorales"),
            MDDialogContentContainer(dialog_content),
            size_hint=(0.85, 0.7))
        self._choir_dialog.open()

    def switch_choir(self, choir):
        # Réinitialiser le filtre catégorie avant tout : les catégories sont propres à chaque chorale
        self.current_category_id = None
        app = App.get_running_app()
        app.current_choir = choir
        # AppConfig.set_active_choir_uuid() est appelé à l'intérieur de CurrentChoirManager.set_choir()
        self._set_choir_ui_state(True)
        self.update_choir_selector()
        self.refresh_categories()
        self.refresh_songs(self._get_search_text())
        if self._choir_dialog:
            self._choir_dialog.dismiss()

    def show_welcome_dialog(self):
        app = App.get_running_app()
        choirs = self.choir_service.list_user_choirs(app.current_user.id)
        if choirs:
            choir_list = BoxLayout(
                orientation="vertical",
                size_hint_y=None,
                height=dp(44) * len(choirs) + dp(8) * (len(choirs) - 1),
                spacing=dp(8),
            )
            for choir in choirs:
                button = MDButton(
                    style="outlined",
                    size_hint=(1, None),
                    height=dp(44),
                    on_release=lambda _button, selected=choir:
                        self.switch_choir(selected)
                )
                button.add_widget(MDButtonText(text=choir.name))
                choir_list.add_widget(button)

            scroll_view = ScrollView(
                size_hint=(1, None),
                height=dp(220),
                do_scroll_x=False,
            )
            scroll_view.add_widget(choir_list)
            cancel_button = MDButton(style="text")
            cancel_button.add_widget(MDButtonText(text="Fermer"))
            cancel_button.bind(
                on_release=lambda *_args: self._choir_dialog.dismiss()
            )

            self._choir_dialog = MDDialog(
                MDDialogHeadlineText(text="Sélectionner une chorale"),
                MDDialogSupportingText(
                    text="Choisissez la chorale que vous souhaitez utiliser."
                ),
                MDDialogContentContainer(
                    scroll_view,
                    orientation="vertical",
                ),
                MDDialogButtonContainer(cancel_button),
            )
        else:
            create_button = MDButton(
                style="text",
                on_release=lambda _button: self._create_first_choir(),
            )
            create_button.add_widget(
                MDButtonText(text="Créer ma première chorale")
            )

            self._choir_dialog = MDDialog(
                MDDialogHeadlineText(text="Créer une chorale"),
                MDDialogSupportingText(
                    text=(
                        "Aucune chorale n'existe encore. "
                        "Créez votre première chorale pour commencer."
                    )
                ),
                MDDialogButtonContainer(create_button),
            )
        self._choir_dialog.open()

    def _create_first_choir(self):
        if self._choir_dialog:
            self._choir_dialog.dismiss()
        app = App.get_running_app()
        new_choir = self.choir_service.create_choir(name="Ma Chorale", owner_id=app.current_user.id)
        app.current_choir = new_choir
        # AppConfig.set_active_choir_uuid() est appelé à l'intérieur de CurrentChoirManager.set_choir()
        self._set_choir_ui_state(True)
        self.update_choir_selector()
        self.refresh_categories()
        self.refresh_songs(self._get_search_text())

    # ── Rafraîchissement données ────────────────────────────────────────────

    def refresh_categories(self):
        category_bar = self.ids.get("category_bar")
        if not category_bar:
            return
        category_bar.clear_widgets()
        self._category_chips = {}
        app = App.get_running_app()
        if not app.current_choir:
            return

        categories = self.song_service.list_categories(app.current_choir.id)

        # Si la catégorie active n'existe plus, basculer sur 'Toutes'
        existing_cat_ids = {c["id"] for c in categories}
        if self.current_category_id is not None and self.current_category_id not in existing_cat_ids:
            self.current_category_id = None

        # Chip "Toutes"
        all_chip = CategoryChip(
            text="Toutes", is_active=(self.current_category_id is None),
            on_select=lambda: self.select_category(None))
        self._category_chips[None] = all_chip
        category_bar.add_widget(all_chip)

        for cat in categories:
            cat_id = cat["id"]
            chip = CategoryChip(
                text=cat["name"], is_active=(self.current_category_id == cat_id),
                on_select=lambda cid=cat_id: self.select_category(cid))
            self._category_chips[cat_id] = chip
            category_bar.add_widget(chip)

# Recalcul largeur du scrollable : basé sur minimum_width des puces
        category_scroll = self.ids.get("category_scroll")
        viewport_w = category_scroll.width if category_scroll else dp(400)
        category_bar.width = max(category_bar.minimum_width, viewport_w)

    def select_category(self, category_id):
        if self.current_category_id == category_id:
            return
        self.current_category_id = category_id
        for cid, chip in self._category_chips.items():
            chip.is_active = (cid == category_id)
        self._apply_live_filter(self._get_search_text(), preserve_scroll=False)

    def refresh_after_return(self):
        self.refresh_categories()
        self.refresh_songs(self._get_search_text(), preserve_scroll=True)

    def refresh_songs(self, search_text="", preserve_scroll=False):
        app = App.get_running_app()
        if not app.current_choir:
            self._search_index.clear()
            rv = self.ids.get("songs_rv")
            if rv:
                rv.data = []
            return

        user_id = app.current_user.id if app.current_user else None
        songs = self.song_service.list_song_summaries(
            app.current_choir.id, user_id=user_id
        )
        self._search_index.set_songs(
            songs,
            on_click=self.go_to_song_detail,
            on_favorite_toggle=self._search_index.update_favorite,
        )
        self._apply_live_filter(search_text, preserve_scroll=preserve_scroll)

    def _apply_live_filter(self, search_text="", preserve_scroll=False):
        rv = self.ids.get("songs_rv")
        if not rv:
            return
        scroll_y = rv.scroll_y if preserve_scroll else 1.0
        rv.data = self._search_index.filter_items(
            search_text, self.current_category_id
        )
        if not preserve_scroll:
            rv.scroll_y = 1.0
        else:
            Clock.schedule_once(lambda _dt: setattr(rv, "scroll_y", scroll_y), 0)

# ── Navigation ──────────────────────────────────────────────────────────

    def go_to_song_detail(self, song):
        app = App.get_running_app()
        app.current_song = song
        app.open_screen("song_detail")

    def go_to_add_song(self):
        app = App.get_running_app()
        app.current_song = None
        app.open_screen("song_edit")

    def show_menu(self, *args):
        """Ouvre le menu/panneau latéral (drawer) de l'écran d'accueil."""
        drawer = self.ids.get("nav_drawer")
        if drawer:
            drawer.set_state("open")

    def open_settings(self, *args):
        """Ouvre Paramètres en plein écran depuis le drawer latéral."""
        app = App.get_running_app()
        drawer = self.ids.get("nav_drawer")
        if drawer:
            drawer.set_state("close")
        app.open_screen("settings")

    def open_sync(self, *args):
        """Ouvre l'onglet Synchronisation depuis le drawer latéral (compatibilité)."""
        app = App.get_running_app()
        drawer = self.ids.get("nav_drawer")
        if drawer:
            drawer.set_state("close")
        app.goto_tab("sync")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "home.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)