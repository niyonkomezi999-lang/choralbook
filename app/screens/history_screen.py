from kivymd.uix.screen import MDScreen
from kivymd.uix.toolbar import MDTopAppBar
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.app import App
from kivy.metrics import dp
from app.services.song_service import SongService
from app.sync.conflict import ConflictManager


class HistoryScreen(MDScreen):
    """Historique d'activité, de synchronisation et conflits (Doc 5 §15, Doc 2 F080/F081)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.song_service = SongService()
        self.conflict_mgr = ConflictManager()
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")
        self.toolbar = MDTopAppBar(title="Historique", elevation=4,
                                   left_action_items=[["arrow-left", self.go_back]])
        main_layout.add_widget(self.toolbar)

        scroll = ScrollView(do_scroll_y=True)
        self.content = BoxLayout(orientation="vertical", spacing=dp(12), padding=dp(12), size_hint_y=None)
        self.content.bind(minimum_height=self.content.setter('height'))
        scroll.add_widget(self.content)
        main_layout.add_widget(scroll)
        self.add_widget(main_layout)

    def on_pre_enter(self, *args):
        self.refresh()

    def refresh(self):
        self.content.clear_widgets()
        app = App.get_running_app()
        if not app.current_choir:
            return

        # Activity log
        self.content.add_widget(MDLabel(text="Activité de la chorale", font_style="Subtitle1", bold=True))
        logs = self.song_service.get_activity_logs(app.current_choir.id)
        if logs:
            for log in logs[:30]:
                self.content.add_widget(MDLabel(
                    text=f"{log['created_at']} — {log.get('user_name') or '?'}: {log['action']} ({log['object_type']})",
                    font_style="Caption", theme_text_color="Secondary"))
        else:
            self.content.add_widget(MDLabel(text="Aucune activité enregistrée.", font_style="Caption", theme_text_color="Secondary"))

        # Sync history
        self.content.add_widget(MDLabel(text="Synchronisations", font_style="Subtitle1", bold=True))
        syncs = self.song_service.get_sync_history(app.current_choir.id)
        if syncs:
            for s in syncs:
                self.content.add_widget(MDLabel(
                    text=f"{s['finished_at']} — +{s['added_count']} / ~{s['updated_count']} / conflits {s['conflict_count']}",
                    font_style="Caption", theme_text_color="Secondary"))
        else:
            self.content.add_widget(MDLabel(text="Aucune synchronisation enregistrée.", font_style="Caption", theme_text_color="Secondary"))

        # Pending conflicts
        self.content.add_widget(MDLabel(text="Conflits en attente", font_style="Subtitle1", bold=True))
        conflicts = self.conflict_mgr.get_pending_conflicts()
        if conflicts:
            for c in conflicts:
                self.content.add_widget(MDLabel(
                    text=f"{c['type']} — {c['object_uuid'][:8]} ({c['status']})",
                    font_style="Caption", theme_text_color="Error"))
        else:
            self.content.add_widget(MDLabel(text="Aucun conflit en attente.", font_style="Caption", theme_text_color="Secondary"))

    def go_back(self, *args):
        App.get_running_app().goto_tab("settings")
