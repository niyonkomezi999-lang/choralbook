"""
ProgramDetailScreen — Logique métier uniquement
Design séparé dans program_detail.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/program_detail/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.dialog import MDDialog, MDDialogButtonContainer, MDDialogHeadlineText, MDDialogSupportingText
from kivy.uix.boxlayout import BoxLayout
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

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        prog = app.current_program
        content = self.ids.get("content")
        edit_btn = self.ids.get("edit_btn")
        del_btn = self.ids.get("del_btn")
        toolbar_title = self.ids.get("toolbar_title")
        if not content:
            return
        content.clear_widgets()
        if not prog:
            content.add_widget(MDLabel(text="Aucun programme sélectionné.", font_style="Body"))
            if edit_btn:
                edit_btn.disabled = True
            if del_btn:
                del_btn.disabled = True
            return

        # Seuls ADMIN / CHEF_DE_CHŒUR peuvent modifier ou supprimer.
        can_write = False
        if app.current_user and app.current_choir:
            role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
            can_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]

        if edit_btn:
            edit_btn.disabled = not can_write
        if del_btn:
            del_btn.disabled = not can_write
        if toolbar_title:
            toolbar_title.text = prog.title

        info = MDCard(orientation="vertical", spacing=dp(6), padding=dp(12),
                      size_hint_y=None, height=dp(110), radius=[dp(12)] * 4)
        info.add_widget(MDLabel(text=f"Date: {prog.event_date}", font_style="Body"))
        info.add_widget(MDLabel(text=f"Statut: {prog.status}", font_style="Label", theme_text_color="Secondary"))
        info.add_widget(MDLabel(text=f"{len(prog.songs)} chant(s)", font_style="Label", theme_text_color="Secondary"))
        content.add_widget(info)

        content.add_widget(MDLabel(text="Ordre des chants", font_style="Title", bold=True))
        for pos, (song, position, function) in [(i + 1, item) for i, item in enumerate(prog.songs)]:
            row = MDCard(orientation="horizontal", spacing=dp(8), padding=dp(10),
                         size_hint_y=None, height=dp(56), radius=[dp(8)] * 4)
            row.add_widget(MDLabel(text=f"{pos}. {function}", font_style="Body", size_hint_x=0.4))
            row.add_widget(MDLabel(text=f"{song.number:03d} - {song.title}", font_style="Body", size_hint_x=0.6))
            content.add_widget(row)

    def go_edit(self, instance=None):
        App.get_running_app().open_screen("program_edit")

    def confirm_delete(self, instance=None):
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
            MDDialogHeadlineText(text="Supprimer le programme ?"),
            MDDialogSupportingText(text=f"« {prog.title} » sera définitivement supprimé. Cette action est irréversible."),
            MDDialogButtonContainer(
                self._create_dialog_button("Annuler", self._dismiss_dialog),
                self._create_dialog_button("Supprimer", _delete),
            ),
        )
        self._dialog.open()

    def _dismiss_dialog(self):
        if self._dialog:
            self._dialog.dismiss()

    def _create_dialog_button(self, text, on_release):
        btn = MDButton(on_release=on_release)
        btn.add_widget(MDButtonText(text=text))
        return btn

    def _show_error(self, message):
        self._dialog = MDDialog(
            MDDialogHeadlineText(text="Erreur"),
            MDDialogSupportingText(text=message),
            MDDialogButtonContainer(
                self._create_dialog_button("OK", self._dismiss_dialog),
            ),
        )
        self._dialog.open()

    def go_back(self, *args):
        App.get_running_app().goto_tab("programs")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "program_detail.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)