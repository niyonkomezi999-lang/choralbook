import uuid
from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDIconButton, MDButtonText
from kivymd.uix.textfield import MDTextField
from kivymd.uix.appbar import MDTopAppBar, MDTopAppBarLeadingButtonContainer, MDActionTopAppBarButton, MDTopAppBarTitle
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.dialog import MDDialog, MDDialogButtonContainer, MDDialogHeadlineText, MDDialogSupportingText
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.app import App
from kivy.metrics import dp
from app.services.choir_service import ChoirService
from app.services.user_service import UserService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER, ALL_ROLES, role_label
from app.core.choir_manager import CurrentChoirManager

ROLE_CHOICES = [(role_label(r), r) for r in ALL_ROLES]


class MembersScreen(MDScreen):
    """Gestion des membres et rôles d'une chorale (Doc 5 §12, Doc 7)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.choir_service = ChoirService()
        self.user_service = UserService()
        self._dialog = None
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")
        self.toolbar = MDTopAppBar(elevation=4)
        self.toolbar_title = MDTopAppBarTitle(text="Membres de la chorale")
        self.toolbar.add_widget(self.toolbar_title)
        leading_container = MDTopAppBarLeadingButtonContainer()
        back_btn = MDActionTopAppBarButton(icon="arrow-left", on_release=self.go_back)
        leading_container.add_widget(back_btn)
        self.toolbar.add_widget(leading_container)
        main_layout.add_widget(self.toolbar)

        scroll = ScrollView(do_scroll_y=True)
        self.list_layout = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(12), size_hint_y=None)
        self.list_layout.bind(minimum_height=self.list_layout.setter('height'))
        scroll.add_widget(self.list_layout)
        main_layout.add_widget(scroll)
        self.add_widget(main_layout)

    def on_pre_enter(self, *args):
        self.refresh()
        CurrentChoirManager().bind(on_choir_changed=self._on_choir_changed)

    def on_leave(self, *args):
        CurrentChoirManager().unbind(on_choir_changed=self._on_choir_changed)

    def _on_choir_changed(self, manager, choir):
        self.refresh()

    def refresh(self):
        self.list_layout.clear_widgets()
        app = App.get_running_app()
        if not app.current_choir:
            return
        self.toolbar_title.text = f"Membres — {app.current_choir.name}"
        my_role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
        is_admin = my_role == ROLE_ADMIN

        members = self.choir_service.get_members(app.current_choir.id)
        self.list_layout.add_widget(MDLabel(
            text=f"{len(members)} membre(s)", font_style="Title", role="medium", bold=True))

        # Admin: add a member by UUID
        if is_admin:
            add_card = MDCard(orientation="horizontal", spacing=dp(8), padding=dp(10),
                              size_hint_y=None, height=dp(60), radius=[dp(8)] * 4)
            self.add_uuid_field = MDTextField(hint_text="UUID utilisateur à ajouter",
                                              size_hint_x=0.7, size_hint_y=None, height=dp(48))
            add_card.add_widget(self.add_uuid_field)
            add_btn = MDButton(style="elevated", on_release=self.add_member)
            add_btn.add_widget(MDButtonText(text="Ajouter"))
            add_card.add_widget(add_btn)
            self.list_layout.add_widget(add_card)

        for user, role, joined in members:
            card = MDCard(orientation="horizontal", spacing=dp(10), padding=dp(10),
                          size_hint_y=None, height=dp(64), radius=[dp(8)] * 4)
            info = BoxLayout(orientation="vertical")
            info.add_widget(MDLabel(text=user.name, font_style="Title", role="medium", bold=True))
            info.add_widget(MDLabel(text=f"Rôle: {role_label(role)}", font_style="Label", theme_text_color="Hint"))
            card.add_widget(info)

            if is_admin:
                spin = Spinner(text=role_label(role),
                               values=tuple(lbl for lbl, _ in ROLE_CHOICES),
                               size_hint=(None, None), width=dp(150), height=dp(44))
                uid = user.id
                spin.bind(text=lambda inst, val, u=uid: self.change_role(u, val))
                card.add_widget(spin)

                if user.id != app.current_user.id:
                    card.add_widget(MDButton(
                        text="Retirer", style="elevated", on_release=lambda x, u=user: self.confirm_remove(u)))
            else:
                card.add_widget(MDLabel(text=role_label(role), font_style="Body", role="large"))
            self.list_layout.add_widget(card)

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
            MDDialogSupportingText(text=f"Retirer {user.name} de la chorale ?"),
            MDDialogButtonContainer(
                self._create_dialog_button("Annuler", self._dismiss, "text"),
                self._create_dialog_button("Retirer", _remove, "text"),
            ),
        )
        self._dialog.open()

    def _dismiss(self):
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
