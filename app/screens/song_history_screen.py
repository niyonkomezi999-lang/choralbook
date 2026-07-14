import json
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
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER


class SongHistoryScreen(MDScreen):
    """Historique des versions d'un chant et restauration (RM080/081/082)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self._dialog = None
        self.build_ui()

    def build_ui(self):
        main = BoxLayout(orientation="vertical")
        self.toolbar = MDTopAppBar(
            title="Historique du chant", elevation=4,
            left_action_items=[["arrow-left", self.go_back]])
        main.add_widget(self.toolbar)

        scroll = ScrollView(do_scroll_y=True)
        self.content = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(12), size_hint_y=None)
        self.content.bind(minimum_height=self.content.setter('height'))
        scroll.add_widget(self.content)
        main.add_widget(scroll)
        self.add_widget(main)

    def on_pre_enter(self, *args):
        self.refresh()

    def refresh(self):
        self.content.clear_widgets()
        app = App.get_running_app()
        song = app.current_song
        if not song:
            self.content.add_widget(MDLabel(text="Aucun chant sélectionné.", font_style="Body1"))
            return
        self.toolbar.title = f"Historique — {song.title}"

        can_write = False
        if app.current_user and app.current_choir:
            role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
            can_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]

        versions = self.song_service.get_song_history(song.uuid)
        if not versions:
            self.content.add_widget(MDLabel(
                text="Aucune version enregistrée.", font_style="Caption", theme_text_color="Secondary"))
            return

        for rec in versions:
            data = json.loads(rec["data"]) if rec.get("data") else {}
            title = data.get("title", "?")
            n_blocks = len(data.get("blocks", []))
            card = MDCard(orientation="horizontal", spacing=dp(8), padding=dp(10),
                          size_hint_y=None, height=dp(70), radius=[dp(8)] * 4)
            info = BoxLayout(orientation="vertical", size_hint_x=0.6)
            info.add_widget(MDLabel(text=f"Version {rec['version']} — {title}", font_style="Body1"))
            info.add_widget(MDLabel(
                text=f"Modifié le {rec['modified_at']} · {n_blocks} bloc(s)",
                font_style="Caption", theme_text_color="Secondary"))
            card.add_widget(info)
            if can_write:
                card.add_widget(MDRaisedButton(
                    text="Restaurer", on_release=lambda x, v=rec['version']: self.confirm_restore(v)))
            self.content.add_widget(card)

    def confirm_restore(self, version):
        app = App.get_running_app()
        song = app.current_song

        def _restore(*a):
            try:
                self.song_service.restore_version(song.uuid, version, app.current_user.id)
            except Exception as e:
                self._show_error(str(e))
                return
            finally:
                if self._dialog:
                    self._dialog.dismiss()
            app.open_screen("song_detail")

        self._dialog = MDDialog(
            title="Restaurer cette version ?",
            text=f"La version {version} remplacera le contenu actuel du chant.",
            buttons=[
                MDFlatButton(text="Annuler", on_release=lambda x: self._dismiss()),
                MDFlatButton(text="Restaurer", on_release=_restore),
            ])
        self._dialog.open()

    def _dismiss(self):
        if self._dialog:
            self._dialog.dismiss()

    def _show_error(self, message):
        self._dialog = MDDialog(
            title="Erreur", text=message,
            buttons=[MDFlatButton(text="OK", on_release=lambda x: self._dismiss())])
        self._dialog.open()

    def go_back(self, *args):
        App.get_running_app().open_screen("song_detail")
