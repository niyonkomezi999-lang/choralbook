from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDRaisedButton, MDIconButton
from kivymd.uix.textfield import MDTextField
from kivymd.uix.toolbar import MDTopAppBar
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.button import MDRaisedButton, MDIconButton
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import AsyncImage
from kivy.core.clipboard import Clipboard
from kivy.app import App
from kivy.metrics import dp
from app.services.choir_service import ChoirService
from app.sync.qr import QRManager
from app.core.constants import role_label

class ChoirScreen(MDScreen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.choir_service = ChoirService()
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")
        
        # Toolbar
        self.toolbar = MDTopAppBar(
            title="Mes Chorales",
            elevation=4
        )
        main_layout.add_widget(self.toolbar)
        
        scroll = ScrollView(do_scroll_y=True)
        content = BoxLayout(orientation="vertical", spacing=dp(16), padding=dp(12), size_hint_y=None)
        content.bind(minimum_height=content.setter('height'))
        
        # Choirs list container
        self.choirs_layout = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        self.choirs_layout.bind(minimum_height=self.choirs_layout.setter('height'))
        content.add_widget(self.choirs_layout)
        
        # Creation / Join Form
        form_card = MDCard(
            orientation="vertical",
            spacing=dp(10),
            padding=dp(12),
            size_hint_y=None,
            height=dp(220),
            radius=[dp(12), dp(12), dp(12), dp(12)]
        )
        
        self.choir_name_field = MDTextField(
            hint_text="Nom de la nouvelle chorale",
            size_hint_y=None,
            height=dp(48)
        )
        create_btn = MDRaisedButton(
            text="Créer une Chorale",
            on_release=self.create_choir
        )
        
        self.join_code_field = MDTextField(
            hint_text="Code d'invitation (UUID)",
            size_hint_y=None,
            height=dp(48)
        )
        join_btn = MDRaisedButton(
            text="Rejoindre une Chorale",
            on_release=self.join_choir
        )
        scan_btn = MDRaisedButton(
            text="Scanner QR",
            on_release=self.open_scanner
        )
        
        form_card.add_widget(self.choir_name_field)
        form_card.add_widget(create_btn)
        form_card.add_widget(self.join_code_field)
        form_card.add_widget(join_btn)
        form_card.add_widget(scan_btn)
        
        content.add_widget(form_card)

        # Invitation QR card (for the active choir)
        self.invite_card = MDCard(
            orientation="vertical", spacing=dp(8), padding=dp(12),
            size_hint_y=None, height=dp(250), radius=[dp(12)] * 4)
        self.invite_card.add_widget(MDLabel(
            text="Code d'invitation de la chorale active", font_style="Subtitle2", bold=True))
        self.invite_qr = AsyncImage(size_hint_y=None, height=dp(150),
                                    allow_stretch=True, keep_ratio=True, source="")
        self.invite_payload = MDLabel(text="", font_style="Caption", theme_text_color="Secondary")
        self.invite_copy = MDRaisedButton(text="Copier le code", on_release=self.copy_invite)
        self.invite_card.add_widget(self.invite_qr)
        self.invite_card.add_widget(self.invite_payload)
        self.invite_card.add_widget(self.invite_copy)
        content.add_widget(self.invite_card)

        members_btn = MDRaisedButton(text="Gérer les membres", on_release=self.open_members)
        content.add_widget(members_btn)

        scroll.add_widget(content)
        main_layout.add_widget(scroll)
        
        self.add_widget(main_layout)

    def open_members(self, instance):
        App.get_running_app().open_screen("members")

    def open_scanner(self, instance):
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
        if app.current_choir:
            payload = QRManager.generate_choir_invite(app.current_choir.uuid)
            self.invite_payload.text = payload
            qr_path = QRManager.render_qr_tempfile(payload)
            if qr_path:
                self.invite_qr.source = qr_path
                self.invite_qr.reload()
            self.invite_card.opacity = 1
            self.invite_card.disabled = False
        else:
            self.invite_payload.text = ""
            self.invite_qr.source = ""
            self.invite_card.opacity = 0
            self.invite_card.disabled = True

    def copy_invite(self, instance):
        if self.invite_payload.text:
            Clipboard.copy(self.invite_payload.text)

    def refresh_list(self):
        self.choirs_layout.clear_widgets()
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
            title_lbl = MDLabel(text=choir.name, font_style="Subtitle1", bold=True)
            role_lbl = MDLabel(text=f"Rôle: {role_label(role)}", font_style="Caption", theme_text_color="Secondary")
            info_layout.add_widget(title_lbl)
            info_layout.add_widget(role_lbl)
            
            card.add_widget(info_layout)
            
            # If active, display check icon
            if is_active:
                check_icon = MDIconButton(icon="check-circle", theme_text_color="Primary")
                card.add_widget(check_icon)
                
            self.choirs_layout.add_widget(card)

    def select_choir(self, choir):
        app = App.get_running_app()
        app.current_choir = choir
        self.refresh_list()

    def create_choir(self, instance):
        app = App.get_running_app()
        name = self.choir_name_field.text.strip()
        if name:
            self.choir_service.create_choir(name, owner_id=app.current_user.id)
            self.choir_name_field.text = ""
            self.refresh_list()

    def join_choir(self, instance):
        app = App.get_running_app()
        raw = self.join_code_field.text.strip()
        if not raw:
            return
        data = QRManager.parse_sync_payload(raw)
        if data is None:
            return
        if QRManager.is_expired(data):
            self.join_code_field.text = ""
            return
        uuid_str = data.get("choir_uuid")
        if not uuid_str:
            return
        try:
            self.choir_service.join_choir(uuid_str, app.current_user.id)
            self.join_code_field.text = ""
            self.refresh_list()
        except Exception:
            pass
