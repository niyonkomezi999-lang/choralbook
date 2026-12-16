"""
MembersScreen — Gestion des membres et rôles d'une chorale
Design System ChoralBook v3 — Dual Theme Light Glass & MD3 Dark Velvet Premium
Kivy 2.3.1 / KivyMD 2.0.0
"""

import zlib
import os as _os
from kivy.lang import Builder
from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText, MDIconButton
from kivymd.uix.label import MDLabel, MDIcon
from kivymd.uix.dialog import MDDialog, MDDialogButtonContainer, MDDialogHeadlineText, MDDialogSupportingText
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.relativelayout import RelativeLayout
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.factory import Factory
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.textinput import TextInput
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.app import App
from kivy.metrics import dp
from kivy.utils import get_color_from_hex as C

from app.services.choir_service import ChoirService
from app.services.user_service import UserService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER, ALL_ROLES, role_label
from app.core.choir_manager import CurrentChoirManager
from app.themes.theme_manager import ThemeManager
from app.widgets.card_lifecycle import ThemeBoundCardMixin, clear_layout_cards
from app.widgets.song_card import (
    C_TITLE_LIGHT, C_TITLE_DARK,
    C_TEXT_MUTED_LIGHT, C_TEXT_MUTED_DARK,
    C_CARD_BORDER_LIGHT, C_CARD_BORDER_DARK,
    CATEGORY_DOT_COLORS,
)

ROLE_CHOICES = [(role_label(r), r) for r in ALL_ROLES]


