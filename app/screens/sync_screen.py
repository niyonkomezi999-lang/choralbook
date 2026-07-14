from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDRaisedButton, MDIconButton
from kivymd.uix.textfield import MDTextField
from kivymd.uix.toolbar import MDTopAppBar
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import AsyncImage
from kivy.core.clipboard import Clipboard
from kivy.app import App
from kivy.metrics import dp
from kivy.clock import Clock
import os
import json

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
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")

        self.toolbar = MDTopAppBar(
            title="Synchronisation Hors-Ligne",
            elevation=4
        )
        main_layout.add_widget(self.toolbar)

        scroll = ScrollView(do_scroll_y=True)
        self.content = BoxLayout(orientation="vertical", spacing=dp(16), padding=dp(12), size_hint_y=None)
        self.content.bind(minimum_height=self.content.setter('height'))

        # Sync Status Panel
        self.status_card = MDCard(
            orientation="vertical", padding=dp(12), spacing=dp(6),
            size_hint_y=None, height=dp(100), radius=[dp(12)] * 4)
        self.status_lbl = MDLabel(text="Statut: Inactif", font_style="Subtitle1", bold=True)
        self.progress_lbl = MDLabel(text="Prêt à synchroniser", font_style="Body2", theme_text_color="Secondary")
        self.status_card.add_widget(self.status_lbl)
        self.status_card.add_widget(self.progress_lbl)
        self.content.add_widget(self.status_card)

        # Host (share) card
        host_card = MDCard(
            orientation="vertical", padding=dp(12), spacing=dp(10),
            size_hint_y=None, height=dp(330), radius=[dp(12)] * 4)
        host_card.add_widget(MDLabel(text="Hôte (Partager)", font_style="Subtitle2", bold=True))
        self.ip_lbl = MDLabel(text="Mon IP: --", font_style="Caption")

        self.qr_img = AsyncImage(size_hint_y=None, height=dp(160), allow_stretch=True,
                                 keep_ratio=True, source="")
        self.payload_lbl = MDLabel(text="", font_style="Caption", theme_text_color="Secondary")
        copy_btn = MDRaisedButton(text="Copier le code", on_release=self.copy_payload)
        host_btn = MDRaisedButton(text="Démarrer le Serveur", on_release=self.start_hosting)

        host_card.add_widget(self.ip_lbl)
        host_card.add_widget(self.qr_img)
        host_card.add_widget(self.payload_lbl)
        host_card.add_widget(copy_btn)
        host_card.add_widget(host_btn)
        self.content.add_widget(host_card)

        # Client (connect) card
        client_card = MDCard(
            orientation="vertical", padding=dp(12), spacing=dp(10),
            size_hint_y=None, height=dp(260), radius=[dp(12)] * 4)
        client_card.add_widget(MDLabel(text="Client (Se Connecter)", font_style="Subtitle2", bold=True))
        client_card.add_widget(MDLabel(
            text="Scannez / collez le code QR de l'hôte, ou saisissez son IP.",
            font_style="Caption", theme_text_color="Secondary"))
        self.payload_field = MDTextField(
            hint_text="Coller le code de session (QR)", mode="rectangle",
            size_hint_y=None, height=dp(48))
        self.peer_ip_field = MDTextField(
            hint_text="Adresse IP de l'hôte", text="127.0.0.1",
            size_hint_y=None, height=dp(48))
        connect_btn = MDRaisedButton(text="Se Connecter", on_release=self.start_connecting)
        scan_btn = MDRaisedButton(text="Scanner QR", on_release=self.open_scanner)
        client_card.add_widget(self.payload_field)
        client_card.add_widget(self.peer_ip_field)
        client_card.add_widget(connect_btn)
        client_card.add_widget(scan_btn)
        self.content.add_widget(client_card)

        # Conflicts list section
        self.content.add_widget(MDLabel(
            text="Conflits Détectés (A résoudre)", font_style="Subtitle1", bold=True,
            size_hint_y=None, height=dp(30)))
        self.conflicts_layout = BoxLayout(orientation="vertical", spacing=dp(10), size_hint_y=None)
        self.conflicts_layout.bind(minimum_height=self.conflicts_layout.setter('height'))
        self.content.add_widget(self.conflicts_layout)

        scroll.add_widget(self.content)
        main_layout.add_widget(scroll)
        self.add_widget(main_layout)

    def on_pre_enter(self, *args):
        self.ip_lbl.text = f"Mon IP locale: {QRManager.get_local_ip()}"
        self.refresh_conflicts()

    def _make_payload(self, app):
        return QRManager.generate_sync_payload(
            choir_uuid=app.current_choir.uuid,
            device_uuid=app.local_device_uuid
        )

    def start_hosting(self, instance):
        app = App.get_running_app()
        if not app.current_choir:
            return

        payload = self._make_payload(app)
        self.payload_lbl.text = payload
        qr_path = QRManager.render_qr_tempfile(payload)
        if qr_path:
            self._qr_path = qr_path
            self.qr_img.source = qr_path
            self.qr_img.reload()

        self.status_lbl.text = "Statut: Serveur Actif (Écoute...)"
        self.server_thread = SyncServer(
            choir_id=app.current_choir.id,
            user_id=app.current_user.id,
            on_progress=self._sync_progress,
            on_complete=self._sync_complete,
            on_error=self._sync_error
        )
        self.server_thread.start()

    def start_connecting(self, instance):
        app = App.get_running_app()
        if not app.current_choir:
            return

        ip = self.peer_ip_field.text.strip()
        port = 50001
        pasted = self.payload_field.text.strip()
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
        self.status_lbl.text = "Statut: Connexion en cours..."

    def copy_payload(self, instance):
        if self.payload_lbl.text:
            Clipboard.copy(self.payload_lbl.text)

    def open_scanner(self, instance):
        app = App.get_running_app()
        app.qr_scan_callback = lambda payload: self._on_scanned(payload)
        app.qr_scan_return = "sync"
        app.open_screen("qr_scanner")

    def _on_scanned(self, payload):
        self.payload_field.text = payload

    def _sync_progress(self, percent, message):
        Clock.schedule_once(lambda dt: self._set_progress(percent, message))

    def _set_progress(self, percent, message):
        self.progress_lbl.text = f"[{percent}%] {message}"

    def _sync_complete(self, added, updated, conflicts):
        Clock.schedule_once(lambda dt: self._set_complete(added, updated, conflicts))

    def _set_complete(self, added, updated, conflicts):
        self.status_lbl.text = "Statut: Synchronisation Terminée"
        self.progress_lbl.text = f"Ajoutés: {added} | Modifiés: {updated} | Conflits: {conflicts}"
        self.refresh_conflicts()

    def _sync_error(self, err_msg):
        Clock.schedule_once(lambda dt: self._set_error(err_msg))

    def _set_error(self, err_msg):
        self.status_lbl.text = "Statut: Échec"
        self.progress_lbl.text = f"Erreur: {err_msg}"

    def refresh_conflicts(self):
        self.conflicts_layout.clear_widgets()
        conflicts = self.conflict_mgr.get_pending_conflicts()

        if not conflicts:
            self.conflicts_layout.add_widget(MDLabel(
                text="Aucun conflit à résoudre.", font_style="Caption", theme_text_color="Secondary"))
            return

        for c in conflicts:
            conflict_card = MDCard(
                orientation="vertical", padding=dp(10), spacing=dp(8),
                size_hint_y=None, height=dp(180), radius=[dp(8)] * 4)
            if c["type"] == "SONG_BLOCK":
                block_a = c["version_a"]
                block_b = c["version_b"]
                title_lbl = MDLabel(
                    text=f"Conflit de Paroles - Bloc ID {c['object_uuid'][:8]}", bold=True, font_style="Body1")
                diff_lbl = MDLabel(
                    text=f"Version A (Locale): '{block_a['content']}'\nVersion B (Distante): '{block_b['content']}'",
                    font_style="Caption", theme_text_color="Secondary")
                btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(36))
                btn_a = MDRaisedButton(
                    text="Garder Locale (A)",
                    on_release=lambda x, cid=c["id"], b_data=block_a: self.resolve_conflict(cid, b_data))
                btn_b = MDRaisedButton(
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
                    text=f"Conflit de Métadonnées - Chant {c['object_uuid'][:8]}", bold=True, font_style="Body1")
                diff_lbl = MDLabel(
                    text=f"Version A (Locale): '{meta_a.get('title')}'\nVersion B (Distante): '{meta_b.get('title')}'",
                    font_style="Caption", theme_text_color="Secondary")
                btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(36))
                btn_a = MDRaisedButton(
                    text="Garder Locale (A)",
                    on_release=lambda x, cid=c["id"], m=meta_a: self.resolve_song(cid, m))
                btn_b = MDRaisedButton(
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
                    text=f"Conflit de Suppression - Chant {c['object_uuid'][:8]}", bold=True, font_style="Body1")
                state_a = "Actif" if not del_a.get("is_deleted") else "Supprimé"
                state_b = "Actif" if not del_b.get("is_deleted") else "Supprimé"
                diff_lbl = MDLabel(
                    text=f"Version A (Locale): {state_a}\nVersion B (Distante): {state_b}",
                    font_style="Caption", theme_text_color="Secondary")
                btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(36))
                btn_a = MDRaisedButton(
                    text="Garder Actif",
                    on_release=lambda x, cid=c["id"]: self.resolve_deletion(cid, True))
                btn_b = MDRaisedButton(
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
                    font_style="Caption", theme_text_color="Secondary"))
            self.conflicts_layout.add_widget(conflict_card)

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
