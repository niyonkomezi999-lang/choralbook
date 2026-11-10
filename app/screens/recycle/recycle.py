"""
RecycleScreen — Corbeille : restauration et suppression définitive
Design séparé dans recycle.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/recycle/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.utils import get_color_from_hex
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER
from app.core.choir_manager import CurrentChoirManager


class RecycleScreen(MDScreen):
    """Corbeille : restauration et suppression définitive (Doc 5 §16, RM070/072)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self._button_width_ratios = {}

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
        list_layout.clear_widgets()
        self._button_width_ratios.clear()
        app = App.get_running_app()
        if not app.current_choir:
            return
        role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
        can_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]
        can_admin = role == ROLE_ADMIN

        purge_old_btn = self.ids.get("purge_old_btn")
        if purge_old_btn:
            purge_old_btn.disabled = not can_admin
        empty_btn = self.ids.get("empty_btn")
        if empty_btn:
            empty_btn.disabled = not can_admin

        items = self.song_service.get_recycle_bin_songs(app.current_choir.id)
        if not items:
            self._add_empty_state(list_layout)
            return

        list_layout.add_widget(self._make_label(
            "Chants supprimés",
            font_size="18sp",
            bold=True,
            color=self._colors()["title"],
            height=dp(28),
        ))
        list_layout.add_widget(self._make_label(
            "Vous pouvez restaurer un chant ou le supprimer définitivement.",
            font_size="12sp",
            color=self._colors()["muted"],
            height=dp(36),
        ))

        for item in items:
            song = item["song"]
            colors = self._colors()
            card = MDCard(
                orientation="vertical",
                spacing=dp(10),
                padding=[dp(14), dp(12), dp(14), dp(12)],
                size_hint=(1, None),
                height=dp(1),
                radius=[dp(18)],
                elevation=0,
                md_bg_color=colors["card"],
            )
            card.bind(minimum_height=card.setter("height"))
            card.add_widget(self._make_label(
                f"{song.number:03d}  {song.title}",
                font_size="15sp",
                bold=True,
                color=colors["title"],
                height=dp(24),
            ))
            who = item.get("deleted_by_name") or "?"
            card.add_widget(self._make_label(
                f"Supprimé le {item['deleted_at']} · {who}",
                font_size="12sp",
                color=colors["muted"],
                height=dp(22),
            ))

            btn_box = BoxLayout(
                orientation="horizontal",
                spacing=dp(10),
                size_hint_y=None,
                height=dp(44),
            )
            if can_write:
                btn_box.add_widget(self._make_action_button(
                    "Restaurer",
                    lambda x, u=song.uuid: self.do_restore(u),
                    colors["accent"],
                    width_ratio=0.44 if can_admin else 1,
                ))
            if can_admin:
                btn_box.add_widget(self._make_action_button(
                    "Supprimer définitivement",
                    lambda x, u=song.uuid: self.do_purge(u),
                    colors["danger"],
                    width_ratio=0.56 if can_write else 1,
                ))
            if btn_box.children:
                card.add_widget(btn_box)
                btn_box.bind(width=self._layout_action_buttons)
            list_layout.add_widget(card)

    @staticmethod
    def _colors():
        is_dark = App.get_running_app().theme_cls.theme_style == "Dark"
        return {
            "title": get_color_from_hex("#F4F4F5" if is_dark else "#0F172A"),
            "text": get_color_from_hex("#C4C8D4" if is_dark else "#475569"),
            "muted": get_color_from_hex("#8A93A8" if is_dark else "#64748B"),
            "card": get_color_from_hex("#12141D" if is_dark else "#FFFFFF"),
            "accent": get_color_from_hex("#7C4DFF"),
            "danger": get_color_from_hex("#DC2626" if not is_dark else "#F87171"),
        }

    @staticmethod
    def _make_label(text, font_size, color, height, bold=False):
        label = MDLabel(
            text=text,
            size_hint_y=None,
            height=height,
            font_size=font_size,
            bold=bold,
            theme_text_color="Custom",
            text_color=color,
            halign="left",
            valign="middle",
        )
        label.bind(width=RecycleScreen._set_label_text_width)
        label.bind(texture_size=RecycleScreen._fit_label_height)
        return label

    @staticmethod
    def _set_label_text_width(label, width):
        label.text_size = (width, None)

    @staticmethod
    def _fit_label_height(label, texture_size):
        label.height = max(dp(22), texture_size[1] + dp(4))

    def _make_action_button(self, text, callback, text_color, width_ratio):
        button = MDButton(
            style="elevated",
            size_hint=(None, None),
            height=dp(40),
            theme_width="Custom",
            on_release=callback,
        )
        button.add_widget(MDButtonText(
            text=text,
            font_size="12sp",
            text_color=text_color,
        ))
        self._button_width_ratios[button] = width_ratio
        self.center_button_text(button)
        button.bind(parent=self._size_action_button)
        return button

    @staticmethod
    def _center_button_text(button, *_args):
        label = getattr(button, "_button_text", None)
        if label:
            label.x = (button.width - label.width) / 2

    def center_button_text(self, button, *_args):
        button.bind(width=self._center_button_text)
        Clock.schedule_once(
            lambda _dt: self._center_button_text(button), 0.21
        )

    def _size_action_button(self, button, parent):
        if parent:
            button.width = max(
                dp(96),
                (parent.width - parent.spacing)
                * self._button_width_ratios.get(button, 1),
            )
            self._center_button_text(button)

    def _layout_action_buttons(self, button_box, width):
        if len(button_box.children) == 2 and width < dp(340):
            button_box.orientation = "vertical"
            button_box.height = dp(92)
            for button in button_box.children:
                self._button_width_ratios[button] = 1
                button.width = max(dp(96), width)
        else:
            button_box.orientation = "horizontal"
            button_box.height = dp(44)
            buttons = list(reversed(button_box.children))
            if len(buttons) == 2:
                self._button_width_ratios[buttons[0]] = 0.44
                self._button_width_ratios[buttons[1]] = 0.56
            for button in buttons:
                self._size_action_button(button, button_box)

    def _add_empty_state(self, list_layout):
        colors = self._colors()
        card = MDCard(
            orientation="vertical",
            spacing=dp(8),
            padding=[dp(16), dp(16), dp(16), dp(16)],
            size_hint=(1, None),
            height=dp(1),
            radius=[dp(18)],
            elevation=0,
            md_bg_color=colors["card"],
        )
        card.bind(minimum_height=card.setter("height"))
        card.add_widget(self._make_label(
            "Votre corbeille est vide",
            font_size="16sp",
            bold=True,
            color=colors["title"],
            height=dp(28),
        ))
        card.add_widget(self._make_label(
            "Les chants supprimés apparaîtront ici. Vous pourrez alors les restaurer ou les supprimer définitivement.",
            font_size="13sp",
            color=colors["muted"],
            height=dp(52),
        ))
        list_layout.add_widget(card)

    def do_restore(self, song_uuid):
        app = App.get_running_app()
        self.song_service.restore_song(song_uuid, app.current_user.id)
        self.refresh()

    def do_purge(self, song_uuid):
        app = App.get_running_app()
        list_layout = self.ids.get("list_layout")
        try:
            self.song_service.permanently_delete_song(app.current_choir.id, song_uuid, app.current_user.id)
        except Exception as e:
            if list_layout:
                list_layout.add_widget(MDLabel(text=f"Erreur: {e}", theme_text_color="Error"))
        self.refresh()

    def do_purge_old(self, *args):
        app = App.get_running_app()
        list_layout = self.ids.get("list_layout")
        try:
            count = self.song_service.purge_recycle_bin(app.current_choir.id, app.current_user.id, days_old=30)
            self.refresh()
            if count and list_layout:
                list_layout.add_widget(MDLabel(text=f"{count} chant(s) purgé(s)."))
        except Exception as e:
            if list_layout:
                list_layout.add_widget(MDLabel(text=f"Erreur: {e}", theme_text_color="Error"))

    def do_empty(self, *args):
        app = App.get_running_app()
        list_layout = self.ids.get("list_layout")
        try:
            count = self.song_service.empty_recycle_bin_completely(app.current_choir.id, app.current_user.id)
            self.refresh()
            if list_layout:
                list_layout.add_widget(MDLabel(text=f"{count} chant(s) supprimé(s) définitivement."))
        except Exception as e:
            if list_layout:
                list_layout.add_widget(MDLabel(text=f"Erreur: {e}", theme_text_color="Error"))

    def go_back(self, *args):
        App.get_running_app().goto_tab("settings")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "recycle.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)