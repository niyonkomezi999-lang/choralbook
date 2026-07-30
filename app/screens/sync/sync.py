"""
SyncScreen — Logique métier uniquement
Design séparé dans sync.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/sync/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.core.clipboard import Clipboard
from kivy.app import App
from kivy.metrics import dp
from kivy.clock import Clock

from app.sync.qr import QRManager
from app.sync.connection import SyncServer, SyncClient
from app.sync.conflict import ConflictManager
from app.services.song_service import SongService


class SyncScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.conflict_mgr = ConflictManager()
        self.song_service = SongService()
        self.server_thread = None
        self.client_thread = None
        self._qr_path = None

    def on_pre_enter(self, *args):
        ip_lbl = self.ids.get("ip_lbl")
        if ip_lbl:
            ip_lbl.text = f"Mon IP locale: {QRManager.get_local_ip()}"
        self.refresh_conflicts()

    def _make_payload(self, app):
        return QRManager.generate_sync_payload(
            choir_uuid=app.current_choir.uuid,
            device_uuid=app.local_device_uuid
        )

    def start_hosting(self, instance=None):
        app = App.get_running_app()
        if not app.current_choir:
            return

        payload = self._make_payload(app)
        payload_lbl = self.ids.get("payload_lbl")
        qr_img = self.ids.get("qr_img")
        status_lbl = self.ids.get("status_lbl")

        if payload_lbl:
            payload_lbl.text = payload
        qr_path = QRManager.render_qr_tempfile(payload)
        if qr_path:
            self._qr_path = qr_path
            if qr_img:
                qr_img.source = qr_path
                qr_img.reload()

        if status_lbl:
            status_lbl.text = "Statut: Serveur Actif (Écoute...)"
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
        if not app.current_choir:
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
            return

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
        status_lbl = self.ids.get("status_lbl")
        if status_lbl:
            status_lbl.text = "Statut: Connexion en cours..."

    def copy_payload(self, instance=None):
        payload_lbl = self.ids.get("payload_lbl")
        if payload_lbl and payload_lbl.text:
            Clipboard.copy(payload_lbl.text)

    def open_scanner(self, instance=None):
        app = App.get_running_app()
        app.qr_scan_callback = lambda payload: self._on_scanned(payload)
        app.qr_scan_return = "sync"
        app.open_screen("qr_scanner")

    def _on_scanned(self, payload):
        payload_field = self.ids.get("payload_field")
        if payload_field:
            payload_field.text = payload

    def _sync_progress(self, percent, message):
        Clock.schedule_once(lambda dt: self._set_progress(percent, message))

    def _set_progress(self, percent, message):
        progress_lbl = self.ids.get("progress_lbl")
        if progress_lbl:
            progress_lbl.text = f"[{percent}%] {message}"

    def _sync_complete(self, added, updated, conflicts):
        Clock.schedule_once(lambda dt: self._set_complete(added, updated, conflicts))

    def _set_complete(self, added, updated, conflicts):
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        if status_lbl:
            status_lbl.text = "Statut: Synchronisation Terminée"
        if progress_lbl:
            progress_lbl.text = f"Ajoutés: {added} | Modifiés: {updated} | Conflits: {conflicts}"
        self.refresh_conflicts()

    def _sync_error(self, err_msg):
        Clock.schedule_once(lambda dt: self._set_error(err_msg))

    def _set_error(self, err_msg):
        status_lbl = self.ids.get("status_lbl")
        progress_lbl = self.ids.get("progress_lbl")
        if status_lbl:
            status_lbl.text = "Statut: Échec"
        if progress_lbl:
            progress_lbl.text = f"Erreur: {err_msg}"

    def refresh_conflicts(self):
        conflicts_layout = self.ids.get("conflicts_layout")
        if not conflicts_layout:
            return
        conflicts_layout.clear_widgets()
        conflicts = self.conflict_mgr.get_pending_conflicts()

        if not conflicts:
            conflicts_layout.add_widget(MDLabel(
                text="Aucun conflit à résoudre.", font_style="Label", theme_text_color="Secondary"))
            return

        for c in conflicts:
            conflict_card = MDCard(
                orientation="vertical", padding=dp(10), spacing=dp(8),
                size_hint_y=None, height=dp(180), radius=[dp(8)] * 4)
            if c["type"] == "SONG_BLOCK":
                block_a = c["version_a"]
                block_b = c["version_b"]
                title_lbl = MDLabel(
                    text=f"Conflit de Paroles - Bloc ID {c['object_uuid'][:8]}", bold=True, font_style="Body")
                diff_lbl = MDLabel(
                    text=f"Version A (Locale): '{block_a['content']}'\nVersion B (Distante): '{block_b['content']}'",
                    font_style="Label", theme_text_color="Secondary")
                btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(36))
                btn_a = MDButton(
                    text="Garder Locale (A)",
                    on_release=lambda x, cid=c["id"], b_data=block_a: self.resolve_conflict(cid, b_data))
                btn_b = MDButton(
                    text="Garder Distante (B)",
                    on_release=lambda x, cid=c["id"], b_data=block_b: self.resolve_conflict(cid, b_data))
                btn_box.add_widget(btn_a)
                btn_box.add_widget(btn_b)
                conflict_card.add_widget(title_lbl)
                conflict_card.add_widget(diff_lbl)
                conflict_card.add_widget(btn_box)
            elif c["type"] == "SONG":
                meta_a = c["version_a"]
                meta_b = c["version_b"]
                title_lbl = MDLabel(
                    text=f"Conflit de Métadonnées - Chant {c['object_uuid'][:8]}", bold=True, font_style="Body")
                diff_lbl = MDLabel(
                    text=f"Version A (Locale): '{meta_a.get('title')}'\nVersion B (Distante): '{meta_b.get('title')}'",
                    font_style="Label", theme_text_color="Secondary")
                btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(36))
                btn_a = MDButton(
                    text="Garder Locale (A)",
                    on_release=lambda x, cid=c["id"], m=meta_a: self.resolve_song(cid, m))
                btn_b = MDButton(
                    text="Garder Distante (B)",
                    on_release=lambda x, cid=c["id"], m=meta_b: self.resolve_song(cid, m))
                btn_box.add_widget(btn_a)
                btn_box.add_widget(btn_b)
                conflict_card.add_widget(title_lbl)
                conflict_card.add_widget(diff_lbl)
                conflict_card.add_widget(btn_box)
            elif c["type"] == "SONG_DELETION":
                del_a = c["version_a"]
                del_b = c["version_b"]
                title_lbl = MDLabel(
                    text=f"Conflit de Suppression - Chant {c['object_uuid'][:8]}", bold=True, font_style="Body")
                state_a = "Actif" if not del_a.get("is_deleted") else "Supprimé"
                state_b = "Actif" if not del_b.get("is_deleted") else "Supprimé"
                diff_lbl = MDLabel(
                    text=f"Version A (Locale): {state_a}\nVersion B (Distante): {state_b}",
                    font_style="Label", theme_text_color="Secondary")
                btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(36))
                btn_a = MDButton(
                    text="Garder Actif",
                    on_release=lambda x, cid=c["id"]: self.resolve_deletion(cid, True))
                btn_b = MDButton(
                    text="Garder Supprimé",
                    on_release=lambda x, cid=c["id"]: self.resolve_deletion(cid, False))
                btn_box.add_widget(btn_a)
                btn_box.add_widget(btn_b)
                conflict_card.add_widget(title_lbl)
                conflict_card.add_widget(diff_lbl)
                conflict_card.add_widget(btn_box)
            else:
                conflict_card.add_widget(MDLabel(
                    text=f"Conflit de type {c['type']} (UUID {c['object_uuid'][:8]}) à résoudre ultérieurement.",
                    font_style="Label", theme_text_color="Secondary"))
            conflicts_layout.add_widget(conflict_card)

    def resolve_conflict(self, conflict_id, chosen_block_data):
        app = App.get_running_app()
        self.conflict_mgr.resolve_block_conflict(conflict_id, chosen_block_data, app.current_user.id)
        self.refresh_conflicts()

    def resolve_song(self, conflict_id, chosen_meta):
        app = App.get_running_app()
        self.conflict_mgr.resolve_song_conflict(conflict_id, chosen_meta, app.current_user.id)
        self.refresh_conflicts()

    def resolve_deletion(self, conflict_id, keep_active):
        app = App.get_running_app()
        self.conflict_mgr.resolve_deletion_conflict(conflict_id, keep_active, app.current_user.id)
        self.refresh_conflicts()


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "sync.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)