class MemberRoleSpinnerOption(SpinnerOption):
    """Role dropdown option matching the styled program selectors."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.font_size = "12sp"
        self.height = dp(40)
        self.size_hint_y = None
        self.halign = "center"
        self.valign = "middle"
        self.bind(
            pos=self._redraw,
            size=self._redraw,
            state=self._update_colors,
        )
        self._theme_manager = ThemeManager()
        self._theme_manager.bind(theme_style=self._on_theme_change)
        self._update_colors()

    def _on_theme_change(self, _manager, _style):
        self._update_colors()

    def _update_colors(self, *_args):
        is_dark = self._theme_manager.theme_style == "Dark"
        if is_dark:
            self._card_color = (
                (53/255, 43/255, 80/255, 1)
                if self.state == "down"
                else (30/255, 25/255, 52/255, 1)
            )
            self.color = C_TITLE_DARK
        else:
            self._card_color = (
                (224/255, 213/255, 255/255, 1)
                if self.state == "down"
                else (0.94, 0.92, 1, 1)
            )
            self.color = C_TITLE_LIGHT
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*getattr(self, "_card_color", (0.94, 0.92, 1, 1)))
            RoundedRectangle(
                pos=(self.x + dp(2), self.y + dp(2)),
                size=(max(0, self.width - dp(4)), max(0, self.height - dp(4))),
                radius=[dp(4)],
            )

    def on_parent(self, _instance, parent):
        if parent is None and hasattr(self, "_theme_manager"):
            self._theme_manager.unbind(theme_style=self._on_theme_change)


Factory.register("MemberRoleSpinnerOption", cls=MemberRoleSpinnerOption)


class MemberUUIDField(TextInput):
    def __init__(self, **kwargs):
        kwargs.setdefault("hint_text", "Code UUID de l'utilisateur")
        kwargs.setdefault("multiline", False)
        kwargs.setdefault("size_hint_x", 0.68)
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(46))
        kwargs.setdefault("font_size", "15sp")
        kwargs.setdefault("padding", [dp(14), dp(11), dp(14), dp(11)])
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_active", "")
        super().__init__(**kwargs)

        self._theme_manager = ThemeManager()
        self._theme_manager.bind(theme_style=self._on_theme_change)
        self._update_theme()

    def _on_theme_change(self, _manager, _style):
        self._update_theme()

    def _update_theme(self):
        is_dark = self._theme_manager.theme_style == "Dark"
        self.foreground_color = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        self.hint_text_color = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT
        self.background_color = (
            (13/255, 14/255, 21/255, 1)
            if is_dark else (241/255, 245/255, 249/255, 1)
        )
        self.cursor_color = C("#7C4DFF")

    def on_parent(self, _instance, parent):
        if parent is None and hasattr(self, "_theme_manager"):
            self._theme_manager.unbind(theme_style=self._on_theme_change)


class MemberCard(ThemeBoundCardMixin, BoxLayout):
    """
    Carte de membre d'une chorale conforme au Design System ChoralBook v3.
    """

    def __init__(self, user, role, is_admin=False, is_self=False, on_role_change=None, on_remove=None, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(74))
        kwargs.setdefault("padding", [dp(14), dp(10), dp(14), dp(10)])
        kwargs.setdefault("spacing", dp(12))
        super().__init__(**kwargs)

        self.user = user
        self.role = role
        self.is_admin = is_admin
        self.is_self = is_self

        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (theme_style == "Dark")

        bg = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        border_c = C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT

        with self.canvas.before:
            self._bg_color = Color(*bg)
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(18)])
            self._border_color = Color(*border_c)
            self._border = Line(
                rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(18)),
                width=1.0
            )

        self.bind(pos=self._redraw, size=self._redraw)

        # ── 1. Avatar utilisateur (44 × 44 dp, radius 14 dp) ──────────────────
        self.av_container = RelativeLayout(
            size_hint=(None, None),
            size=(dp(44), dp(44)),
            pos_hint={"center_y": 0.5}
        )
        initial = (user.name[0].upper() if user.name else "U")
        idx = zlib.crc32(user.name.encode('utf-8')) % len(CATEGORY_DOT_COLORS) if user.name else 0
        av_color = CATEGORY_DOT_COLORS[idx]

        with self.av_container.canvas.before:
            self._av_bg_color = Color(*av_color[:3], 0.22 if is_dark else 0.14)
            self._av_rect = RoundedRectangle(pos=(0, 0), size=(dp(44), dp(44)), radius=[dp(14)])
            self._av_line_color = Color(*av_color[:3], 0.5)
            self._av_line = Line(
                rounded_rectangle=(0.5, 0.5, dp(43), dp(43), dp(14)),
                width=1.0
            )

        self.av_lbl = MDLabel(
            text=initial,
            font_size="18sp",
            bold=True,
            halign="center",
            valign="center",
            theme_text_color="Custom",
            text_color=av_color,
            pos_hint={"center_x": 0.5, "center_y": 0.5}
        )
        self.av_container.add_widget(self.av_lbl)
        self.add_widget(self.av_container)

        # ── 2. Colonne d'informations (Nom + Rôle) ───────────────────────────
        info_col = BoxLayout(
            orientation="vertical",
            spacing=dp(2),
            size_hint_x=1,
            pos_hint={"center_y": 0.5}
        )

        title_c = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        muted_c = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT

        display_name = f"{user.name} (Vous)" if is_self else user.name
        self.title_lbl = MDLabel(
            text=display_name,
            font_size="15sp",
            bold=True,
            halign="left",
            valign="center",
            theme_text_color="Custom",
            text_color=title_c,
            shorten=True,
            shorten_from="right",
            size_hint_y=None,
            height=dp(22)
        )
        info_col.add_widget(self.title_lbl)

        self.role_lbl = MDLabel(
            text=f"Rôle: {role_label(role)}",
            font_size="13sp",
            bold=False,
            halign="left",
            valign="center",
            theme_text_color="Custom",
            text_color=muted_c,
            shorten=True,
            size_hint_y=None,
            height=dp(18)
        )
        info_col.add_widget(self.role_lbl)
        self.add_widget(info_col)

        # ── 3. Actions (Changer Rôle / Retirer) ──────────────────────────────
        if is_admin:
            action_box = BoxLayout(
                orientation="horizontal",
                spacing=dp(6),
                size_hint=(None, None),
                height=dp(38),
                pos_hint={"center_y": 0.5}
            )
            action_box.bind(minimum_width=action_box.setter("width"))

            # Selecteur de rôle
            spin = Spinner(
                text=role_label(role),
                values=tuple(lbl for lbl, _ in ROLE_CHOICES),
                option_cls="MemberRoleSpinnerOption",
                size_hint=(None, None),
                width=dp(110),
                height=dp(36),
                background_normal="",
                background_color=(124/255, 77/255, 255/255, 0.15) if is_dark else (124/255, 77/255, 255/255, 0.1),
                color=(124/255, 77/255, 255/255, 1),
                font_size="12sp",
                bold=True
            )
            if on_role_change:
                spin.bind(text=lambda inst, val, u=user.id: on_role_change(u, val))
            action_box.add_widget(spin)

            if not is_self and on_remove:
                remove_btn = MDIconButton(
                    icon="account-remove-outline",
                    theme_icon_color="Custom",
                    icon_color=(239/255, 68/255, 68/255, 1),
                    pos_hint={"center_y": 0.5},
                    on_release=lambda x, u=user: on_remove(u)
                )
                action_box.add_widget(remove_btn)

            self.add_widget(action_box)

    def _apply_theme(self, value):
        self._on_theme(self, value)

    def _redraw(self, *args):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size
        self._border.rounded_rectangle = (self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(18))

    def _on_theme(self, instance, value):
        is_dark = (value == "Dark")
        self._bg_color.rgba = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        self._border_color.rgba = C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
        self.title_lbl.text_color = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        self.role_lbl.text_color = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT


class MembersScreen(MDScreen):
    """
    Écran de gestion des membres et rôles d'une chorale.
    Conforme au Design System ChoralBook v3.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.choir_service = ChoirService()
        self.user_service = UserService()
        self._dialog = None

    def on_pre_enter(self, *args):
        self.refresh()
        CurrentChoirManager().bind(on_choir_changed=self._on_choir_changed)

    def on_leave(self, *args):
        CurrentChoirManager().unbind(on_choir_changed=self._on_choir_changed)

    def _on_choir_changed(self, manager, choir):
        self.refresh()

    def refresh(self):
        list_layout = self.ids.get("list_layout")
        if not list_layout:
            return
        clear_layout_cards(list_layout)
        app = App.get_running_app()
        if not (app and app.current_choir):
            return

        is_dark = (getattr(ThemeManager(), "theme_style", "Light") == "Dark")
        title_c = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        muted_c = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT

        toolbar_title = self.ids.get("toolbar_title")
        if toolbar_title:
            toolbar_title.text = f"Membres — {app.current_choir.name}"

        my_role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
        is_admin = (my_role == ROLE_ADMIN)

        members = self.choir_service.get_members(app.current_choir.id)

        # ── 1. En-tête statistiques de membres ───────────────────────────────
        header_box = BoxLayout(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(28),
            spacing=dp(8)
        )
        header_lbl = MDLabel(
            text=f"Membres inscrits ({len(members)})",
            font_size="16sp",
            bold=True,
            theme_text_color="Custom",
            text_color=title_c,
            pos_hint={"center_y": 0.5}
        )
        header_box.add_widget(header_lbl)
        list_layout.add_widget(header_box)

        # ── 2. Carte d'ajout d'un membre pour Admin ─────────────────────────
        if is_admin:
            add_card = BoxLayout(
                orientation="vertical",
                spacing=dp(10),
                padding=dp(14),
                size_hint_y=None,
                height=dp(130)
            )
            card_bg = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
            border_c = C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT

            with add_card.canvas.before:
                Color(*card_bg)
                RoundedRectangle(pos=add_card.pos, size=add_card.size, radius=[dp(18)])
                Color(*border_c)
                Line(rounded_rectangle=(add_card.x + 0.5, add_card.y + 0.5, add_card.width - 1, add_card.height - 1, dp(18)), width=1.0)

            add_card.bind(
                pos=lambda inst, pos: self._update_card_rect(inst),
                size=lambda inst, size: self._update_card_rect(inst)
            )

            add_title = MDLabel(
                text="Ajouter un membre (UUID)",
                font_size="14sp",
                bold=True,
                theme_text_color="Custom",
                text_color=muted_c,
                size_hint_y=None,
                height=dp(18)
            )
            add_card.add_widget(add_title)

            row = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(48))
            self.add_uuid_field = MemberUUIDField()
            row.add_widget(self.add_uuid_field)

            add_btn = MDButton(
                style="elevated",
                on_release=self.add_member,
                size_hint_x=0.32,
                size_hint_y=None,
                height=dp(44),
                theme_bg_color="Custom",
                md_bg_color=C('#7C4DFF')
            )
            add_btn.add_widget(MDButtonText(
                text="Ajouter",
                font_style="Label",
                role="large",
                font_size="14sp",
                theme_text_color="Custom",
                text_color=(1, 1, 1, 1)
            ))
            row.add_widget(add_btn)
            add_card.add_widget(row)

            list_layout.add_widget(add_card)

        # ── 3. Liste des cartes de membres ────────────────────────────────────
        for user, role, joined in members:
            is_self = (user.id == app.current_user.id)
            card = MemberCard(
                user=user,
                role=role,
                is_admin=is_admin,
                is_self=is_self,
                on_role_change=self.change_role,
                on_remove=self.confirm_remove
            )
            list_layout.add_widget(card)

    def _update_card_rect(self, instance):
        is_dark = (getattr(ThemeManager(), "theme_style", "Light") == "Dark")
        card_bg = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        border_c = C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
        instance.canvas.before.clear()
        with instance.canvas.before:
            Color(*card_bg)
            RoundedRectangle(pos=instance.pos, size=instance.size, radius=[dp(18)])
            Color(*border_c)
            Line(rounded_rectangle=(instance.x + 0.5, instance.y + 0.5, instance.width - 1, instance.height - 1, dp(18)), width=1.0)

    def change_role(self, user_id, new_label):
        app = App.get_running_app()
        new_role = next((r for lbl, r in ROLE_CHOICES if lbl == new_label), None)
        if not new_role:
            return
        try:
            self.choir_service.update_member_role(
                app.current_choir.id, user_id, new_role, app.current_user.id)
        except Exception as e:
            self._show_error(str(e))
        self.refresh()

    def add_member(self, instance):
        app = App.get_running_app()
        raw = self.add_uuid_field.text.strip()
        if not raw:
            return
        try:
            user = self.user_service.get_user_by_uuid(raw)
            if not user:
                raise ValueError("Aucun utilisateur local trouvé avec cet UUID.")
            self.choir_service.add_member(
                app.current_choir.id, user.id, ROLE_MEMBER, app.current_user.id)
            self.add_uuid_field.text = ""
        except Exception as e:
            self._show_error(str(e))
        self.refresh()

    def confirm_remove(self, user):
        app = App.get_running_app()

        def _remove(*a):
            try:
                self.choir_service.remove_member(app.current_choir.id, user.id, app.current_user.id)
            except Exception as e:
                self._show_error(str(e))
                if self._dialog:
                    self._dialog.dismiss()
                return
            if self._dialog:
                self._dialog.dismiss()
            self.refresh()

        self._dialog = MDDialog(
            MDDialogHeadlineText(text="Retirer le membre ?"),
            MDDialogSupportingText(text=f"Voulez-vous vraiment retirer {user.name} de la chorale ?"),
            MDDialogButtonContainer(
                self._create_dialog_button("Annuler", self._dismiss, "text"),
                self._create_dialog_button("Retirer", _remove, "text"),
            ),
        )
        self._dialog.open()

    def _dismiss(self, *args):
        if self._dialog:
            self._dialog.dismiss()

    def _create_dialog_button(self, text, on_release, style="elevated"):
        btn = MDButton(style=style, on_release=on_release)
        btn.add_widget(MDButtonText(text=text))
        return btn

    def _show_error(self, message):
        self._dialog = MDDialog(
            MDDialogHeadlineText(text="Erreur"),
            MDDialogSupportingText(text=message),
            MDDialogButtonContainer(
                self._create_dialog_button("OK", self._dismiss, "text"),
            ),
        )
        self._dialog.open()

    def go_back(self, *args):
        App.get_running_app().goto_tab("choirs")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
_kv_path = _os.path.join(_os.path.dirname(__file__), "members.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)