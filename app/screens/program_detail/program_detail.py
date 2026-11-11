"""
ProgramDetailScreen — Logique métier et design dynamique responsive
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/program_detail/
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText, MDIconButton
from kivymd.uix.label import MDIcon
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.modalview import ModalView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.app import App
from kivy.metrics import dp
from app.core.exceptions import ChoralBookError
from app.services.program_service import ProgramService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN
from app.repositories.user_repository import UserRepository
from app.sync.signatures import DeviceKeyStore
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


class ConfirmDeleteModal(ModalView):
    """
    Boîte de dialogue modale élégante pour confirmer une suppression.
    Design Dual Theme (Clair & Dark Velvet) conforme au système ChoralBook v3.
    """

    def __init__(self, item_title, item_type="programme", on_confirm=None, **kwargs):
        kwargs.setdefault("size_hint", (0.88, None))
        kwargs.setdefault("auto_dismiss", True)
        kwargs.setdefault("background", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("overlay_color", (0, 0, 0, 0.55))
        super().__init__(**kwargs)

        self.on_confirm_callback = on_confirm
        self.height = dp(210)
        is_song = item_type.casefold() == "chant"

        app = App.get_running_app()
        if app and hasattr(app, "theme_cls"):
            style = app.theme_cls.theme_style
        else:
            style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (style == "Dark")

        bg_color = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        border_color = (37/255, 42/255, 58/255, 0.8) if is_dark else (226/255, 232/255, 240/255, 1)
        title_hex = "#F4F4F5" if is_dark else "#0F172A"
        msg_color = C_TEXT_MUTED_DARK if is_dark else (71/255, 85/255, 105/255, 1)
        cancel_bg = (26/255, 29/255, 43/255, 1) if is_dark else (241/255, 245/255, 249/255, 1)
        cancel_fg = C_TITLE_DARK if is_dark else C_TITLE_LIGHT

        main_layout = BoxLayout(orientation="vertical", spacing=dp(14), padding=dp(20))

        with main_layout.canvas.before:
            Color(*bg_color)
            self._rect = RoundedRectangle(pos=main_layout.pos, size=main_layout.size, radius=[dp(18)])
            Color(*border_color)
            self._border = Line(rounded_rectangle=(main_layout.x + 0.5, main_layout.y + 0.5, main_layout.width - 1, main_layout.height - 1, dp(18)), width=1)

        main_layout.bind(pos=self._update_rect, size=self._update_rect)

        # En-tête (Badge d'icône poubelle + Titre)
        header = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(32))

        icon_box = AnchorLayout(anchor_x="center", anchor_y="center", size_hint=(None, None), size=(dp(32), dp(32)))
        with icon_box.canvas.before:
            Color(239/255, 68/255, 68/255, 0.15)
            i_rect = RoundedRectangle(pos=icon_box.pos, size=icon_box.size, radius=[dp(8)])
        icon_box.bind(pos=lambda inst, val, r=i_rect: setattr(r, 'pos', val), size=lambda inst, val, r=i_rect: setattr(r, 'size', val))

        icon = MDIcon(
            icon="trash-can-outline",
            theme_icon_color="Custom",
            icon_color=(239/255, 68/255, 68/255, 1),
            size_hint=(None, None),
            size=(dp(18), dp(18)),
            font_size="16sp",
            pos_hint={"center_y": .5},
        )
        icon_box.add_widget(icon)
        header.add_widget(icon_box)

        lbl_title = Label(
            text=(
                f"[color={title_hex}][b]Mettre le chant à la corbeille ?[/b][/color]"
                if is_song else
                f"[color={title_hex}][b]Supprimer le {item_type} ?[/b][/color]"
            ),
            markup=True,
            font_size="17sp",
            halign="left",
            valign="center",
            pos_hint={"center_y": .5},
        )
        lbl_title.bind(size=lbl_title.setter("text_size"))
        header.add_widget(lbl_title)
        main_layout.add_widget(header)

        # Message d'avertissement
        lbl_msg = Label(
            text=(
                f"« {item_title} » sera déplacé dans la corbeille. "
                "Vous pourrez le restaurer ou le supprimer définitivement depuis la corbeille."
                if is_song else
                f"« {item_title} » sera définitivement supprimé. Cette action est irréversible."
            ),
            font_size="13sp",
            color=msg_color,
            size_hint_y=None,
            height=dp(38),
            halign="left",
            valign="top",
        )
        lbl_msg.bind(width=lambda instance, w: setattr(instance, 'text_size', (w, None)))
        main_layout.add_widget(lbl_msg)

        # Rangée de boutons (Annuler / Supprimer)
        btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(42))

        btn_cancel = Button(
            text="Annuler",
            font_size="14sp",
            bold=True,
            color=cancel_fg,
            background_normal="",
            background_down="",
            background_color=(0, 0, 0, 0),
            size_hint=(0.5, 1),
        )
        with btn_cancel.canvas.before:
            Color(*cancel_bg)
            c_rect = RoundedRectangle(pos=btn_cancel.pos, size=btn_cancel.size, radius=[dp(12)])
        btn_cancel.bind(pos=lambda inst, val, r=c_rect: setattr(r, 'pos', val), size=lambda inst, val, r=c_rect: setattr(r, 'size', val))
        btn_cancel.bind(on_release=lambda *a: self.dismiss())

        btn_delete = Button(
            text="Mettre à la corbeille" if is_song else "Supprimer",
            font_size="14sp",
            bold=True,
            color=(1, 1, 1, 1),
            background_normal="",
            background_down="",
            background_color=(0, 0, 0, 0),
            size_hint=(0.5, 1),
        )
        with btn_delete.canvas.before:
            Color(239/255, 68/255, 68/255, 1)
            d_rect = RoundedRectangle(pos=btn_delete.pos, size=btn_delete.size, radius=[dp(12)])
        btn_delete.bind(pos=lambda inst, val, r=d_rect: setattr(r, 'pos', val), size=lambda inst, val, r=d_rect: setattr(r, 'size', val))
        btn_delete.bind(on_release=self._on_delete_click)

        btn_box.add_widget(btn_cancel)
        btn_box.add_widget(btn_delete)
        main_layout.add_widget(btn_box)

        self.add_widget(main_layout)

    def _update_rect(self, instance, *args):
        self._rect.pos = instance.pos
        self._rect.size = instance.size
        self._border.rounded_rectangle = (instance.x + 0.5, instance.y + 0.5, instance.width - 1, instance.height - 1, dp(18))

    def _on_delete_click(self, *args):
        self.dismiss()
        if self.on_confirm_callback:
            self.on_confirm_callback()


class ProgramActionModal(ModalView):
    """Styled modal for program ownership actions and their messages."""

    def __init__(
        self, title, message, on_confirm, on_cancel=None,
        confirm_text="Confirmer",
        chooser=None, reason_input=None, icon="account-switch-outline",
        height=250, **kwargs
    ):
        kwargs.setdefault("size_hint", (0.88, None))
        kwargs.setdefault("auto_dismiss", True)
        kwargs.setdefault("background", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("overlay_color", (0, 0, 0, 0.55))
        super().__init__(**kwargs)

        self.on_confirm_callback = on_confirm
        self.on_cancel_callback = on_cancel
        self.height = dp(height)

        app = App.get_running_app()
        if app and hasattr(app, "theme_cls"):
            style = app.theme_cls.theme_style
        else:
            style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = style == "Dark"

        bg_color = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        border_color = (37/255, 42/255, 58/255, 0.8) if is_dark else (226/255, 232/255, 240/255, 1)
        title_hex = "#F4F4F5" if is_dark else "#0F172A"
        message_color = C_TEXT_MUTED_DARK if is_dark else (71/255, 85/255, 105/255, 1)
        field_bg = (13/255, 14/255, 21/255, 1) if is_dark else (241/255, 245/255, 249/255, 1)
        field_fg = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        hint_fg = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT
        cancel_bg = (26/255, 29/255, 43/255, 1) if is_dark else (241/255, 245/255, 249/255, 1)

        layout = BoxLayout(
            orientation="vertical", spacing=dp(14), padding=dp(20)
        )
        with layout.canvas.before:
            Color(*bg_color)
            self._rect = RoundedRectangle(
                pos=layout.pos, size=layout.size, radius=[dp(18)]
            )
            Color(*border_color)
            self._border = Line(
                rounded_rectangle=(
                    layout.x + 0.5, layout.y + 0.5,
                    layout.width - 1, layout.height - 1, dp(18)
                ),
                width=1,
            )
        layout.bind(pos=self._update_card, size=self._update_card)

        header = BoxLayout(
            orientation="horizontal", spacing=dp(10),
            size_hint_y=None, height=dp(32)
        )
        icon_box = AnchorLayout(
            anchor_x="center", anchor_y="center",
            size_hint=(None, None), size=(dp(32), dp(32))
        )
        with icon_box.canvas.before:
            Color(124/255, 77/255, 255/255, 0.15)
            icon_rect = RoundedRectangle(
                pos=icon_box.pos, size=icon_box.size, radius=[dp(8)]
            )
        icon_box.bind(
            pos=lambda _inst, value: setattr(icon_rect, "pos", value),
            size=lambda _inst, value: setattr(icon_rect, "size", value),
        )
        icon_box.add_widget(MDIcon(
            icon=icon,
            theme_icon_color="Custom",
            icon_color=(124/255, 77/255, 255/255, 1),
            size_hint=(None, None),
            size=(dp(18), dp(18)),
            font_size="16sp",
            pos_hint={"center_y": .5},
        ))
        header.add_widget(icon_box)

        title_label = Label(
            text=f"[color={title_hex}][b]{title}[/b][/color]",
            markup=True, font_size="17sp",
            halign="left", valign="center",
        )
        title_label.bind(size=title_label.setter("text_size"))
        header.add_widget(title_label)
        layout.add_widget(header)

        message_label = Label(
            text=message, font_size="13sp", color=message_color,
            size_hint_y=None, height=dp(42),
            halign="left", valign="top",
        )
        message_label.bind(
            width=lambda instance, width: setattr(instance, "text_size", (width, None)),
            texture_size=lambda instance, size: setattr(
                instance, "height", max(dp(24), size[1])
            ),
        )
        layout.add_widget(message_label)

        if chooser is not None:
            chooser.size_hint_y = None
            chooser.height = dp(44)
            chooser.background_normal = ""
            chooser.background_down = ""
            chooser.background_color = field_bg
            chooser.color = field_fg
            chooser.font_size = "14sp"
            layout.add_widget(chooser)

        if reason_input is not None:
            reason_input.size_hint_y = None
            reason_input.height = dp(44)
            reason_input.font_size = "14sp"
            reason_input.padding = [dp(14), dp(10), dp(14), dp(10)]
            reason_input.background_normal = ""
            reason_input.background_active = ""
            reason_input.background_color = field_bg
            reason_input.foreground_color = field_fg
            reason_input.hint_text_color = hint_fg
            reason_input.cursor_color = (124/255, 77/255, 255/255, 1)
            layout.add_widget(reason_input)

        buttons = BoxLayout(
            orientation="horizontal", spacing=dp(10),
            size_hint_y=None, height=dp(42)
        )
        buttons.add_widget(self._make_button(
            "Annuler", cancel_bg, field_fg,
            self._cancel
        ))
        buttons.add_widget(self._make_button(
            confirm_text, (124/255, 77/255, 255/255, 1), (1, 1, 1, 1),
            self._confirm
        ))
        layout.add_widget(buttons)
        self.add_widget(layout)

    @staticmethod
    def _make_button(text, background, foreground, callback):
        button = Button(
            text=text, font_size="14sp", bold=True,
            color=foreground,
            background_normal="", background_down="",
            background_color=(0, 0, 0, 0),
            size_hint=(0.5, 1),
        )
        with button.canvas.before:
            Color(*background)
            rect = RoundedRectangle(
                pos=button.pos, size=button.size, radius=[dp(12)]
            )
        button.bind(
            pos=lambda instance, value: setattr(rect, "pos", value),
            size=lambda instance, value: setattr(rect, "size", value),
        )
        button.bind(on_release=callback)
        return button

    def _update_card(self, widget, *_args):
        self._rect.pos = widget.pos
        self._rect.size = widget.size
        self._border.rounded_rectangle = (
            widget.x + 0.5, widget.y + 0.5,
            widget.width - 1, widget.height - 1, dp(18)
        )

    def _confirm(self, *_args):
        if self.on_confirm_callback:
            self.on_confirm_callback()

    def _cancel(self, *_args):
        if self.on_cancel_callback:
            self.on_cancel_callback()
        else:
            self.dismiss()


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
        if prog:
            fresh_prog = self.program_service.get_program(prog.id)
            if fresh_prog:
                prog = fresh_prog
                app.current_program = fresh_prog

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

        current_user = getattr(app, "current_user", None)
        current_choir = getattr(app, "current_choir", None)
        role = (
            self.choir_service.get_user_role(current_choir.id, current_user.id)
            if current_user and current_choir else None
        )
        can_write = bool(
            current_user and current_choir
            and self.program_service.can_edit_program(
                prog.id, current_user.id,
                getattr(app, "local_device_uuid", None)
            )
        )

        if edit_btn:
            edit_btn.disabled = not can_write
        if del_btn:
            del_btn.disabled = not can_write
        if toolbar_title:
            toolbar_title.text = prog.title

        is_dark = getattr(ThemeManager(), "theme_style", "Light") == "Dark"

        # 1. Carte récapitulative
        info_card = ProgramInfoCard(program=prog)
        content.add_widget(info_card)

        owner = UserRepository().get_by_id(prog.owner_id) if prog.owner_id else None
        owner_name = owner.name if owner else "Inconnu"
        owner_lbl = Label(
            text=f"Propriétaire : {owner_name}",
            font_size="14sp",
            bold=True,
            color=C_TITLE_DARK if is_dark else C_TITLE_LIGHT,
            size_hint_y=None,
            height=dp(24),
            halign="left",
            valign="center",
        )
        owner_lbl.bind(size=owner_lbl.setter("text_size"))
        content.add_widget(owner_lbl)

        if not can_write:
            read_only_lbl = Label(
                text="Consultation en lecture seule. Seul le propriétaire peut modifier ce programme.",
                font_size="12sp",
                color=C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT,
                size_hint_y=None,
                height=dp(36),
                halign="left",
                valign="center",
            )
            read_only_lbl.bind(size=read_only_lbl.setter("text_size"))
            content.add_widget(read_only_lbl)

        ownership_actions = BoxLayout(
            orientation="horizontal",
            spacing=dp(8),
            size_hint_y=None,
            height=dp(44),
        )
        if can_write:
            ownership_actions.add_widget(self._ownership_button(
                "Transférer",
                lambda *_: self._show_ownership_dialog(),
                primary=True,
            ))
        if role == ROLE_ADMIN:
            ownership_actions.add_widget(self._ownership_button(
                "Récupérer",
                lambda *_: self._show_ownership_dialog(recover=True),
            ))
        if ownership_actions.children:
            content.add_widget(ownership_actions)

        # 2. Titre de section "ORDRE DES CHANTS"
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

        def _do_delete():
            try:
                self.program_service.delete_program(
                    prog.id, current_user.id,
                    getattr(app, "local_device_uuid", None)
                )
            except (ChoralBookError, ValueError) as e:
                self._show_error(str(e))
                return
            if hasattr(app, "go_back"):
                app.go_back()
            elif hasattr(app, "goto_tab"):
                app.goto_tab("programs")

        modal = ConfirmDeleteModal(item_title=prog.title, on_confirm=_do_delete)
        modal.open()

    def _dismiss_dialog(self):
        if self._dialog:
            self._dialog.dismiss()
            self._dialog = None

    @staticmethod
    def _ownership_button(text, on_release, primary=False):
        is_dark = getattr(ThemeManager(), "theme_style", "Light") == "Dark"
        button = MDButton(
            style="filled" if primary else "outlined",
            size_hint=(None, None),
            width=dp(140),
            height=dp(44),
            on_release=on_release,
            theme_bg_color="Custom",
            md_bg_color=(
                (124/255, 77/255, 255/255, 1)
                if primary else (0, 0, 0, 0)
            ),
            radius=[dp(14)],
        )
        button.add_widget(MDButtonText(
            text=text,
            font_size="14sp",
            bold=True,
            theme_text_color="Custom",
            text_color=(
                (1, 1, 1, 1)
                if primary else (
                    (167/255, 139/255, 250/255, 1)
                    if is_dark else (124/255, 77/255, 255/255, 1)
                )
            ),
        ))
        return button

    def _show_ownership_dialog(self, recover=False):
        app = App.get_running_app()
        program = getattr(app, "current_program", None)
        current_user = getattr(app, "current_user", None)
        current_choir = getattr(app, "current_choir", None)
        if not program or not current_user or not current_choir:
            return

        eligible_members = []
        key_store = DeviceKeyStore()
        for user, _, _ in self.choir_service.get_members(current_choir.id):
            if user.id != program.owner_id and key_store.get_user_public_identity(user.id):
                eligible_members.append(user)
        if not eligible_members:
            self._show_error(
                "Aucun autre membre n'a encore enrôlé une clé d'appareil. "
                "Effectuez d'abord une synchronisation approuvée avec son appareil."
            )
            return

        member_labels = {
            f"{user.name} — {user.uuid[:8]}": user.id
            for user in eligible_members
        }
        chooser = Spinner(
            text=next(iter(member_labels)),
            values=tuple(member_labels),
            size_hint_y=None,
            height=dp(44),
        )
        reason_input = None
        if recover:
            reason_input = TextInput(
                hint_text="Motif obligatoire de la récupération",
                multiline=False,
                size_hint_y=None,
                height=dp(44),
            )
        title = "Récupérer la propriété" if recover else "Transférer la propriété"
        message = (
            "Choisissez le membre qui recevra la propriété et indiquez le motif."
            if recover else
            "Choisissez le membre auquel transférer la propriété du programme."
        )
        self._dismiss_dialog()
        self._dialog = ProgramActionModal(
            title=title,
            message=message,
            on_cancel=self._dismiss_dialog,
            chooser=chooser,
            reason_input=reason_input,
            confirm_text="Récupérer" if recover else "Transférer",
            icon="account-key-outline" if recover else "account-switch-outline",
            height=330 if recover else 260,
            on_confirm=lambda: self._submit_ownership_change(
                member_labels[chooser.text], recover,
                reason_input.text.strip() if reason_input else None
            ),
        )
        self._dialog.open()

    def _submit_ownership_change(self, new_owner_id, recover, reason):
        app = App.get_running_app()
        program = getattr(app, "current_program", None)
        current_user = getattr(app, "current_user", None)
        if not program or not current_user:
            return
        if recover and not reason:
            self._dismiss_dialog()
            self._show_error("Un motif est obligatoire pour récupérer la propriété.")
            return
        self._dismiss_dialog()
        try:
            if recover:
                self.program_service.recover_ownership(
                    program.id, new_owner_id, current_user.id, reason,
                    getattr(app, "local_device_uuid", None)
                )
            else:
                self.program_service.transfer_ownership(
                    program.id, new_owner_id, current_user.id,
                    getattr(app, "local_device_uuid", None)
                )
        except (ChoralBookError, ValueError) as exc:
            self._show_error(str(exc))
            return
        app.current_program = self.program_service.get_program(program.id)
        self.on_pre_enter()

    def _show_error(self, message):
        self._dismiss_dialog()
        self._dialog = ProgramActionModal(
            title="Erreur",
            message=message,
            on_cancel=self._dismiss_dialog,
            confirm_text="OK",
            icon="alert-circle-outline",
            height=220,
            on_confirm=self._dismiss_dialog,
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