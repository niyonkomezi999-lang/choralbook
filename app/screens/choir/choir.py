"""
ChoirScreen — Logique métier et composant ChoirCard
Design System ChoralBook v3 — Material Design 3 Dark Velvet Premium / Light Glass
Kivy 2.3.1 / KivyMD 2.0.0
"""

import zlib
import os as _os
import threading
from kivy.lang import Builder
from kivy.clock import Clock
from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDIconButton, MDButton, MDButtonText
from kivymd.uix.dialog import (
    MDDialog, MDDialogButtonContainer,
    MDDialogHeadlineText, MDDialogSupportingText
)
from kivymd.uix.label import MDLabel, MDIcon
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.relativelayout import RelativeLayout
from kivy.uix.widget import Widget
from kivy.uix.behaviors import ButtonBehavior
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.app import App
from kivy.metrics import dp

from app.services.choir_service import ChoirService
from app.sync.qr import QRManager
from app.sync.choir_invitation import (
    ChoirInviteClient, ChoirInviteServer, validate_choir_invite
)
from app.core.constants import (
    role_label,
    ROLE_ADMIN,
    ROLE_CHOIR_MASTER,
    ROLE_MEMBER,
    can_invite_members,
)
from app.core.app_config import AppConfig
from app.core.choir_manager import CurrentChoirManager
from app.themes.theme_manager import ThemeManager
from app.widgets.card_lifecycle import ThemeBoundCardMixin, clear_layout_cards
from app.widgets.song_card import (
    C_TITLE_LIGHT, C_TITLE_DARK,
    C_TEXT_MUTED_LIGHT, C_TEXT_MUTED_DARK,
    C_CARD_BORDER_LIGHT, C_CARD_BORDER_DARK,
    CATEGORY_DOT_COLORS,
)


