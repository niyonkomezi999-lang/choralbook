"""
ProgramDetailScreen — Logique métier et design dynamique responsive
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/program_detail/
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText, MDIconButton
from kivymd.uix.label import MDIcon
from kivymd.uix.dialog import MDDialog, MDDialogButtonContainer, MDDialogHeadlineText, MDDialogSupportingText
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.behaviors import ButtonBehavior
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.app import App
from kivy.metrics import dp
from app.services.program_service import ProgramService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER
from app.themes.theme_manager import ThemeManager
from app.widgets.song_card import (
    C_TITLE_LIGHT, C_TITLE_DARK,
    C_TEXT_MUTED_LIGHT, C_TEXT_MUTED_DARK,
    C_CARD_BORDER_LIGHT, C_CARD_BORDER_DARK,
)


class MetadataChip(BoxLayout):
    """Badge d'information compact avec icône MDIcon et espacement parfaitement ajusté sans trou."""

    def __init__(self, icon_name, label_text, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("height", dp(28))
        kwargs.setdefault("padding", [dp(8), dp(4), dp(8), dp(4)])
        kwargs.setdefault("spacing", dp(4))
        super().__init__(**kwargs)

        is_dark = (getattr(ThemeManager(), "theme_style", "Light") == "Dark")
        bg_col = (26/255, 29/255, 43/255, 1) if is_dark else (241/255, 245/255, 249/255, 1)
        txt_col = C_TITLE_DARK if is_dark else C_TITLE_LIGHT

        with self.canvas.before:
            Color(*bg_col)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])

        self.bind(pos=self._update_rect, size=self._update_rect)

        # Icône vectorielle MDIcon compacte
        icon_w = MDIcon(
            icon=icon_name,
            theme_icon_color="Custom",
            icon_color=(124/255, 77/255, 255/255, 1),
            size_hint=(None, None),
            size=(dp(16), dp(16)),
            font_size="15sp",
            pos_hint={"center_y": .5},
        )
        self.add_widget(icon_w)

        # Texte ajusté à sa largeur réelle de rendu
        lbl = Label(
            text=str(label_text),
            font_size="12sp",
            bold=True,
            color=txt_col,
            size_hint=(None, None),
            height=dp(20),
            pos_hint={"center_y": .5},
        )
        lbl.bind(texture_size=lambda instance, size: setattr(instance, 'width', size[0]))
        self.add_widget(lbl)

        # Calcul automatique de la largeur globale du badge sans espace parasite
        self.bind(minimum_width=self.setter("width"))

    def _update_rect(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size


class ProgramInfoCard(BoxLayout):
    """Carte récapitulative des informations du programme (Design System ChoralBook v3)."""

    def __init__(self, program, **kwargs):
        kwargs.setdefault("orientation", "vertical")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("padding", [dp(16), dp(16), dp(16), dp(16)])
        kwargs.setdefault("spacing", dp(10))
        super().__init__(**kwargs)

        is_dark = (getattr(ThemeManager(), "theme_style", "Light") == "Dark")
        bg_col = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        bord_col = C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
        title_col = C_TITLE_DARK if is_dark else C_TITLE_LIGHT

        with self.canvas.before:
            Color(*bg_col)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            Color(*bord_col)
            self._line = Line(rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(14)), width=1)

        self.bind(pos=self._redraw, size=self._redraw)

        # En-tête de section
        sec_lbl = Label(
            text="INFORMATIONS DU PROGRAMME",
            font_size="11sp",
            bold=True,
            color=(124/255, 77/255, 255/255, 1),
            size_hint_y=None,
            height=dp(16),
            halign="left",
            valign="center",
        )
        sec_lbl.bind(size=sec_lbl.setter("text_size"))
        self.add_widget(sec_lbl)

        # Titre du programme (responsive wrap)
        title_lbl = Label(
            text=program.title,
            font_size="19sp",
            bold=True,
            color=title_col,
            size_hint_y=None,
            halign="left",
            valign="top",
        )
        title_lbl.bind(width=lambda instance, w: setattr(instance, 'text_size', (w, None)))
        title_lbl.bind(texture_size=lambda instance, t: setattr(instance, 'height', t[1]))
        self.add_widget(title_lbl)

        # Puces d'informations avec MDIcon vectoriels
        chips_box = BoxLayout(
            orientation="horizontal",
            spacing=dp(8),
            size_hint_y=None,
            height=dp(30),
        )

        date_str = program.event_date if program.event_date else "Non définie"
        chips_box.add_widget(MetadataChip("calendar-outline", date_str))

        status_str = program.status if hasattr(program, "status") and program.status else "Public"
        chips_box.add_widget(MetadataChip("bookmark-outline", status_str))

        songs_count = len(program.songs) if hasattr(program, "songs") and program.songs else 0
        chips_box.add_widget(MetadataChip("music-note-outline", f"{songs_count} chant(s)"))

        self.add_widget(chips_box)
        self.height = dp(130)

    def _redraw(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._line.rounded_rectangle = (self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(14))


class PositionBadge(BoxLayout):
    """Badge de numéro de position avec fond violet translucide."""

    def __init__(self, pos_num, **kwargs):
        kwargs.setdefault("size_hint", (None, None))
        kwargs.setdefault("size", (dp(28), dp(28)))
        kwargs.setdefault("pos_hint", {"center_y": .5})
        super().__init__(**kwargs)

        with self.canvas.before:
            Color(124/255, 77/255, 255/255, 0.15)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])

        self.bind(pos=self._update_rect, size=self._update_rect)

        num_lbl = Label(
            text=str(pos_num),
            font_size="13sp",
            bold=True,
            color=(124/255, 77/255, 255/255, 1),
            halign="center",
            valign="center",
        )
        num_lbl.bind(size=num_lbl.setter("text_size"))
        self.add_widget(num_lbl)

    def _update_rect(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size


class ProgramSongRow(ButtonBehavior, BoxLayout):
    """Ligne de chant dans le programme avec badge de fonction liturgique, titre et icône."""

    def __init__(self, pos_num, song, function_name, on_click=None, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(64))
        kwargs.setdefault("padding", [dp(12), dp(10), dp(12), dp(10)])
        kwargs.setdefault("spacing", dp(10))
        super().__init__(**kwargs)

        self.song = song
        self.on_click_callback = on_click

        is_dark = (getattr(ThemeManager(), "theme_style", "Light") == "Dark")
        bg_col = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        bord_col = C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
        title_col = C_TITLE_DARK if is_dark else C_TITLE_LIGHT

        with self.canvas.before:
            Color(*bg_col)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
            Color(*bord_col)
            self._line = Line(rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(12)), width=1)

        self.bind(pos=self._redraw, size=self._redraw)

        # 1. Badge numéro de position (ex: 1, 2, 3)
        num_box = PositionBadge(pos_num=pos_num)
        self.add_widget(num_box)

        # 2. Conteneur central (Fonction liturgique + Titre du chant)
        mid_box = BoxLayout(
            orientation="vertical",
            spacing=dp(2),
            pos_hint={"center_y": .5},
        )

        func_str = function_name if function_name else "Chant"
        func_lbl = Label(
            text=func_str.upper(),
            font_size="10sp",
            bold=True,
            color=(124/255, 77/255, 255/255, 1),
            size_hint_y=None,
            height=dp(16),
            halign="left",
            valign="center",
        )
        func_lbl.bind(size=func_lbl.setter("text_size"))

        song_num_str = f"{song.number:03d} — " if hasattr(song, "number") and song.number else ""
        song_title_str = f"{song_num_str}{song.title}" if hasattr(song, "title") else str(song)

        song_lbl = Label(
            text=song_title_str,
            font_size="15sp",
            bold=True,
            color=title_col,
            size_hint_y=None,
            height=dp(22),
            halign="left",
            valign="center",
            shorten=True,
            max_lines=1,
        )
        song_lbl.bind(size=song_lbl.setter("text_size"))

        mid_box.add_widget(func_lbl)
        mid_box.add_widget(song_lbl)
        self.add_widget(mid_box)

        # 3. Icône flèche vers la droite
        arrow_icon = MDIconButton(
            icon="chevron-right",
            theme_icon_color="Custom",
            icon_color=C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT,
            size_hint=(None, None),
            size=(dp(32), dp(32)),
            pos_hint={"center_y": .5},
        )
        self.add_widget(arrow_icon)

        if on_click:
            self.bind(on_release=lambda *a: on_click(self.song))

    def _redraw(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size
        self._line.rounded_rectangle = (self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(12))


class ProgramDetailScreen(MDScreen):
    """Consultation / édition / suppression d'un programme."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.program_service = ProgramService()
        self.choir_service = ChoirService()
        self._dialog = None

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        prog = getattr(app, "current_program", None)
        content = self.ids.get("content")
        edit_btn = self.ids.get("edit_btn")
        del_btn = self.ids.get("del_btn")
        toolbar_title = self.ids.get("toolbar_title")

        if not content:
            return
        content.clear_widgets()

        if not prog:
            empty_lbl = Label(
                text="Aucun programme sélectionné.",
                font_size="15sp",
                color=C_TEXT_MUTED_DARK if getattr(ThemeManager(), "theme_style", "Light") == "Dark" else C_TEXT_MUTED_LIGHT,
                size_hint_y=None,
                height=dp(60),
                halign="center",
                valign="center",
            )
            empty_lbl.bind(size=empty_lbl.setter("text_size"))
            content.add_widget(empty_lbl)
            if edit_btn:
                edit_btn.disabled = True
            if del_btn:
                del_btn.disabled = True
            return

        # Seuls ADMIN / CHEF_DE_CHŒUR peuvent modifier ou supprimer.
        can_write = False
        current_user = getattr(app, "current_user", None)
        current_choir = getattr(app, "current_choir", None)

        if current_user and current_choir:
            role = self.choir_service.get_user_role(current_choir.id, current_user.id)
            can_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]

        if edit_btn:
            edit_btn.disabled = not can_write
        if del_btn:
            del_btn.disabled = not can_write
        if toolbar_title:
            toolbar_title.text = prog.title

        # 1. Carte récapitulative
        info_card = ProgramInfoCard(program=prog)
        content.add_widget(info_card)

        # 2. Titre de section "ORDRE DES CHANTS"
        is_dark = (getattr(ThemeManager(), "theme_style", "Light") == "Dark")
        sec_title = Label(
            text="ORDRE DES CHANTS",
            font_size="12sp",
            bold=True,
            color=(124/255, 77/255, 255/255, 1),
            size_hint_y=None,
            height=dp(24),
            halign="left",
            valign="center",
        )
        sec_title.bind(size=sec_title.setter("text_size"))
        content.add_widget(sec_title)

        # 3. Liste des chants
        if hasattr(prog, "songs") and prog.songs:
            for idx, item in enumerate(prog.songs):
                if isinstance(item, (list, tuple)) and len(item) >= 3:
                    song_obj, pos_val, func_val = item[0], item[1], item[2]
                elif isinstance(item, (list, tuple)) and len(item) == 2:
                    song_obj, func_val = item[0], item[1]
                else:
                    song_obj, func_val = item, "Chant"

                row = ProgramSongRow(
                    pos_num=idx + 1,
                    song=song_obj,
                    function_name=func_val,
                    on_click=self.view_song,
                )
                content.add_widget(row)
        else:
            no_songs_lbl = Label(
                text="Aucun chant dans ce programme.",
                font_size="14sp",
                color=C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT,
                size_hint_y=None,
                height=dp(40),
                halign="center",
                valign="center",
            )
            no_songs_lbl.bind(size=no_songs_lbl.setter("text_size"))
            content.add_widget(no_songs_lbl)

    def view_song(self, song):
        """Ouvre l'écran de consultation des paroles du chant sélectionné."""
        app = App.get_running_app()
        app.current_song = song
        if hasattr(app, "open_screen"):
            app.open_screen("song_detail")
        elif hasattr(app, "root_sm"):
            app.root_sm.current = "song_detail"

    def go_edit(self, instance=None):
        app = App.get_running_app()
        if hasattr(app, "open_screen"):
            app.open_screen("program_edit")
        elif hasattr(app, "root_sm"):
            app.root_sm.current = "program_edit"

    def confirm_delete(self, instance=None):
        app = App.get_running_app()
        prog = getattr(app, "current_program", None)
        current_user = getattr(app, "current_user", None)
        if not prog or not current_user:
            return

        def _delete(*a):
            try:
                self.program_service.delete_program(prog.id, current_user.id)
            except Exception as e:
                self._show_error(str(e))
                return
            finally:
                if self._dialog:
                    self._dialog.dismiss()
            if hasattr(app, "go_back"):
                app.go_back()
            elif hasattr(app, "goto_tab"):
                app.goto_tab("programs")

        self._dialog = MDDialog(
            MDDialogHeadlineText(text="Supprimer le programme ?"),
            MDDialogSupportingText(text=f"« {prog.title} » sera définitivement supprimé. Cette action est irréversible."),
            MDDialogButtonContainer(
                self._create_dialog_button("Annuler", self._dismiss_dialog),
                self._create_dialog_button("Supprimer", _delete),
            ),
        )
        self._dialog.open()

    def _dismiss_dialog(self):
        if self._dialog:
            self._dialog.dismiss()

    def _create_dialog_button(self, text, on_release):
        btn = MDButton(on_release=on_release)
        btn.add_widget(MDButtonText(text=text))
        return btn

    def _show_error(self, message):
        self._dialog = MDDialog(
            MDDialogHeadlineText(text="Erreur"),
            MDDialogSupportingText(text=message),
            MDDialogButtonContainer(
                self._create_dialog_button("OK", self._dismiss_dialog),
            ),
        )
        self._dialog.open()

    def go_back(self, *args):
        app = App.get_running_app()
        if hasattr(app, "go_back"):
            app.go_back()
        elif hasattr(app, "goto_tab"):
            app.goto_tab("programs")
        elif hasattr(app, "root_sm"):
            app.root_sm.current = "programs"


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "program_detail.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)