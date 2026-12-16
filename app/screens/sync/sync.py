"""
SyncScreen — Logique métier et contrôleur d'interface
Conforme au Design System ChoralBook v3 (Light Glass & Dark Velvet)
Design séparé dans sync.kv (Doc 10 §5 / Doc 5 §13-14 / Doc 6 §6)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
"""

import os
import threading
from datetime import datetime
from kivy.lang import Builder
from kivy.utils import platform
from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText, MDIconButton
from kivymd.uix.label import MDLabel, MDIcon
from kivymd.uix.dialog import (
    MDDialog, MDDialogButtonContainer, MDDialogContentContainer,
    MDDialogHeadlineText, MDDialogSupportingText
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.properties import BooleanProperty, StringProperty
from kivy.core.clipboard import Clipboard
from kivy.app import App
from kivy.metrics import dp
from kivy.clock import Clock
from kivy.factory import Factory

from app.themes.theme_manager import ThemeManager
from app.widgets.song_card import (
    C_TITLE_LIGHT, C_TITLE_DARK,
    C_TEXT_MUTED_LIGHT, C_TEXT_MUTED_DARK,
    C_CARD_BORDER_LIGHT, C_CARD_BORDER_DARK,
)
from app.sync.qr import QRManager
from app.sync.connection import SyncServer, SyncClient
from app.sync.conflict import ConflictManager
from app.sync.signatures import DeviceKeyStore
from app.services.song_service import SongService
from app.sync.transport import BluetoothTransport, HybridTransport, TcpTransport
from app.sync.wifi_direct import (
    WifiDirectLocationDisabledError, WifiDirectManager
)


_WIFI_DIRECT_PERMISSIONS = (
    "android.permission.ACCESS_FINE_LOCATION",
    "android.permission.NEARBY_WIFI_DEVICES",
)
_BLUETOOTH_PERMISSIONS = (
    "android.permission.BLUETOOTH_CONNECT",
)


def _permissions_for_api(permissions, api_level):
    return [
        permission for permission in permissions
        if (
            not permission.endswith("NEARBY_WIFI_DEVICES") or api_level >= 33
        ) and (
            not permission.endswith("ACCESS_FINE_LOCATION") or api_level < 33
        ) and (
            not permission.endswith("BLUETOOTH_CONNECT") or api_level >= 31
        )
    ]


# Couleurs des onglets
_TAB_ACTIVE_BG = (124/255, 77/255, 255/255, 1)   # Violet ChoralBook #7C4DFF
_TAB_ACTIVE_TEXT = (1, 1, 1, 1)                    # Blanc pur
_TAB_INACTIVE_BG_LIGHT = (241/255, 245/255, 249/255, 1)
_TAB_INACTIVE_BG_DARK = (26/255, 29/255, 43/255, 1)


class SyncTabButton(Button):
    """Bouton d'onglet stylisé avec fond arrondi dynamique ChoralBook."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        with self.canvas.before:
            self._bg_color = Color(0, 0, 0, 0)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(pos=self._update_rect, size=self._update_rect)

    def _update_rect(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def set_active(self, active, is_dark):
        if active:
            self._bg_color.rgba = _TAB_ACTIVE_BG
            self.color = _TAB_ACTIVE_TEXT
        else:
            inactive_bg = _TAB_INACTIVE_BG_DARK if is_dark else _TAB_INACTIVE_BG_LIGHT
            inactive_text = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT
            self._bg_color.rgba = inactive_bg
            self.color = inactive_text


Factory.register("SyncTabButton", cls=SyncTabButton)


class SyncTabContent(BoxLayout):
    """
    Conteneur d'onglet pour la synchronisation (Serveur ou Client).
    Bloque strictement la propagation des événements tactiles lorsque l'onglet est inactif,
    masqué ou de hauteur nulle, évitant que des widgets masqués ou réduits à 0px (comme le
    bouton Scanner de l'onglet Client) n'interceptent les clics des boutons de l'hôte.
    """
    is_active = BooleanProperty(False)

    def on_touch_down(self, touch):
        if not self.is_active or self.opacity == 0 or self.height <= 0:
            return False
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if not self.is_active or self.opacity == 0 or self.height <= 0:
            return False
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if not self.is_active or self.opacity == 0 or self.height <= 0:
            return False
        return super().on_touch_up(touch)


Factory.register("SyncTabContent", cls=SyncTabContent)


# ── Couleurs du bouton action ─────────────────────────────────────────────────
_BTN_ACTIVE_BG   = (124/255, 77/255, 255/255, 1)   # #7C4DFF Violet ChoralBook
_BTN_STOP_BG     = (239/255, 68/255, 68/255, 1)    # #EF4444 Rouge stop
_BTN_TEXT        = (1, 1, 1, 1)


class SyncActionButton(Button):
    """
    Bouton d'action principal (Démarrer / Arrêter le Serveur).
    Conserve le traitement tactile natif de Kivy pour distinguer appui et défilement.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = _BTN_TEXT
        self.font_size = "14sp"
        self.bold = True
        self.size_hint = (1, None)
        self.height = dp(46)
        self._mode_color = _BTN_ACTIVE_BG

        with self.canvas.before:
            self._bg_color = Color(*_BTN_ACTIVE_BG)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
        self.bind(pos=self._update_rect, size=self._update_rect, state=self._update_button_state)

    def _update_rect(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def _update_button_state(self, *args):
        intensity = 0.9 if self.state == "down" else 1
        color = tuple(channel * intensity for channel in self._mode_color[:3])
        self._bg_color.rgba = color + (self._mode_color[3],)

    def set_mode(self, running: bool):
        """Bascule visuellement entre 'Démarrer' et 'Arrêter'."""
        if running:
            self._mode_color = _BTN_STOP_BG
            self.text = "Arrêter"
        else:
            self._mode_color = _BTN_ACTIVE_BG
            self.text = "Démarrer"
        self._update_button_state()

    def set_starting(self):
        self._mode_color = _BTN_ACTIVE_BG
        self.text = "Préparation..."
        self._update_button_state()

Factory.register("SyncActionButton", cls=SyncActionButton)


class SyncOutlineButton(Button):
    """
    Bouton au style 'outlined' violet avec bordure arrondie,
    utilisant Button natif Kivy pour fonctionner parfaitement dans un ScrollView.
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.color = (124/255, 77/255, 255/255, 1)
        self.font_size = "13sp"
        self.bold = True
        self.size_hint = (1, None)
        self.height = dp(40)

        with self.canvas.before:
            self._border_color = Color(124/255, 77/255, 255/255, 1)
            self._line = Line(
                rounded_rectangle=(self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(12)),
                width=1.0
            )
        self.bind(
            pos=self._update_rect,
            size=self._update_rect,
            disabled=self._update_disabled_style,
        )
        self._theme_manager = ThemeManager()
        self._theme_manager.bind(theme_style=self._on_theme_change)
        self._update_disabled_style()

    def _update_rect(self, *args):
        self._line.rounded_rectangle = (
            self.x + 0.5, self.y + 0.5, self.width - 1, self.height - 1, dp(12)
        )

    def _on_theme_change(self, *_args):
        self._update_disabled_style()

    def _update_disabled_style(self, *args):
        if self.disabled:
            color = (
                C_TEXT_MUTED_DARK
                if self._theme_manager.theme_style == "Dark"
                else C_TEXT_MUTED_LIGHT
            )
        else:
            color = (124/255, 77/255, 255/255, 1)
        self.color = color
        self.disabled_color = color
        self._border_color.rgba = color

    def on_parent(self, _instance, parent):
        if parent is None and hasattr(self, "_theme_manager"):
            self._theme_manager.unbind(theme_style=self._on_theme_change)


Factory.register("SyncOutlineButton", cls=SyncOutlineButton)


class SyncScreen(MDScreen):
    current_tab = StringProperty("host")
    host_starting = BooleanProperty(False)
    client_connecting = BooleanProperty(False)
    client_selecting_peer = BooleanProperty(False)
    session_ready = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.conflict_mgr = ConflictManager()
        self.song_service = SongService()
        self.server_thread = None
        self.client_thread = None
        self._qr_texture = None
        self._qr_expiry_event = None
        self._peer_dialog = None
        self._connection_dialog = None
        self._radio_manager = None

        # Écouter les changements de thème
        ThemeManager().bind(theme_style=self._on_theme)

    def _apply_qr_texture(self, texture):
        """Affiche la texture QR en mémoire ou réinitialise le placeholder."""
        qr_img = self.ids.get("qr_img")
        qr_placeholder = self.ids.get("qr_placeholder")
        if texture is not None:
            if qr_img:
                qr_img.source = ""
                qr_img.texture = texture
                qr_img.opacity = 1
            if qr_placeholder:
                qr_placeholder.opacity = 0
        else:
            if qr_img:
                qr_img.source = ""
                qr_img.texture = None
                qr_img.opacity = 0
            if qr_placeholder:
                qr_placeholder.opacity = 1

    def on_pre_enter(self, *args):
        self._update_header_info()
        self._update_tab_buttons()
        self.refresh_conflicts()
        Clock.schedule_once(self._scroll_content_to_top, 0)

        if self.session_ready:
            payload_lbl = self.ids.get("payload_lbl")
            session = QRManager.parse_sync_payload(payload_lbl.text) if payload_lbl else None
            if not session or QRManager.is_expired(session):
                self._clear_qr_expiry()
                self.session_ready = False
                self._qr_texture = None
            elif self._qr_expiry_event is None:
                self._schedule_qr_expiry(session)

        # Restaurer l'affichage du QR si déjà généré
        self._apply_qr_texture(self._qr_texture if self.session_ready else None)

    def _on_theme(self, instance, value):
        self._update_tab_buttons()
        self.refresh_conflicts()

    def _update_header_info(self):
        app = App.get_running_app()
        ip_lbl = self.ids.get("ip_lbl")
        host_instruction_lbl = self.ids.get("host_instruction_lbl")
        client_instruction_lbl = self.ids.get("client_instruction_lbl")
        if ip_lbl:
            if platform == "android":
                ip_lbl.text = "Wi-Fi Direct prioritaire · Bluetooth de secours"
            else:
                ip_lbl.text = f"Mon IP locale: {QRManager.get_local_ip()}"
        if host_instruction_lbl:
            if platform == "android":
                host_instruction_lbl.text = (
                    "Démarrez une session Wi-Fi Direct. Les membres proches "
                    "scannent le QR Code puis sélectionnent votre téléphone."
                )
            else:
                host_instruction_lbl.text = (
                    "Démarrez une session sur le réseau Wi-Fi local. Les membres "
                    "scannent le QR Code pour se connecter à cette adresse IP."
                )
        if client_instruction_lbl:
            if platform == "android":
                client_instruction_lbl.text = (
                    "Scannez le QR Code de l'hôte. Wi-Fi Direct est prioritaire ; "
                    "le Bluetooth de secours nécessite un appairage Android préalable."
                )
            else:
                client_instruction_lbl.text = (
                    "Scannez le QR Code de l'hôte ou collez son code de session. "
                    "Les deux appareils doivent être sur le même réseau Wi-Fi local."
                )

        choir_lbl = self.ids.get("choir_name_lbl")
        if choir_lbl:
            if app and app.current_choir:
                choir_lbl.text = app.current_choir.name
            else:
                choir_lbl.text = "Aucune chorale active"

    def show_host_tab(self):
        self.current_tab = "host"
        self._update_tab_buttons()
        Clock.schedule_once(self._scroll_content_to_top, 0)

    def show_client_tab(self):
        self.current_tab = "client"
        self._update_tab_buttons()
        Clock.schedule_once(self._scroll_content_to_top, 0)

    def _scroll_content_to_top(self, _dt):
        content_scroll = self.ids.get("content_scroll")
        if content_scroll:
            content_scroll.scroll_y = 1

    def _update_tab_buttons(self):
        btn_host = self.ids.get("btn_host")
        btn_client = self.ids.get("btn_client")
        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (theme_style == "Dark")
        if btn_host:
            btn_host.set_active(self.current_tab == "host", is_dark)
        if btn_client:
            btn_client.set_active(self.current_tab == "client", is_dark)

    def _make_payload(
        self, app, transport="tcp", ip=None, device_name=None, fallbacks=None
    ):
        return QRManager.generate_sync_payload(
            choir_uuid=app.current_choir.uuid,
            device_uuid=app.local_device_uuid,
            transport=transport,
            ip=ip,
            device_name=device_name,
            fallbacks=fallbacks,
            signing_identity=DeviceKeyStore().get_or_create(
                app.current_user.id, app.local_device_uuid
            )
        )

    def _request_permissions(self, permissions, callback):
        if platform != "android":
            callback(True)
            return
        try:
            from android.permissions import check_permission, request_permissions
        except ImportError as exc:
            self._set_error(f"Gestion des permissions Android indisponible : {exc}")
            callback(False)
            return

        try:
            from jnius import autoclass
            api_level = int(autoclass("android.os.Build$VERSION").SDK_INT)
        except ImportError as exc:
            self._set_error(f"Impossible de lire la version Android : {exc}")
            callback(False)
            return

        permissions = _permissions_for_api(permissions, api_level)
        missing = [permission for permission in permissions if not check_permission(permission)]
        if not missing:
            callback(True)
            return

        def on_result(_permissions, grants):
            granted = len(grants) == len(missing) and all(grants)
            Clock.schedule_once(lambda _dt: callback(granted), 0)

        request_permissions(missing, on_result)

    def _set_host_starting(self, message):
        self.host_starting = True
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        start_btn = self.ids.get("start_server_btn")
        if status_lbl:
            status_lbl.text = "Statut: Préparation de la connexion..."
        if progress_lbl:
            progress_lbl.text = message
        if start_btn and hasattr(start_btn, "set_starting"):
            start_btn.set_starting()

    def _start_worker(self, target):
        threading.Thread(target=target, daemon=True).start()

    def _activate_host_session(
        self, app, transport, transport_name, ip=None,
        device_name=None, fallbacks=None
    ):
        self._clear_qr_expiry()
        self.session_ready = False
        self._qr_texture = None
        payload_lbl = self.ids.get("payload_lbl")
        if payload_lbl:
            payload_lbl.text = "Le code de session s'affichera ici après démarrage du serveur."
        self._apply_qr_texture(None)

        try:
            payload = self._make_payload(
                app, transport_name, ip, device_name, fallbacks
            )
            session = QRManager.parse_sync_payload(payload)
            if not session or not session.get("session") or not session.get("expires_at"):
                self._set_error("Impossible de créer une session de synchronisation valide.")
                return
            if platform == "android" and transport_name == "tcp" and session.get("ip") == "127.0.0.1":
                self._set_error("Aucune adresse Wi-Fi locale détectée sur ce téléphone.")
                return
            qr_texture = QRManager.render_qr_texture(payload)
        except Exception as exc:
            self._set_error(f"Impossible de préparer la session de synchronisation : {exc}")
            return

        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        start_btn = self.ids.get("start_server_btn")
        if payload_lbl:
            payload_lbl.text = payload
        self._qr_texture = qr_texture
        self._apply_qr_texture(qr_texture)

        self.session_ready = True
        self._schedule_qr_expiry(session)
        mode_messages = {
            "wifi_direct": (
                "Wi-Fi Direct actif. Scannez le QR puis sélectionnez ce téléphone "
                "dans la liste des appareils proches."
            ),
            "bluetooth": (
                "Bluetooth actif. Les deux téléphones doivent être appairés "
                "dans les réglages Android."
            ),
            "tcp": "Connectez les téléphones au même réseau Wi-Fi local."
        }
        if status_lbl:
            status_lbl.text = "Statut: Serveur actif (en attente...)"
        if progress_lbl:
            progress_lbl.text = mode_messages.get(transport_name, mode_messages["tcp"])
        if start_btn and hasattr(start_btn, "set_mode"):
            start_btn.set_mode(True)

        try:
            self.server_thread = SyncServer(
                choir_id=app.current_choir.id,
                user_id=app.current_user.id,
                transport=transport,
                session_token=session["session"],
                session_expires_at=session["expires_at"],
                device_uuid=app.local_device_uuid,
                on_peer_request=self._request_peer_approval,
                on_progress=self._sync_progress,
                on_complete=self._sync_complete,
                on_error=self._sync_error
            )
            self.server_thread.start()
        except Exception as exc:
            self._set_error(f"Impossible de démarrer la session : {exc}")
            return
        self.host_starting = False

    def _start_bluetooth_host(self, app, wifi_error=None):
        self._set_host_starting("Wi-Fi Direct indisponible. Préparation du Bluetooth...")

        def permissions_ready(granted):
            if not granted:
                detail = f" Wi-Fi Direct : {wifi_error}" if wifi_error else ""
                self._set_error(
                    "L'autorisation Bluetooth est nécessaire pour le transport de secours."
                    + detail
                )
                return

            def prepare():
                try:
                    transport = BluetoothTransport()
                    if not transport.available:
                        raise RuntimeError("Bluetooth RFCOMM est indisponible.")
                    if not transport.is_enabled():
                        raise RuntimeError("Activez Bluetooth sur ce téléphone puis réessayez.")
                    device_name = transport.get_local_name()
                except Exception as exc:
                    message = f"Wi-Fi Direct indisponible ({wifi_error}). " if wifi_error else ""
                    Clock.schedule_once(
                        lambda _dt, error=str(exc): self._set_error(message + error), 0
                    )
                    return

                Clock.schedule_once(
                    lambda _dt: self._activate_host_session(
                        app, transport, "bluetooth", device_name=device_name
                    ),
                    0
                )

            self._start_worker(prepare)

        self._request_permissions(_BLUETOOTH_PERMISSIONS, permissions_ready)

    def _clear_qr_expiry(self):
        if self._qr_expiry_event:
            self._qr_expiry_event.cancel()
            self._qr_expiry_event = None

    def _schedule_qr_expiry(self, session):
        self._clear_qr_expiry()
        try:
            expires_at = datetime.fromisoformat(session["expires_at"])
        except (KeyError, TypeError, ValueError):
            self.session_ready = False
            return
        delay = max(
            0,
            (expires_at - datetime.now(expires_at.tzinfo)).total_seconds(),
        )
        self._qr_expiry_event = Clock.schedule_once(self._expire_qr, delay)

    def _expire_qr(self, _dt):
        self._qr_expiry_event = None
        payload_lbl = self.ids.get("payload_lbl")
        session = QRManager.parse_sync_payload(payload_lbl.text) if payload_lbl else None
        if session and not QRManager.is_expired(session):
            self._schedule_qr_expiry(session)
            return
        self.session_ready = False
        self._qr_texture = None
        self._apply_qr_texture(None)

    def toggle_server(self, instance=None):
        if self.host_starting:
            return
        if self.server_thread and self.server_thread.is_alive():
            self.stop_server()
            return

        self.start_hosting()

    def stop_server(self, instance=None):
        self._clear_qr_expiry()
        if self.server_thread:
            self.server_thread.stop()
            self.server_thread = None
        self._close_radio_connection()
        self.host_starting = False
        self.session_ready = False
        self._qr_texture = None

        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        start_btn = self.ids.get("start_server_btn")
        payload_lbl = self.ids.get("payload_lbl")

        if start_btn and hasattr(start_btn, "set_mode"):
            start_btn.set_mode(False)
        if status_lbl:
            status_lbl.text = "Statut: Serveur arrêté"
        if progress_lbl:
            progress_lbl.text = "Prêt à synchroniser"
        if payload_lbl:
            payload_lbl.text = "Le code de session s'affichera ici après démarrage du serveur."
        self._apply_qr_texture(None)

    def start_hosting(self, instance=None):
        app = App.get_running_app()
        if not app or not app.current_choir:
            self._set_error("Aucune chorale active. Veuillez en sélectionner une.")
            return

        if self.server_thread and self.server_thread.is_alive():
            self.stop_server()
            return

        self._set_host_starting("Préparation de la session de synchronisation...")
        if platform != "android":
            self._activate_host_session(app, TcpTransport(), "tcp")
            return

        self._set_host_starting("Activation du Wi-Fi Direct...")

        def wifi_permissions_ready(granted):
            if not granted:
                self._set_error(
                    "L'autorisation Wi-Fi Direct est nécessaire. "
                    "Accordez-la puis réessayez; Bluetooth n'a pas été activé."
                )
                return

            def prepare_wifi_direct():
                manager = None
                try:
                    manager = WifiDirectManager()
                    ip = manager.create_group()
                except Exception as exc:
                    if manager:
                        manager.close()
                    Clock.schedule_once(
                        lambda _dt, error=str(exc): self._start_bluetooth_host(
                            app, error
                        ),
                        0
                    )
                    return

                def bluetooth_permissions_ready(bluetooth_granted):
                    if bluetooth_granted:
                        transport = HybridTransport()
                        fallbacks = ["bluetooth"]
                        try:
                            device_name = BluetoothTransport.get_local_name()
                            if not BluetoothTransport.is_enabled():
                                raise RuntimeError("Bluetooth désactivé")
                        except Exception:
                            transport = TcpTransport()
                            fallbacks = None
                            device_name = None
                    else:
                        transport = TcpTransport()
                        fallbacks = None
                        device_name = None
                    self._radio_manager = manager
                    self._activate_host_session(
                        app, transport, "wifi_direct", ip,
                        device_name=device_name, fallbacks=fallbacks
                    )

                Clock.schedule_once(
                    lambda _dt: self._request_permissions(
                        _BLUETOOTH_PERMISSIONS, bluetooth_permissions_ready
                    ),
                    0
                )

            self._start_worker(prepare_wifi_direct)

        self._request_permissions(_WIFI_DIRECT_PERMISSIONS, wifi_permissions_ready)

    def start_connecting(self, instance=None):
        if self.client_connecting:
            return
        app = App.get_running_app()
        if not app or not app.current_choir:
            self._set_error("Aucune chorale active. Veuillez en sélectionner une.")
            return

        peer_ip_field = self.ids.get("peer_ip_field")
        payload_field = self.ids.get("payload_field")
        ip = peer_ip_field.text.strip() if peer_ip_field else ""
        port = 50001
        pasted = payload_field.text.strip() if payload_field else ""
        data = QRManager.parse_sync_payload(pasted)
        if (
            not data
            or data.get("type") != "SYNC_SESSION"
            or not data.get("session")
            or not data.get("device_uuid")
        ):
            self._set_error("Scannez ou collez le QR Code de synchronisation de l'hôte.")
            return
        if QRManager.is_expired(data):
            self._set_error("Ce code de session a expiré. Demandez un nouveau QR Code.")
            return
        if data.get("choir_uuid") != app.current_choir.uuid:
            self._set_error("Ce code appartient à une autre chorale.")
            return
        if data.get("port"):
            try:
                port = int(data["port"])
            except (TypeError, ValueError):
                self._set_error("Le QR Code contient un port invalide.")
                return

        self.client_connecting = True
        transport_mode = data.get("transport", "tcp")
        if transport_mode == "wifi_direct":
            self.client_selecting_peer = True
            self._set_connection_progress("Recherche du téléphone hôte via Wi-Fi Direct...")

            def wifi_permissions_ready(granted):
                if not granted:
                    self._set_error(
                        "L'autorisation Wi-Fi Direct est nécessaire. "
                        "Accordez-la puis réessayez; Bluetooth n'a pas été activé."
                    )
                    return
                self._start_wifi_direct_connection(app, data, port)

            self._request_permissions(
                _WIFI_DIRECT_PERMISSIONS, wifi_permissions_ready
            )
            return

        if transport_mode == "bluetooth":
            self.client_selecting_peer = True
            self._request_permissions(
                _BLUETOOTH_PERMISSIONS,
                lambda granted: (
                    self._start_bluetooth_connection(app, data, port)
                    if granted else self._set_error(
                        "L'autorisation Bluetooth est nécessaire pour la connexion."
                    )
                )
            )
            return

        ip = data.get("ip") or ip
        if not ip:
            self._set_error("Le QR Code TCP ne contient pas d'adresse IP valide.")
            return
        self._start_sync_client(app, data, port, ip, TcpTransport())

    def _start_wifi_direct_connection(self, app, data, port):
        def discover():
            manager = None
            try:
                manager = WifiDirectManager()
                self._radio_manager = manager
                peers = manager.discover_peers()
            except Exception as exc:
                if manager:
                    manager.close()
                    if self._radio_manager is manager:
                        self._radio_manager = None
                if isinstance(exc, WifiDirectLocationDisabledError):
                    Clock.schedule_once(
                        lambda _dt, error=str(exc): self._set_error(error), 0
                    )
                    return
                Clock.schedule_once(
                    lambda _dt, error=str(exc): self._offer_bluetooth_fallback(
                        app, data, port, error
                    ),
                    0
                )
                return

            if not peers:
                manager.close()
                if self._radio_manager is manager:
                    self._radio_manager = None
                Clock.schedule_once(
                    lambda _dt: self._offer_bluetooth_fallback(
                        app, data, port, "aucun téléphone Wi-Fi Direct détecté"
                    ),
                    0
                )
                return

            def selected(peer):
                if not self.client_connecting:
                    self._close_radio_connection()
                    return
                self._radio_manager = manager
                self._set_connection_progress(
                    f"Connexion Wi-Fi Direct à {peer['name']}..."
                )

                def connect():
                    try:
                        ip = manager.connect(peer["address"])
                    except Exception as exc:
                        manager.close()
                        self._radio_manager = None
                        Clock.schedule_once(
                            lambda _dt, error=str(exc): self._offer_bluetooth_fallback(
                                app, data, port, error
                            ),
                            0
                        )
                        return
                    Clock.schedule_once(
                        lambda _dt: self._start_sync_client(
                            app, data, port, ip, TcpTransport()
                        ),
                        0
                    )

                self._start_worker(connect)

            def show_chooser(_dt):
                if self.client_connecting:
                    self._show_device_chooser(
                        "Choisir l'hôte Wi-Fi Direct", peers, selected
                    )
                else:
                    self._close_radio_connection()

            Clock.schedule_once(show_chooser, 0)

        self._start_worker(discover)

    def _offer_bluetooth_fallback(self, app, data, port, reason):
        if not self.client_connecting:
            return
        if "bluetooth" not in data.get("fallbacks", []):
            self._set_error(f"Connexion Wi-Fi Direct impossible : {reason}.")
            return
        self._set_connection_progress(
            f"Wi-Fi Direct indisponible ({reason}). Bascule vers Bluetooth..."
        )
        self._request_permissions(
            _BLUETOOTH_PERMISSIONS,
            lambda granted: (
                self._start_bluetooth_connection(app, data, port)
                if granted else self._set_error(
                    "Wi-Fi Direct a échoué et l'autorisation Bluetooth a été refusée."
                )
            )
        )

    def _start_bluetooth_connection(self, app, data, port):
        if not self.client_connecting:
            return
        self.client_selecting_peer = True
        self._set_connection_progress("Recherche des téléphones déjà appairés...")

        def find_devices():
            try:
                devices = BluetoothTransport.get_paired_devices()
            except Exception as exc:
                Clock.schedule_once(
                    lambda _dt, error=str(exc): self._set_error(error), 0
                )
                return
            host_name = data.get("device_name")
            if host_name:
                matching = [device for device in devices if device["name"] == host_name]
                if matching:
                    devices = matching
            if not devices:
                Clock.schedule_once(
                    lambda _dt: self._set_error(
                        "Aucun téléphone appairé. Appairez les deux appareils "
                        "dans les réglages Bluetooth Android."
                    ),
                    0
                )
                return

            def selected(device):
                if not self.client_connecting:
                    return
                self._set_connection_progress(
                    f"Connexion Bluetooth à {device['name']}..."
                )
                self._start_sync_client(
                    app, data, port, device["address"], BluetoothTransport()
                )

            def show_chooser(_dt):
                if self.client_connecting:
                    self._show_device_chooser(
                        "Choisir le téléphone Bluetooth", devices, selected
                    )

            Clock.schedule_once(show_chooser, 0)

        self._start_worker(find_devices)

    def _show_device_chooser(self, title, devices, on_selected):
        if not self.client_connecting:
            return
        if not devices:
            self._set_error("Aucun téléphone compatible n'a été détecté.")
            return

        device_list = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=dp(4)
        )
        device_list.bind(minimum_height=device_list.setter("height"))
        selected = {"value": False}

        for device in devices[:6]:
            label = f"{device['name']} · {device['address'][-5:]}"

            def choose(_button, selected_device=device):
                selected["value"] = True
                dialog = self._connection_dialog
                self._connection_dialog = None
                if dialog:
                    dialog.dismiss()
                on_selected(selected_device)

            button = MDButton(
                style="outlined",
                size_hint=(1, None),
                height=dp(44),
                on_release=choose
            )
            button.add_widget(MDButtonText(text=label))
            device_list.add_widget(button)

        scroll_view = ScrollView(
            size_hint=(1, None),
            height=dp(220),
            do_scroll_x=False
        )
        scroll_view.add_widget(device_list)

        cancel_button = MDButton(style="text")
        cancel_button.add_widget(MDButtonText(text="Annuler"))
        cancel_button.bind(on_release=lambda *_: self._cancel_connection_attempt())

        def dismissed(*_args):
            if not selected["value"] and self.client_connecting:
                self._cancel_connection_attempt()

        self._connection_dialog = MDDialog(
            MDDialogHeadlineText(text=title),
            MDDialogSupportingText(
                text="Sélectionnez le téléphone qui affiche le QR Code. "
                     "Pour le Bluetooth, choisissez un appareil déjà appairé."
            ),
            MDDialogContentContainer(scroll_view, orientation="vertical"),
            MDDialogButtonContainer(cancel_button),
            on_dismiss=dismissed,
        )
        self._connection_dialog.open()

    def _cancel_connection_attempt(self, instance=None):
        dialog = self._connection_dialog
        self._connection_dialog = None
        self.client_connecting = False
        self.client_selecting_peer = False
        if dialog:
            dialog.dismiss()
        self._close_radio_connection()
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        if status_lbl:
            status_lbl.text = "Statut: Connexion annulée"
        if progress_lbl:
            progress_lbl.text = "Vous pouvez réessayer à tout moment."

    def _start_sync_client(self, app, data, port, address, transport):
        self.client_selecting_peer = False
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        if status_lbl:
            status_lbl.text = "Statut: Connexion en cours..."
        if progress_lbl:
            progress_lbl.text = f"Connexion au téléphone hôte ({transport.__class__.__name__})..."

        try:
            self.client_thread = SyncClient(
                choir_id=app.current_choir.id,
                user_id=app.current_user.id,
                local_device_uuid=app.local_device_uuid,
                ip=address,
                port=port,
                transport=transport,
                session_token=data["session"],
                expected_host_device_uuid=data["device_uuid"],
                session_payload=data,
                on_progress=self._sync_progress,
                on_complete=self._sync_complete,
                on_error=self._sync_error
            )
            self.client_thread.start()
        except Exception as exc:
            self._set_error(f"Impossible de démarrer la synchronisation : {exc}")

    def _set_connection_progress(self, message):
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        if status_lbl:
            status_lbl.text = "Statut: Connexion en cours..."
        if progress_lbl:
            progress_lbl.text = message

    def _close_radio_connection(self):
        manager = self._radio_manager
        self._radio_manager = None
        if manager:
            self._start_worker(manager.close)

    def _request_peer_approval(self, user, respond):
        def show_dialog(_dt):
            def finish(accepted, *_args):
                if self._peer_dialog:
                    self._peer_dialog.dismiss()
                    self._peer_dialog = None
                respond(accepted)

            def make_button(text, accepted):
                button = MDButton(style="text", on_release=lambda *_: finish(accepted))
                button.add_widget(MDButtonText(text=text))
                return button

            self._peer_dialog = MDDialog(
                MDDialogHeadlineText(text="Autoriser la synchronisation ?"),
                MDDialogSupportingText(
                    text=f"{user.name} demande à synchroniser les données de cette chorale."
                ),
                MDDialogButtonContainer(
                    make_button("Refuser", False),
                    make_button("Autoriser", True),
                ),
            )
            self._peer_dialog.open()
            Clock.schedule_once(lambda _dt: finish(False), 24)

        Clock.schedule_once(show_dialog, 0)

    def copy_payload(self, instance=None):
        payload_lbl = self.ids.get("payload_lbl")
        session = QRManager.parse_sync_payload(payload_lbl.text) if payload_lbl else None
        expired = bool(session and QRManager.is_expired(session))
        if (
            not self.session_ready
            or not session
            or expired
        ):
            self._clear_qr_expiry()
            self.session_ready = False
            progress_lbl = self.ids.get("progress_lbl")
            if progress_lbl:
                progress_lbl.text = (
                    "Le QR Code a expiré. Redémarrez le serveur pour en générer un nouveau."
                    if expired
                    else "Démarrez le serveur pour générer un code de session."
                )
            return

        Clipboard.copy(payload_lbl.text)
        status_lbl = self.ids.get("status_lbl")
        if status_lbl:
            old_text = status_lbl.text
            status_lbl.text = "Code copié dans le presse-papier !"
            Clock.schedule_once(lambda dt: setattr(status_lbl, "text", old_text), 2.5)

        copy_btn = self.ids.get("copy_payload_btn")
        if copy_btn:
            old_btn_text = copy_btn.text
            copy_btn.text = "✓ QR copié !"
            Clock.schedule_once(lambda dt: setattr(copy_btn, "text", old_btn_text), 2.0)

    def paste_payload(self, instance=None):
        text = Clipboard.paste()
        payload_field = self.ids.get("payload_field")
        if payload_field and text:
            self._on_scanned(text.strip())

    def open_scanner(self, instance=None):
        app = App.get_running_app()
        app.qr_scan_callback = lambda payload: self._on_scanned(payload)
        app.qr_scan_return = "sync"
        app.open_screen("qr_scanner")

    def _on_scanned(self, payload):
        self.show_client_tab()
        payload_field = self.ids.get("payload_field")
        if payload_field:
            payload_field.text = payload
        data = QRManager.parse_sync_payload(payload)
        if not data or data.get("type") != "SYNC_SESSION":
            self._set_error("Ce QR Code ne contient pas une session de synchronisation.")
            return
        if QRManager.is_expired(data):
            self._set_error("Ce code de session a expiré. Demandez un nouveau QR Code.")
            return
        app = App.get_running_app()
        if app and app.current_choir and data.get("choir_uuid") != app.current_choir.uuid:
            self._set_error("Ce code appartient à une autre chorale.")
            return
        if data and data.get("ip"):
            peer_ip_field = self.ids.get("peer_ip_field")
            if peer_ip_field:
                peer_ip_field.text = data["ip"]
        transport = data.get("transport", "tcp")
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        if status_lbl:
            status_lbl.text = "Statut: QR Code prêt"
        if progress_lbl:
            if transport == "wifi_direct":
                progress_lbl.text = (
                    "Session Wi-Fi Direct détectée. Appuyez sur « Se Connecter » "
                    "pour choisir le téléphone hôte."
                )
            elif transport == "bluetooth":
                progress_lbl.text = (
                    "Session Bluetooth détectée. Appuyez sur « Se Connecter » "
                    "pour choisir le téléphone appairé."
                )
            else:
                progress_lbl.text = (
                    "Session TCP détectée. Appuyez sur « Se Connecter » pour rejoindre."
                )

    def _sync_progress(self, percent, message):
        Clock.schedule_once(lambda dt: self._set_progress(percent, message))

    def _set_progress(self, percent, message):
        progress_lbl = self.ids.get("progress_lbl")
        if progress_lbl:
            progress_lbl.text = f"[{percent}%] {message}"

    def _sync_complete(self, added, updated, conflicts):
        Clock.schedule_once(lambda dt: self._set_complete(added, updated, conflicts))

    def _set_complete(self, added, updated, conflicts):
        self.server_thread = None
        self.client_thread = None
        self.host_starting = False
        self.client_connecting = False
        self.client_selecting_peer = False
        self._close_radio_connection()
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        start_btn = self.ids.get("start_server_btn")
        if start_btn and hasattr(start_btn, "set_mode"):
            start_btn.set_mode(False)
        if status_lbl:
            status_lbl.text = "Statut: Synchronisation Terminée"
        if progress_lbl:
            progress_lbl.text = f"Ajoutés: {added}  |  Modifiés: {updated}  |  Conflits: {conflicts}"
        self.refresh_conflicts()

    def _sync_error(self, err_msg):
        Clock.schedule_once(lambda dt: self._set_error(err_msg))

    def _set_error(self, err_msg):
        self._clear_qr_expiry()
        self.server_thread = None
        self.client_thread = None
        self.host_starting = False
        self.client_connecting = False
        self.client_selecting_peer = False
        self.session_ready = False
        self._qr_texture = None
        self._apply_qr_texture(None)
        self._close_radio_connection()
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        start_btn = self.ids.get("start_server_btn")
        if start_btn and hasattr(start_btn, "set_mode"):
            start_btn.set_mode(False)
        if status_lbl:
            status_lbl.text = "Statut: Échec"
        if progress_lbl:
            progress_lbl.text = f"Erreur: {err_msg}"

    def refresh_conflicts(self):
        conflicts_layout = self.ids.get("conflicts_layout")
        conflicts_badge = self.ids.get("conflicts_badge")
        if not conflicts_layout:
            return
        conflicts_layout.clear_widgets()
        conflicts = self.conflict_mgr.get_pending_conflicts()

        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (theme_style == "Dark")
        bg_card = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        border_c = C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
        title_c = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        muted_c = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT

        count = len(conflicts) if conflicts else 0
        if conflicts_badge:
            conflicts_badge.text = f"{count} conflit{'s' if count > 1 else ''}"

        if not conflicts:
            empty_card = BoxLayout(
                orientation="horizontal",
                size_hint_y=None,
                height=dp(52),
                padding=[dp(16), dp(10), dp(16), dp(10)],
                spacing=dp(10)
            )
            with empty_card.canvas.before:
                Color(*bg_card)
                self._draw_rect(empty_card, radius=[dp(12)])
                Color(*border_c)
                self._draw_border(empty_card, radius=12)

            check_icon = MDIcon(
                icon="check-circle-outline",
                font_size="20sp",
                theme_icon_color="Custom",
                icon_color=(34/255, 197/255, 94/255, 1),
                size_hint=(None, None),
                size=(dp(24), dp(24)),
                pos_hint={"center_y": 0.5}
            )
            lbl = MDLabel(
                text="Aucun conflit. Votre bibliothèque est saine.",
                font_size="13sp",
                theme_text_color="Custom",
                text_color=muted_c,
                pos_hint={"center_y": 0.5}
            )
            empty_card.add_widget(check_icon)
            empty_card.add_widget(lbl)
            conflicts_layout.add_widget(empty_card)
            return

        for c in conflicts:
            conflict_card = BoxLayout(
                orientation="vertical",
                padding=[dp(16), dp(14), dp(16), dp(14)],
                spacing=dp(10),
                size_hint_y=None
            )
            conflict_card.bind(minimum_height=conflict_card.setter("height"))
            with conflict_card.canvas.before:
                Color(*bg_card)
                self._draw_rect(conflict_card, radius=[dp(14)])
                Color(*border_c)
                self._draw_border(conflict_card, radius=14)

            def _make_action_btn(text, on_click, is_primary=False):
                btn = MDButton(
                    style="filled" if is_primary else "outlined",
                    size_hint=(0.5, None),
                    height=dp(38),
                    radius=[dp(10)],
                    on_release=on_click
                )
                if is_primary:
                    btn.theme_bg_color = "Custom"
                    btn.md_bg_color = (124/255, 77/255, 255/255, 1)
                btn_txt = MDButtonText(
                    text=text,
                    font_size="12sp",
                    bold=True,
                    theme_text_color="Custom",
                    text_color=(1, 1, 1, 1) if is_primary else (124/255, 77/255, 255/255, 1)
                )
                btn.add_widget(btn_txt)
                return btn

            if c["type"] == "SONG_BLOCK":
                block_a = c["version_a"]
                block_b = c["version_b"]
                title_lbl = MDLabel(
                    text=f"Conflit de Paroles — Bloc {c['object_uuid'][:8]}",
                    font_size="14sp", bold=True, theme_text_color="Custom", text_color=title_c,
                    size_hint_y=None, height=dp(20)
                )
                diff_lbl = MDLabel(
                    text=f"[b]Version Locale (A) :[/b] \"{block_a.get('content', '')}\"\n[b]Version Distante (B) :[/b] \"{block_b.get('content', '')}\"",
                    markup=True, font_size="12sp", theme_text_color="Custom", text_color=muted_c,
                    size_hint_y=None
                )
                diff_lbl.bind(texture_size=lambda inst, val: setattr(inst, 'height', val[1] + dp(4)))
                btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(40))
                btn_a = _make_action_btn("Garder Locale (A)", lambda x, cid=c["id"], b_data=block_a: self.resolve_conflict(cid, b_data), is_primary=False)
                btn_b = _make_action_btn("Garder Distante (B)", lambda x, cid=c["id"], b_data=block_b: self.resolve_conflict(cid, b_data), is_primary=True)
                btn_box.add_widget(btn_a)
                btn_box.add_widget(btn_b)
                conflict_card.add_widget(title_lbl)
                conflict_card.add_widget(diff_lbl)
                conflict_card.add_widget(btn_box)

            elif c["type"] == "SONG":
                meta_a = c["version_a"]
                meta_b = c["version_b"]
                title_lbl = MDLabel(
                    text=f"Conflit Métadonnées — Chant {c['object_uuid'][:8]}",
                    font_size="14sp", bold=True, theme_text_color="Custom", text_color=title_c,
                    size_hint_y=None, height=dp(20)
                )
                diff_lbl = MDLabel(
                    text=f"[b]Titre Local (A) :[/b] \"{meta_a.get('title', '')}\"\n[b]Titre Distant (B) :[/b] \"{meta_b.get('title', '')}\"",
                    markup=True, font_size="12sp", theme_text_color="Custom", text_color=muted_c,
                    size_hint_y=None
                )
                diff_lbl.bind(texture_size=lambda inst, val: setattr(inst, 'height', val[1] + dp(4)))
                btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(40))
                btn_a = _make_action_btn("Garder Local (A)", lambda x, cid=c["id"], m=meta_a: self.resolve_song(cid, m), is_primary=False)
                btn_b = _make_action_btn("Garder Distant (B)", lambda x, cid=c["id"], m=meta_b: self.resolve_song(cid, m), is_primary=True)
                btn_box.add_widget(btn_a)
                btn_box.add_widget(btn_b)
                conflict_card.add_widget(title_lbl)
                conflict_card.add_widget(diff_lbl)
                conflict_card.add_widget(btn_box)

            elif c["type"] == "SONG_DELETION":
                del_a = c["version_a"]
                del_b = c["version_b"]
                title_lbl = MDLabel(
                    text=f"Conflit Suppression — Chant {c['object_uuid'][:8]}",
                    font_size="14sp", bold=True, theme_text_color="Custom", text_color=title_c,
                    size_hint_y=None, height=dp(20)
                )
                state_a = "Actif" if not del_a.get("is_deleted") else "Supprimé"
                state_b = "Actif" if not del_b.get("is_deleted") else "Supprimé"
                diff_lbl = MDLabel(
                    text=f"Version Locale : {state_a}  |  Version Distante : {state_b}",
                    font_size="12sp", theme_text_color="Custom", text_color=muted_c,
                    size_hint_y=None, height=dp(20)
                )
                btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(40))
                btn_a = _make_action_btn("Garder Actif", lambda x, cid=c["id"]: self.resolve_deletion(cid, True), is_primary=True)
                btn_b = _make_action_btn("Garder Supprimé", lambda x, cid=c["id"]: self.resolve_deletion(cid, False), is_primary=False)
                btn_box.add_widget(btn_a)
                btn_box.add_widget(btn_b)
                conflict_card.add_widget(title_lbl)
                conflict_card.add_widget(diff_lbl)
                conflict_card.add_widget(btn_box)

            elif c["type"] == "PROGRAM":
                program_a = c["version_a"]
                program_b = c["version_b"]
                title_lbl = MDLabel(
                    text="Conflit de programme",
                    font_size="14sp", bold=True, theme_text_color="Custom", text_color=title_c,
                    size_hint_y=None, height=dp(20)
                )
                diff_lbl = MDLabel(
                    text=(
                        f"[b]Version locale :[/b] {program_a.get('title', '')} "
                        f"({program_a.get('event_date', '')})\n"
                        f"[b]Version distante :[/b] {program_b.get('title', '')} "
                        f"({program_b.get('event_date', '')})"
                    ),
                    markup=True, font_size="12sp", theme_text_color="Custom", text_color=muted_c,
                    size_hint_y=None
                )
                diff_lbl.bind(texture_size=lambda inst, val: setattr(inst, "height", val[1] + dp(4)))
                guidance_lbl = MDLabel(
                    text="Synchronisez la version signée du propriétaire pour résoudre ce conflit.",
                    font_size="12sp", theme_text_color="Custom", text_color=muted_c,
                    size_hint_y=None
                )
                guidance_lbl.bind(
                    texture_size=lambda inst, val: setattr(inst, "height", val[1] + dp(4))
                )
                conflict_card.add_widget(title_lbl)
                conflict_card.add_widget(diff_lbl)
                conflict_card.add_widget(guidance_lbl)

            conflicts_layout.add_widget(conflict_card)

    def _draw_rect(self, widget, radius):
        rect = RoundedRectangle(pos=widget.pos, size=widget.size, radius=radius)
        widget.bind(pos=lambda inst, val: setattr(rect, 'pos', val),
                    size=lambda inst, val: setattr(rect, 'size', val))

    def _draw_border(self, widget, radius):
        line = Line(rounded_rectangle=(widget.x + 0.5, widget.y + 0.5, widget.width - 1, widget.height - 1, radius), width=1.0)
        widget.bind(pos=lambda inst, val: setattr(line, 'rounded_rectangle', (val[0] + 0.5, val[1] + 0.5, inst.width - 1, inst.height - 1, radius)),
                    size=lambda inst, val: setattr(line, 'rounded_rectangle', (inst.x + 0.5, inst.y + 0.5, val[0] - 1, val[1] - 1, radius)))

    def resolve_conflict(self, conflict_id, chosen_block_data):
        app = App.get_running_app()
        user_id = app.current_user.id if app and app.current_user else 1
        self.conflict_mgr.resolve_block_conflict(conflict_id, chosen_block_data, user_id)
        self.refresh_conflicts()

    def resolve_song(self, conflict_id, chosen_meta):
        app = App.get_running_app()
        user_id = app.current_user.id if app and app.current_user else 1
        self.conflict_mgr.resolve_song_conflict(conflict_id, chosen_meta, user_id)
        self.refresh_conflicts()

    def resolve_deletion(self, conflict_id, keep_active):
        app = App.get_running_app()
        user_id = app.current_user.id if app and app.current_user else 1
        self.conflict_mgr.resolve_deletion_conflict(conflict_id, keep_active, user_id)
        self.refresh_conflicts()

    def resolve_program(self, conflict_id, chosen_program):
        app = App.get_running_app()
        user_id = app.current_user.id if app and app.current_user else 1
        self.conflict_mgr.resolve_program_conflict(conflict_id, chosen_program, user_id)
        self.refresh_conflicts()


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
_kv_path = os.path.join(os.path.dirname(__file__), "sync.kv")
if os.path.exists(_kv_path):
    Builder.load_file(_kv_path)