class ChoirCard(ThemeBoundCardMixin, ButtonBehavior, BoxLayout):
    """
    Carte de chorale conforme aux spécifications exactes ChoralBook.
    - Hauteur : 74 dp
    - Coins arrondis : 18 dp, Bordure : 1 dp (1.8 dp si active)
    - Carré d'identification : 44 × 44 dp (coins 14 dp)
    - Distances : 12 dp entre carré et texte, zone de 40 dp réservée à droite pour l'indicateur
    - Texte Nom : 15 sp bold
    - Texte Rôle : 13 sp, affiché intégralement sur UNE seule ligne sans découpage.
    """

    def __init__(self, choir, role, is_active=False, on_select=None, **kwargs):
        kwargs.setdefault("orientation", "horizontal")
        kwargs.setdefault("size_hint_y", None)
        kwargs.setdefault("height", dp(74))
        kwargs.setdefault("padding", [dp(14), dp(10), dp(14), dp(10)])
        kwargs.setdefault("spacing", dp(12))
        super().__init__(**kwargs)

        self.choir = choir
        self.role = role
        self.is_active = is_active
        self.on_select_cb = on_select

        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (theme_style == "Dark")

        bg = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        border_c = (124/255, 77/255, 255/255, 0.9) if is_active else (
            C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
        )
        border_w = 1.8 if is_active else 1.0

        with self.canvas.before:
            self._bg_color = Color(*bg)
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(18)])
            self._border_color = Color(*border_c)
            self._border = Line(
                rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(18)),
                width=border_w
            )

        self.bind(pos=self._redraw, size=self._redraw)

        # ── 1. Carré d'identification à gauche (44 × 44 dp, radius 14 dp) ────
        self.av_container = RelativeLayout(
            size_hint=(None, None),
            size=(dp(44), dp(44)),
            pos_hint={"center_y": 0.5}
        )
        initial = (choir.name[0].upper() if choir.name else "C")
        idx = zlib.crc32(choir.name.encode('utf-8')) % len(CATEGORY_DOT_COLORS) if choir.name else 0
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

        # ── 2. Bloc de texte (Nom + Rôle sur 2 lignes distinctes) ────────────
        info_col = BoxLayout(
            orientation="vertical",
            spacing=dp(3),
            size_hint_x=1,
            pos_hint={"center_y": 0.5}
        )

        title_c = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        muted_c = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT

        # Nom de la chorale (15sp semibold)
        self.title_lbl = MDLabel(
            text=choir.name,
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

        # Rôle de l'utilisateur (13sp, couleur secondaire, 1 seule ligne intégrale)
        role_str = role_label(role)
        self.role_lbl = MDLabel(
            text=role_str,
            font_size="13sp",
            bold=False,
            halign="left",
            valign="center",
            theme_text_color="Custom",
            text_color=muted_c,
            shorten=True,
            shorten_from="right",
            size_hint_y=None,
            height=dp(18)
        )
        info_col.add_widget(self.role_lbl)
        self.add_widget(info_col)

        # ── 3. Indicateur d'état à droite (Zone réservée 40 dp) ─────────────
        right_zone = RelativeLayout(
            size_hint=(None, None),
            size=(dp(40), dp(40)),
            pos_hint={"center_y": 0.5}
        )

        if is_active:
            self.chk_box = RelativeLayout(
                size_hint=(None, None),
                size=(dp(30), dp(30)),
                pos_hint={"center_x": 0.5, "center_y": 0.5}
            )
            with self.chk_box.canvas.before:
                Color(124/255, 77/255, 255/255, 1)
                self._chk_rect = RoundedRectangle(pos=(0, 0), size=(dp(30), dp(30)), radius=[dp(15)])

            self.chk_icon = MDIcon(
                icon="check",
                theme_icon_color="Custom",
                icon_color=(1, 1, 1, 1),
                font_size="16sp",
                pos_hint={"center_x": 0.5, "center_y": 0.5}
            )
            self.chk_box.add_widget(self.chk_icon)
            right_zone.add_widget(self.chk_box)
        else:
            self.chev_icon = MDIcon(
                icon="chevron-right",
                theme_icon_color="Custom",
                icon_color=muted_c,
                font_size="22sp",
                pos_hint={"center_x": 0.5, "center_y": 0.5}
            )
            right_zone.add_widget(self.chev_icon)

        self.add_widget(right_zone)

        if on_select:
            self.bind(on_release=lambda *a: on_select(self.choir))

    def _apply_theme(self, value):
        self._on_theme(self, value)

    def _redraw(self, *args):
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size
        self._border.rounded_rectangle = (self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(18))

    def _on_theme(self, instance, value):
        is_dark = (value == "Dark")
        self._bg_color.rgba = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        self._border_color.rgba = (124/255, 77/255, 255/255, 0.9) if self.is_active else (
            C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
        )
        self.title_lbl.text_color = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        muted_c = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT
        self.role_lbl.text_color = muted_c
        if hasattr(self, "chev_icon"):
            self.chev_icon.icon_color = muted_c


class ChoirScreen(MDScreen):
    """
    Écran de gestion des Chorales ChoralBook.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.choir_service = ChoirService()
        self.current_invite_payload = ""
        self.invite_server = None
        self._invite_dialog = None
        self._invite_response = None
        self._join_pending = False

    def open_members(self, instance=None):
        App.get_running_app().open_screen("members")

    def open_scanner(self, instance=None):
        app = App.get_running_app()
        app.qr_scan_callback = lambda payload: self._on_invite_scanned(payload)
        app.qr_scan_return = "choirs"
        app.open_screen("qr_scanner")

    def _on_invite_scanned(self, payload):
        join_field = self.ids.get("join_code_field")
        if join_field:
            join_field.text = payload
        self.join_choir(None)

    def on_pre_enter(self, *args):
        self.refresh_list()
        self.refresh_invite()
        self.refresh_active_banner()
        CurrentChoirManager().bind(on_choir_changed=self._on_choir_changed)

    def on_leave(self, *args):
        if self.invite_server:
            self.invite_server.stop()
            self.invite_server = None
        if self._invite_response:
            self._invite_response(False)
            self._invite_response = None
        if self._invite_dialog:
            self._invite_dialog.dismiss()
            self._invite_dialog = None
        CurrentChoirManager().unbind(on_choir_changed=self._on_choir_changed)

    def _on_choir_changed(self, manager, choir):
        self.refresh_list()
        self.refresh_invite()
        self.refresh_active_banner()

    def refresh_active_banner(self):
        app = App.get_running_app()
        lbl_name = self.ids.get("active_choir_name_lbl")
        lbl_role = self.ids.get("active_choir_role_lbl")
        if not lbl_name:
            return

        if app.current_choir and app.current_user:
            role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
            lbl_name.text = app.current_choir.name
            if lbl_role:
                lbl_role.text = f"Votre rôle : {role_label(role)}"
        else:
            user_choirs = (
                self.choir_service.list_user_choirs(app.current_user.id)
                if app.current_user else []
            )
            if user_choirs:
                lbl_name.text = "Aucune chorale active"
                if lbl_role:
                    lbl_role.text = "Sélectionnez une chorale ci-dessous"
            else:
                lbl_name.text = "Aucune chorale"
                if lbl_role:
                    lbl_role.text = "Créez une nouvelle chorale ci-dessous"

    def refresh_invite(self):
        app = App.get_running_app()
        invite_card = self.ids.get("invite_card")
        if not invite_card:
            return
        if not app.current_choir or not app.current_user:
            if self.invite_server:
                self.invite_server.stop()
                self.invite_server = None
            self._set_invite_idle(
                "Sélectionnez une chorale pour inviter un membre."
            )
            invite_card.opacity = 0
            invite_card.disabled = True
            return

        role = self.choir_service.get_user_role(
            app.current_choir.id, app.current_user.id
        )
        if not can_invite_members(role):
            if self.invite_server:
                self.invite_server.stop()
                self.invite_server = None
            self._set_invite_idle(
                "Seuls les administrateurs et chefs de chœur peuvent inviter."
            )
            invite_card.opacity = 0
            invite_card.disabled = True
            return

        invite_card.opacity = 1
        invite_card.disabled = False
        if self.invite_server and self.invite_server.is_alive():
            if self.invite_server.choir_id == app.current_choir.id:
                return
            self.invite_server.stop()
            self.invite_server = None
        if self.invite_server:
            self.invite_server.stop()
            self.invite_server = None
        self._set_invite_idle(
            "Cliquez sur Inviter pour générer un code temporaire."
        )

    def start_invite(self, instance=None):
        app = App.get_running_app()
        if not app.current_choir or not app.current_user:
            return
        role = self.choir_service.get_user_role(
            app.current_choir.id, app.current_user.id
        )
        if not can_invite_members(role):
            self._set_invite_idle(
                "Vous n'avez pas le droit d'inviter un membre."
            )
            return
        if self.invite_server and self.invite_server.is_alive():
            return

        self._set_invite_starting()
        try:
            server = ChoirInviteServer(
                choir_id=app.current_choir.id,
                user_id=app.current_user.id,
                device_uuid=app.local_device_uuid,
                on_ready=lambda payload: self._on_invite_server_ready(
                    server, payload
                ),
                on_peer_request=self._request_invite_approval,
                on_error=lambda message: self._on_invite_server_error(
                    server, message
                ),
                on_joined=lambda user: self._on_invited_member(server, user)
            )
            self.invite_server = server
            server.start()
        except Exception as exc:
            self.invite_server = None
            self._set_invite_idle(f"Invitation indisponible : {exc}")

    def _set_invite_starting(self):
        self.current_invite_payload = ""
        invite_qr = self.ids.get("invite_qr")
        status = self.ids.get("invite_status_lbl")
        invite_btn = self.ids.get("invite_btn")
        copy_btn = self.ids.get("copy_btn")
        if invite_qr:
            invite_qr.texture = None
            invite_qr.opacity = 0
        if invite_btn:
            invite_btn.opacity = 0
            invite_btn.disabled = True
        if copy_btn:
            copy_btn.opacity = 0
            copy_btn.disabled = True
        if status:
            status.text = "Préparation de l'invitation hors ligne..."

    def _set_invite_idle(self, message):
        self.current_invite_payload = ""
        invite_qr = self.ids.get("invite_qr")
        status = self.ids.get("invite_status_lbl")
        invite_btn = self.ids.get("invite_btn")
        copy_btn = self.ids.get("copy_btn")
        if invite_qr:
            invite_qr.texture = None
            invite_qr.opacity = 0
        if invite_btn:
            invite_btn.opacity = 1
            invite_btn.disabled = False
        if copy_btn:
            copy_btn.opacity = 0
            copy_btn.disabled = True
        if status:
            status.text = message

    def _set_invite_ready(self, payload):
        self.current_invite_payload = payload
        invite_qr = self.ids.get("invite_qr")
        status = self.ids.get("invite_status_lbl")
        invite_btn = self.ids.get("invite_btn")
        copy_btn = self.ids.get("copy_btn")
        if invite_qr:
            invite_qr.source = ""
            invite_qr.texture = QRManager.render_qr_texture(payload)
            invite_qr.opacity = 1 if invite_qr.texture is not None else 0
        if invite_btn:
            invite_btn.opacity = 0
            invite_btn.disabled = True
        if copy_btn:
            copy_btn.opacity = 1
            copy_btn.disabled = False
        if status:
            status.text = (
                "Invitation temporaire prête. Le téléphone hôte devra "
                "approuver chaque demande."
            )

    def _on_invite_server_ready(self, server, payload):
        def update(_dt):
            app = App.get_running_app()
            if (
                server is not self.invite_server
                or not app.current_choir
                or server.choir_id != app.current_choir.id
            ):
                server.stop()
                return
            self._set_invite_ready(payload)

        Clock.schedule_once(update, 0)

    def _on_invite_server_error(self, server, message):
        def update(_dt):
            if server is not self.invite_server:
                return
            self.invite_server = None
            if "expir" in message.lower():
                self._set_invite_idle(
                    "Invitation expirée. Cliquez sur Inviter pour en créer une nouvelle."
                )
            else:
                self._set_invite_idle(f"Invitation indisponible : {message}")

        Clock.schedule_once(update, 0)

    def _on_invited_member(self, server, user):
        def update(_dt):
            if server is not self.invite_server:
                return
            self.invite_server = None
            self._set_invite_idle(f"{user.name} a rejoint la chorale.")
            self.refresh_list()
            self.refresh_active_banner()

        Clock.schedule_once(update, 0)

    def _request_invite_approval(self, user_name, user_uuid, respond):
        def show_dialog(_dt):
            if not self.manager or self.manager.current != self.name:
                respond(False)
                return

            def finish(accepted, *_args):
                if self._invite_dialog:
                    self._invite_dialog.dismiss()
                    self._invite_dialog = None
                self._invite_response = None
                respond(accepted)

            def make_button(text, accepted):
                button = MDButton(
                    style="text",
                    on_release=lambda *_: finish(accepted)
                )
                button.add_widget(MDButtonText(text=text))
                return button

            self._invite_response = respond
            self._invite_dialog = MDDialog(
                MDDialogHeadlineText(text="Autoriser l'adhésion ?"),
                MDDialogSupportingText(
                    text=f"{user_name} ({user_uuid}) souhaite rejoindre "
                    "cette chorale."
                ),
                MDDialogButtonContainer(
                    make_button("Refuser", False),
                    make_button("Autoriser", True),
                ),
            )
            self._invite_dialog.open()
            Clock.schedule_once(lambda _delay: finish(False), 24)

        Clock.schedule_once(show_dialog, 0)

    def copy_invite(self, instance=None):
        payload = getattr(self, "current_invite_payload", "")
        if payload:
            Clipboard.copy(payload)
        else:
            status = self.ids.get("invite_status_lbl")
            if status:
                status.text = "Attendez que l'invitation hors ligne soit prête."

    def refresh_list(self):
        choirs_layout = self.ids.get("choirs_layout")
        if not choirs_layout:
            return
        clear_layout_cards(choirs_layout)
        app = App.get_running_app()
        if not (app and app.current_user):
            return

        choirs = self.choir_service.list_user_choirs(app.current_user.id)
        if not choirs:
            no_choir_lbl = MDLabel(
                text="Aucune chorale enregistrée.\nCréez votre première chorale ci-dessous pour démarrer !",
                font_size="14sp",
                halign="center",
                valign="center",
                theme_text_color="Custom",
                text_color=C_TEXT_MUTED_DARK if getattr(ThemeManager(), "theme_style", "Light") == "Dark" else C_TEXT_MUTED_LIGHT,
                size_hint_y=None,
                height=dp(60)
            )
            choirs_layout.add_widget(no_choir_lbl)
            return

        for choir in choirs:
            role = self.choir_service.get_user_role(choir.id, app.current_user.id)
            is_active = bool(app.current_choir and app.current_choir.id == choir.id)

            card = ChoirCard(
                choir=choir,
                role=role,
                is_active=is_active,
                on_select=self.select_choir
            )
            choirs_layout.add_widget(card)

    def select_choir(self, choir):
        app = App.get_running_app()
        app.current_choir = choir
        # AppConfig.set_active_choir_uuid() est appelé à l'intérieur de CurrentChoirManager.set_choir()
        self.refresh_list()
        self.refresh_invite()
        self.refresh_active_banner()

    def create_choir(self, instance=None):
        app = App.get_running_app()
        name_field = self.ids.get("choir_name_field")
        if not name_field:
            return
        name = name_field.text.strip()
        if not name:
            name_field.text = ""
            name_field.hint_text = "Nom requis *"
            return
        try:
            new_choir = self.choir_service.create_choir(name, owner_id=app.current_user.id)
            app.current_choir = new_choir
            # AppConfig.set_active_choir_uuid() est appelé à l'intérieur de CurrentChoirManager.set_choir()
            name_field.text = ""
            self.refresh_list()
            self.refresh_invite()
            self.refresh_active_banner()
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
        if data.get("type") == "CHOIR_INVITE" and data.get("version") == 2:
            if self._join_pending:
                join_field.text = "Une demande d'adhésion est déjà en cours."
                return
            try:
                invitation = validate_choir_invite(data)
            except ValueError as exc:
                join_field.text = str(exc)
                return
            self._join_pending = True
            join_field.text = "Connexion à l'hôte..."

            def join_in_background():
                try:
                    choir = ChoirInviteClient(
                        invitation, app.current_user, app.local_device_uuid
                    ).join()
                except Exception as exc:
                    Clock.schedule_once(
                        lambda _dt, error=str(exc): self._finish_invite_join(
                            error=error
                        ),
                        0
                    )
                else:
                    Clock.schedule_once(
                        lambda _dt: self._finish_invite_join(choir=choir), 0
                    )

            threading.Thread(target=join_in_background, daemon=True).start()
            return
        try:
            self.choir_service.join_choir(uuid_str, app.current_user.id)
            join_field.text = ""
            self.refresh_list()
            self.refresh_invite()
            self.refresh_active_banner()
        except Exception as e:
            join_field.text = f"Erreur: {e}"

    def _finish_invite_join(self, choir=None, error=None):
        self._join_pending = False
        join_field = self.ids.get("join_code_field")
        if error:
            if join_field:
                join_field.text = f"Erreur d'adhésion : {error}"
            return
        if choir is None:
            if join_field:
                join_field.text = "La chorale reçue est invalide."
            return
        app = App.get_running_app()
        app.current_choir = choir
        if join_field:
            join_field.text = ""
        self.refresh_list()
        self.refresh_invite()
        self.refresh_active_banner()

    @property
    def join_code_field(self):
        return self.ids.get("join_code_field")


# ── Chargement automatique du fichier KV (design séparé) ──────────────────────
_kv_path = _os.path.join(_os.path.dirname(__file__), "choir.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)