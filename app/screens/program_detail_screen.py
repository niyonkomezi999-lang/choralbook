from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDRaisedButton, MDIconButton, MDFlatButton
from kivymd.uix.toolbar import MDTopAppBar
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.dialog import MDDialog
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.app import App
from kivy.metrics import dp
from app.services.program_service import ProgramService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER


class ProgramDetailScreen(MDScreen):
    """Consultation / édition / suppression d'un programme (Doc 5 §10)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.program_service = ProgramService()
        self.choir_service = ChoirService()
        self._dialog = None
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")

        self.toolbar = MDTopAppBar(
            title="Programme",
            elevation=4,
            left_action_items=[["arrow-left", self.go_back]]
        )
        main_layout.add_widget(self.toolbar)

        scroll = ScrollView(do_scroll_y=True)
        self.content = BoxLayout(orientation="vertical", spacing=dp(12), padding=dp(12), size_hint_y=None)
        self.content.bind(minimum_height=self.content.setter('height'))
        scroll.add_widget(self.content)
        main_layout.add_widget(scroll)

        btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(48), padding=dp(12))
        self.edit_btn = MDRaisedButton(text="Modifier", on_release=self.go_edit)
        self.del_btn = MDRaisedButton(text="Supprimer", on_release=self.confirm_delete)
        btn_box.add_widget(self.edit_btn)
        btn_box.add_widget(self.del_btn)
        main_layout.add_widget(btn_box)

        self.add_widget(main_layout)

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        prog = app.current_program
        self.content.clear_widgets()
        if not prog:
            self.content.add_widget(MDLabel(text="Aucun programme sélectionné.", font_style="Body1"))
            self.edit_btn.disabled = True
            self.del_btn.disabled = True
            return

        # Seuls ADMIN / CHEF_DE_CHŒUR peuvent modifier ou supprimer.
        can_write = False
        if app.current_user and app.current_choir:
            role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
            can_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]

        self.edit_btn.disabled = not can_write
        self.del_btn.disabled = not can_write
        self.toolbar.title = prog.title

        info = MDCard(orientation="vertical", spacing=dp(6), padding=dp(12),
                      size_hint_y=None, height=dp(110), radius=[dp(12)] * 4)
        info.add_widget(MDLabel(text=f"Date: {prog.event_date}", font_style="Body1"))
        info.add_widget(MDLabel(text=f"Statut: {prog.status}", font_style="Caption", theme_text_color="Secondary"))
        info.add_widget(MDLabel(text=f"{len(prog.songs)} chant(s)", font_style="Caption", theme_text_color="Secondary"))
        self.content.add_widget(info)

        self.content.add_widget(MDLabel(text="Ordre des chants", font_style="Subtitle1", bold=True))
        for pos, (song, position, function) in [(i + 1, item) for i, item in enumerate(prog.songs)]:
            row = MDCard(orientation="horizontal", spacing=dp(8), padding=dp(10),
                         size_hint_y=None, height=dp(56), radius=[dp(8)] * 4)
            row.add_widget(MDLabel(text=f"{pos}. {function}", font_style="Body2", size_hint_x=0.4))
            row.add_widget(MDLabel(text=f"{song.number:03d} - {song.title}", font_style="Body1", size_hint_x=0.6))
            self.content.add_widget(row)

    def go_edit(self, instance):
        App.get_running_app().open_screen("program_edit")

    def confirm_delete(self, instance):
        app = App.get_running_app()
        prog = app.current_program
        if not prog:
            return

        def _delete(*a):
            try:
                self.program_service.delete_program(prog.id, app.current_user.id)
            except Exception as e:
                self._show_error(str(e))
                return
            finally:
                if self._dialog:
                    self._dialog.dismiss()
            app.goto_tab("programs")

        self._dialog = MDDialog(
            title="Supprimer le programme ?",
            text=f"« {prog.title} » sera définitivement supprimé. Cette action est irréversible.",
            buttons=[
                MDFlatButton(text="Annuler", on_release=lambda x: self._dismiss_dialog()),
                MDFlatButton(text="Supprimer", on_release=_delete),
            ],
        )
        self._dialog.open()

    def _dismiss_dialog(self):
        if self._dialog:
            self._dialog.dismiss()

    def _show_error(self, message):
        self._dialog = MDDialog(title="Erreur", text=message,
                                buttons=[MDFlatButton(text="OK", on_release=lambda x: self._dismiss_dialog())])
        self._dialog.open()

    def go_back(self, *args):
        App.get_running_app().goto_tab("programs")
