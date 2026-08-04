"""
ChoirScreen — Logique métier uniquement
Design séparé dans choir.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/choir/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDIconButton, MDButtonText
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.core.clipboard import Clipboard
from kivy.app import App
from kivy.metrics import dp
from app.services.choir_service import ChoirService
from app.sync.qr import QRManager
from app.core.constants import role_label
from app.core.app_config import AppConfig


class ChoirScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.choir_service = ChoirService()

    def open_members(self, instance=None):
        App.get_running_app().open_screen("members")

    def open_scanner(self, instance=None):
        app = App.get_running_app()
        app.qr_scan_callback = lambda payload: self._on_invite_scanned(payload)
        app.qr_scan_return = "choirs"
        app.open_screen("qr_scanner")

    def _on_invite_scanned(self, payload):
        self.join_code_field.text = payload
        self.join_choir(None)

    def on_pre_enter(self, *args):
        self.refresh_list()
        self.refresh_invite()

    def refresh_invite(self):
        app = App.get_running_app()
        invite_card = self.ids.get("invite_card")
        invite_payload = self.ids.get("invite_payload")
        invite_qr = self.ids.get("invite_qr")
        if not invite_card:
            return
        if app.current_choir:
            payload = QRManager.generate_choir_invite(app.current_choir.uuid)
            if invite_payload:
                invite_payload.text = payload
            qr_path = QRManager.render_qr_tempfile(payload)
            if qr_path and invite_qr:
                invite_qr.source = qr_path
                invite_qr.reload()
            invite_card.opacity = 1
            invite_card.disabled = False
        else:
            if invite_payload:
                invite_payload.text = ""
            if invite_qr:
                invite_qr.source = ""
            invite_card.opacity = 0
            invite_card.disabled = True

    def copy_invite(self, instance=None):
        invite_payload = self.ids.get("invite_payload")
        if invite_payload and invite_payload.text:
            Clipboard.copy(invite_payload.text)

    def refresh_list(self):
        choirs_layout = self.ids.get("choirs_layout")
        if not choirs_layout:
            return
        choirs_layout.clear_widgets()
        app = App.get_running_app()

        choirs = self.choir_service.list_user_choirs(app.current_user.id)
        for choir in choirs:
            role = self.choir_service.get_user_role(choir.id, app.current_user.id)
            is_active = app.current_choir and app.current_choir.id == choir.id

            card = MDCard(
                orientation="horizontal",
                spacing=dp(10),
                padding=dp(10),
                size_hint_y=None,
                height=dp(70),
                radius=[dp(8), dp(8), dp(8), dp(8)],
                elevation=2,
                ripple_behavior=True
            )
            # Clicking card selects it as active choir
            card.bind(on_release=lambda x, c=choir: self.select_choir(c))

            # Highlight active choir
            if is_active:
                card.md_bg_color = (0.9, 0.95, 1, 1)

            info_layout = BoxLayout(orientation="vertical")
            title_lbl = MDLabel(text=choir.name, font_style="Title", role="medium", bold=True)
            role_lbl = MDLabel(text=f"Rôle: {role_label(role)}", font_style="Label", theme_text_color="Hint")
            info_layout.add_widget(title_lbl)
            info_layout.add_widget(role_lbl)

            card.add_widget(info_layout)

            # If active, display check icon
            if is_active:
                check_icon = MDIconButton(icon="check-circle", theme_icon_color="Custom", icon_color=(0.2, 0.8, 0.5, 1))
                card.add_widget(check_icon)

            choirs_layout.add_widget(card)

    def select_choir(self, choir):
        app = App.get_running_app()
        app.current_choir = choir
        AppConfig.set_active_choir_uuid(choir.uuid)
        self.refresh_list()

    def create_choir(self, instance=None):
        app = App.get_running_app()
        name_field = self.ids.get("choir_name_field")
        if not name_field:
            return
        name = name_field.text.strip()
        if not name:
            name_field.text = "Nom requis"
            return
        try:
            new_choir = self.choir_service.create_choir(name, owner_id=app.current_user.id)
            app.current_choir = new_choir
            AppConfig.set_active_choir_uuid(new_choir.uuid)
            name_field.text = ""
            self.refresh_list()
        except Exception as e:
            name_field.text = f"Erreur: {e}"

    def join_choir(self, instance=None):
        app = App.get_running_app()
        join_field = self.ids.get("join_code_field")
        if not join_field:
            return
        raw = join_field.text.strip()
        if not raw:
            return
        data = QRManager.parse_sync_payload(raw)
        if data is None:
            join_field.text = "Code invalide"
            return
        if QRManager.is_expired(data):
            join_field.text = "Code expiré"
            return
        uuid_str = data.get("choir_uuid")
        if not uuid_str:
            join_field.text = "Code invalide"
            return
        try:
            self.choir_service.join_choir(uuid_str, app.current_user.id)
            join_field.text = ""
            self.refresh_list()
        except Exception as e:
            join_field.text = f"Erreur: {e}"

    @property
    def join_code_field(self):
        return self.ids.get("join_code_field")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "choir.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)