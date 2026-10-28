"""
SyncScreen — Logique métier et contrôleur d'interface
Conforme au Design System ChoralBook v3 (Light Glass & Dark Velvet)
Design séparé dans sync.kv (Doc 10 §5 / Doc 5 §13-14 / Doc 6 §6)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
"""

import os
from kivy.lang import Builder
from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText, MDIconButton
from kivymd.uix.label import MDLabel, MDIcon
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.graphics import Color, RoundedRectangle, Line
from kivy.properties import StringProperty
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
from app.services.song_service import SongService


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


# ── Couleurs du bouton action ─────────────────────────────────────────────────
_BTN_ACTIVE_BG   = (124/255, 77/255, 255/255, 1)   # #7C4DFF Violet ChoralBook
_BTN_STOP_BG     = (239/255, 68/255, 68/255, 1)    # #EF4444 Rouge stop
_BTN_TEXT        = (1, 1, 1, 1)


class SyncActionButton(Button):
    """
    Bouton d'action principal (Démarrer / Arrêter le Serveur).
    Utilise la même technique que SyncTabButton et SongCard :
    kivy.uix.button.Button + canvas.before pour le fond arrondi.
    Évite les problèmes de collide_point de MDButton dans ScrollView.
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

        with self.canvas.before:
            self._bg_color = Color(*_BTN_ACTIVE_BG)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
        self.bind(pos=self._update_rect, size=self._update_rect)

    def _update_rect(self, *args):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def set_mode(self, running: bool):
        """Bascule visuellement entre 'Démarrer' et 'Arrêter'."""
        if running:
            self._bg_color.rgba = _BTN_STOP_BG
            self.text = "Arrêter le Serveur"
        else:
            self._bg_color.rgba = _BTN_ACTIVE_BG
            self.text = "Démarrer le Serveur"


Factory.register("SyncActionButton", cls=SyncActionButton)


class SyncScreen(MDScreen):
    current_tab = StringProperty("host")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.conflict_mgr = ConflictManager()
        self.song_service = SongService()
        self.server_thread = None
        self.client_thread = None
        self._qr_path = None

        # Écouter les changements de thème
        ThemeManager().bind(theme_style=self._on_theme)

    def on_pre_enter(self, *args):
        self._update_header_info()
        self._update_tab_buttons()
        self.refresh_conflicts()

        # Restaurer l'affichage du QR si déjà généré
        qr_img = self.ids.get("qr_img")
        qr_placeholder = self.ids.get("qr_placeholder")
        if self._qr_path and os.path.exists(self._qr_path):
            if qr_img:
                qr_img.source = self._qr_path
                qr_img.opacity = 1
                qr_img.reload()
            if qr_placeholder:
                qr_placeholder.opacity = 0
        else:
            if qr_img:
                qr_img.opacity = 0
            if qr_placeholder:
                qr_placeholder.opacity = 1

    def _on_theme(self, instance, value):
        self._update_tab_buttons()
        self.refresh_conflicts()

    def _update_header_info(self):
        app = App.get_running_app()
        ip_lbl = self.ids.get("ip_lbl")
        if ip_lbl:
            ip_lbl.text = f"Mon IP locale: {QRManager.get_local_ip()}"

        choir_lbl = self.ids.get("choir_name_lbl")
        if choir_lbl:
            if app and app.current_choir:
                choir_lbl.text = app.current_choir.name
            else:
                choir_lbl.text = "Aucune chorale active"

    def show_host_tab(self):
        self.current_tab = "host"
        self._update_tab_buttons()

    def show_client_tab(self):
        self.current_tab = "client"
        self._update_tab_buttons()

    def _update_tab_buttons(self):
        btn_host = self.ids.get("btn_host")
        btn_client = self.ids.get("btn_client")
        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (theme_style == "Dark")
        if btn_host:
            btn_host.set_active(self.current_tab == "host", is_dark)
        if btn_client:
            btn_client.set_active(self.current_tab == "client", is_dark)

    def _make_payload(self, app):
        return QRManager.generate_sync_payload(
            choir_uuid=app.current_choir.uuid,
            device_uuid=app.local_device_uuid
        )

    def toggle_server(self, instance=None):
        if self.server_thread and self.server_thread.is_alive():
            self.stop_server()
        else:
            self.start_hosting()

    def stop_server(self, instance=None):
        if self.server_thread:
            try:
                self.server_thread.stop()
            except Exception:
                pass
            self.server_thread = None

        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        start_btn = self.ids.get("start_server_btn")
        qr_img = self.ids.get("qr_img")
        qr_placeholder = self.ids.get("qr_placeholder")

        if start_btn and hasattr(start_btn, "set_mode"):
            start_btn.set_mode(False)
        if status_lbl:
            status_lbl.text = "Statut: Serveur arrêté"
        if progress_lbl:
            progress_lbl.text = "Prêt à synchroniser"
        if qr_img:
            qr_img.opacity = 0
        if qr_placeholder:
            qr_placeholder.opacity = 1

    def start_hosting(self, instance=None):
        app = App.get_running_app()
        if not app or not app.current_choir:
            self._set_error("Aucune chorale active. Veuillez en sélectionner une.")
            return

        if self.server_thread and self.server_thread.is_alive():
            self.stop_server()
            return

        payload = self._make_payload(app)
        payload_lbl = self.ids.get("payload_lbl")
        qr_img = self.ids.get("qr_img")
        qr_placeholder = self.ids.get("qr_placeholder")
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        start_btn = self.ids.get("start_server_btn")

        if payload_lbl:
            payload_lbl.text = payload

        qr_path = QRManager.render_qr_tempfile(payload)
        if qr_path:
            self._qr_path = qr_path
            if qr_img:
                qr_img.source = qr_path
                qr_img.opacity = 1
                qr_img.reload()
            if qr_placeholder:
                qr_placeholder.opacity = 0
        else:
            if qr_img:
                qr_img.opacity = 0
            if qr_placeholder:
                qr_placeholder.opacity = 1

        if status_lbl:
            status_lbl.text = "Statut: Serveur Actif (Écoute...)"
        if progress_lbl:
            progress_lbl.text = "En attente de connexion d'un autre membre..."
        if start_btn and hasattr(start_btn, "set_mode"):
            start_btn.set_mode(True)

        self.server_thread = SyncServer(
            choir_id=app.current_choir.id,
            user_id=app.current_user.id,
            on_progress=self._sync_progress,
            on_complete=self._sync_complete,
            on_error=self._sync_error
        )
        self.server_thread.start()

    def start_connecting(self, instance=None):
        app = App.get_running_app()
        if not app or not app.current_choir:
            self._set_error("Aucune chorale active. Veuillez en sélectionner une.")
            return

        peer_ip_field = self.ids.get("peer_ip_field")
        payload_field = self.ids.get("payload_field")
        if not peer_ip_field:
            return

        ip = peer_ip_field.text.strip()
        port = 50001
        pasted = payload_field.text.strip() if payload_field else ""
        if pasted:
            data = QRManager.parse_sync_payload(pasted)
            if data and QRManager.is_expired(data):
                self._set_error("Ce code de session a expiré. Demandez un nouveau QR Code.")
                return
            if data and data.get("choir_uuid") == app.current_choir.uuid:
                ip = data.get("ip") or ip
                if data.get("port"):
                    try:
                        port = int(data["port"])
                    except (TypeError, ValueError):
                        port = 50001
            elif data and data.get("choir_uuid") and data["choir_uuid"] != app.current_choir.uuid:
                self._set_error("Ce code appartient à une autre chorale.")
                return

        if not ip:
            self._set_error("Veuillez saisir une adresse IP valide.")
            return

        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        if status_lbl:
            status_lbl.text = "Statut: Connexion en cours..."
        if progress_lbl:
            progress_lbl.text = f"Connexion à {ip}:{port}..."

        self.client_thread = SyncClient(
            choir_id=app.current_choir.id,
            user_id=app.current_user.id,
            local_device_uuid=app.local_device_uuid,
            ip=ip,
            port=port,
            on_progress=self._sync_progress,
            on_complete=self._sync_complete,
            on_error=self._sync_error
        )
        self.client_thread.start()

    def copy_payload(self, instance=None):
        payload_lbl = self.ids.get("payload_lbl")
        if payload_lbl and payload_lbl.text and "..." not in payload_lbl.text:
            Clipboard.copy(payload_lbl.text)
            status_lbl = self.ids.get("status_lbl")
            if status_lbl:
                old_text = status_lbl.text
                status_lbl.text = "Code copié dans le presse-papier !"
                Clock.schedule_once(lambda dt: setattr(status_lbl, "text", old_text), 2.5)

    def paste_payload(self, instance=None):
        text = Clipboard.paste()
        payload_field = self.ids.get("payload_field")
        if payload_field and text:
            payload_field.text = text.strip()
            # Si le texte contient une IP JSON, la reporter automatiquement
            data = QRManager.parse_sync_payload(text)
            if data and data.get("ip"):
                peer_ip_field = self.ids.get("peer_ip_field")
                if peer_ip_field:
                    peer_ip_field.text = data["ip"]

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
        if data and data.get("ip"):
            peer_ip_field = self.ids.get("peer_ip_field")
            if peer_ip_field:
                peer_ip_field.text = data["ip"]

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
        self.server_thread = None
        self.client_thread = None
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


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
_kv_path = os.path.join(os.path.dirname(__file__), "sync.kv")
if os.path.exists(_kv_path):
    Builder.load_file(_kv_path)
