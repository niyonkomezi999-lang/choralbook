from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDIconButton, MDButtonText
from kivymd.uix.appbar import MDTopAppBar, MDTopAppBarLeadingButtonContainer, MDActionTopAppBarButton, MDTopAppBarTitle
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.app import App
from kivy.metrics import dp
from app.services.song_service import SongService
from app.services.choir_service import ChoirService
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER
from app.core.choir_manager import CurrentChoirManager


class RecycleScreen(MDScreen):
    """Corbeille : restauration et suppression définitive (Doc 5 §16, RM070/072)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.choir_service = ChoirService()
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")
        self.toolbar = MDTopAppBar(elevation=4)
        self.toolbar_title = MDTopAppBarTitle(text="Corbeille")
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

        # Admin actions (RM072)
        admin_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(44), padding=[dp(12), 0, dp(12), 0])
        self.purge_old_btn = MDButton(on_release=self.do_purge_old)
        self.purge_old_btn.add_widget(MDButtonText(text="Purger > 30 j"))
        self.empty_btn = MDButton(on_release=self.do_empty, md_bg_color=(0.8, 0.2, 0.2, 1))
        self.empty_btn.add_widget(MDButtonText(text="Tout vider"))
        admin_box.add_widget(self.purge_old_btn)
        admin_box.add_widget(self.empty_btn)
        main_layout.add_widget(admin_box)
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
        role = self.choir_service.get_user_role(app.current_choir.id, app.current_user.id)
        can_write = role in [ROLE_ADMIN, ROLE_CHOIR_MASTER]
        can_admin = role == ROLE_ADMIN
        self.purge_old_btn.disabled = not can_admin
        self.empty_btn.disabled = not can_admin

        items = self.song_service.get_recycle_bin_songs(app.current_choir.id)
        if not items:
            self.list_layout.add_widget(MDLabel(text="Corbeille vide.", font_style="Body"))
            return

        for item in items:
            song = item["song"]
            card = MDCard(orientation="vertical", spacing=dp(6), padding=dp(10),
                          size_hint_y=None, height=dp(110), radius=[dp(8)] * 4)
            card.add_widget(MDLabel(text=f"{song.number:03d} - {song.title}", font_style="Title", bold=True))
            who = item.get("deleted_by_name") or "?"
            card.add_widget(MDLabel(text=f"Supprimé le {item['deleted_at']} par {who}",
                                    font_style="Label", theme_text_color="Secondary"))
            btn_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(36))
            if can_write:
                btn_box.add_widget(MDButton(
                    text="Restaurer",
                    on_release=lambda x, u=song.uuid: self.do_restore(u)))
            if can_admin:
                btn_box.add_widget(MDButton(
                    text="Supprimer définitivement",
                    on_release=lambda x, u=song.uuid: self.do_purge(u)))
            card.add_widget(btn_box)
            self.list_layout.add_widget(card)

    def do_restore(self, song_uuid):
        app = App.get_running_app()
        self.song_service.restore_song(song_uuid, app.current_user.id)
        self.refresh()

    def do_purge(self, song_uuid):
        app = App.get_running_app()
        try:
            self.song_service.permanently_delete_song(app.current_choir.id, song_uuid, app.current_user.id)
        except Exception as e:
            self.list_layout.add_widget(MDLabel(text=f"Erreur: {e}", theme_text_color="Error"))
        self.refresh()

    def do_purge_old(self, instance):
        app = App.get_running_app()
        try:
            count = self.song_service.purge_recycle_bin(app.current_choir.id, app.current_user.id, days_old=30)
            self.refresh()
            if count:
                self.list_layout.add_widget(MDLabel(text=f"{count} chant(s) purgé(s)."))
        except Exception as e:
            self.list_layout.add_widget(MDLabel(text=f"Erreur: {e}", theme_text_color="Error"))

    def do_empty(self, instance):
        app = App.get_running_app()
        try:
            count = self.song_service.empty_recycle_bin_completely(app.current_choir.id, app.current_user.id)
            self.refresh()
            self.list_layout.add_widget(MDLabel(text=f"{count} chant(s) supprimé(s) définitivement."))
        except Exception as e:
            self.list_layout.add_widget(MDLabel(text=f"Erreur: {e}", theme_text_color="Error"))

    def go_back(self, *args):
        App.get_running_app().goto_tab("settings")
