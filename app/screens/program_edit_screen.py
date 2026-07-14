from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDRaisedButton, MDIconButton
from kivymd.uix.textfield import MDTextField
from kivymd.uix.toolbar import MDTopAppBar
from kivymd.uix.card import MDCard
from kivymd.uix.label import MDLabel
from kivymd.uix.selectioncontrol import MDCheckbox
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.app import App
from kivy.metrics import dp
from datetime import datetime
from app.services.program_service import ProgramService
from app.services.song_service import SongService
from app.core.constants import STATUS_PRIVATE, STATUS_SHARED, STATUS_OFFICIAL

PROGRAM_FUNCTIONS = ['Entrée', 'Kyrie', 'Gloria', 'Offertoire', 'Communion', 'Sortie', 'Autre']

# Libellés affichés -> valeurs de statut stockées (Doc 5 §10).
STATUS_CHOICES = [("Privé", STATUS_PRIVATE), ("Partagé", STATUS_SHARED), ("Officiel", STATUS_OFFICIAL)]


class ProgramEditScreen(MDScreen):
    """Création / édition d'un programme de célébration (Doc 5 §10, Doc 9 V2.5)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.program_service = ProgramService()
        self.song_service = SongService()
        self.selected = {}  # song_id -> function
        self.selected_date = None
        self.build_ui()

    def build_ui(self):
        main_layout = BoxLayout(orientation="vertical")

        self.toolbar = MDTopAppBar(
            title="Nouveau Programme",
            elevation=4,
            left_action_items=[["arrow-left", self.go_back]]
        )
        main_layout.add_widget(self.toolbar)

        scroll = ScrollView(do_scroll_y=True)
        self.content = BoxLayout(orientation="vertical", spacing=dp(12), padding=dp(12), size_hint_y=None)
        self.content.bind(minimum_height=self.content.setter('height'))

        self.title_field = MDTextField(hint_text="Titre du programme", mode="outlined",
                                        size_hint_y=None, height=dp(56))
        self.content.add_widget(self.title_field)

        date_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(48))
        self.date_lbl = MDLabel(text="Date: (à choisir)", font_style="Body1")
        date_btn = MDRaisedButton(text="Choisir la date", on_release=self.pick_date)
        date_box.add_widget(self.date_lbl)
        date_box.add_widget(date_btn)
        self.content.add_widget(date_box)

        self.content.add_widget(MDLabel(text="Chants du programme", font_style="Subtitle1", bold=True))
        self.songs_layout = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self.songs_layout.bind(minimum_height=self.songs_layout.setter('height'))
        self.content.add_widget(self.songs_layout)

        self.content.add_widget(MDLabel(text="Visibilité", font_style="Subtitle1", bold=True))
        status_box = BoxLayout(orientation="horizontal", spacing=dp(10), size_hint_y=None, height=dp(48))
        self.status_lbl = MDLabel(text="Statut: Privé", font_style="Body1", size_hint_x=0.5)
        self.status_spin = Spinner(
            text="Privé",
            values=tuple(label for label, _ in STATUS_CHOICES),
            size_hint=(None, None), width=dp(130), height=dp(44))
        self.status_spin.bind(text=self._on_status)
        status_box.add_widget(self.status_lbl)
        status_box.add_widget(self.status_spin)
        self.content.add_widget(status_box)

        save_btn = MDRaisedButton(text="Enregistrer", on_release=self.save_program)
        self.content.add_widget(save_btn)

        scroll.add_widget(self.content)
        main_layout.add_widget(scroll)
        self.add_widget(main_layout)

    def pick_date(self, instance):
        from kivymd.uix.pickers import MDDatePicker

        def on_date(instance, value, date_value):
            self.selected_date = date_value.strftime("%Y-%m-%d")
            self.date_lbl.text = f"Date: {self.selected_date}"

        picker = MDDatePicker()
        picker.bind(on_save=on_date)
        picker.open()

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        self.selected = {}
        self.selected_date = None
        self.date_lbl.text = "Date: (à choisir)"
        self.title_field.text = ""
        self.status_spin.text = "Privé"
        self.status_lbl.text = "Statut: Privé"

        prog = app.current_program
        if prog:
            self.toolbar.title = "Modifier le Programme"
            self.title_field.text = prog.title
            if prog.event_date:
                self.selected_date = prog.event_date
                self.date_lbl.text = f"Date: {prog.event_date}"
            self.selected = {s.id: func for s, pos, func in prog.songs}
            status_label = next((lbl for lbl, val in STATUS_CHOICES if val == prog.status), "Privé")
            self.status_spin.text = status_label
            self.status_lbl.text = f"Statut: {status_label}"
        else:
            self.toolbar.title = "Nouveau Programme"

        self.refresh_songs()

    def refresh_songs(self):
        self.songs_layout.clear_widgets()
        app = App.get_running_app()
        if not app.current_choir:
            return
        songs = self.song_service.get_songs_by_choir(app.current_choir.id)
        for s in songs:
            row = BoxLayout(orientation="horizontal", spacing=dp(8), size_hint_y=None, height=dp(48))
            chk = MDCheckbox(size_hint=(None, None), size=(dp(36), dp(36)),
                             active=s.id in self.selected)
            chk.bind(active=lambda inst, val, sid=s.id: self._on_toggle(sid, val))
            title = MDLabel(text=f"{s.number:03d} - {s.title}", size_hint_x=0.5)
            func_spin = Spinner(
                text=self.selected.get(s.id, 'Entrée'),
                values=tuple(PROGRAM_FUNCTIONS),
                size_hint=(None, None), width=dp(110), height=dp(44))
            func_spin.bind(text=lambda inst, val, sid=s.id: self._on_func(sid, val))
            row.add_widget(chk)
            row.add_widget(title)
            row.add_widget(func_spin)
            self.songs_layout.add_widget(row)

    def _on_toggle(self, song_id, active):
        if active:
            if song_id not in self.selected:
                self.selected[song_id] = 'Entrée'
        else:
            self.selected.pop(song_id, None)

    def _on_func(self, song_id, value):
        if song_id in self.selected:
            self.selected[song_id] = value

    def _on_status(self, instance, value):
        self.status_lbl.text = f"Statut: {value}"

    def _current_status(self):
        return next((val for lbl, val in STATUS_CHOICES if lbl == self.status_spin.text), STATUS_PRIVATE)

    def save_program(self, instance):
        app = App.get_running_app()
        if not app.current_choir:
            return
        title = self.title_field.text.strip()
        if not title:
            self.date_lbl.text = "Titre requis !"
            return
        if not self.selected_date:
            self.date_lbl.text = "Date requise !"
            return
        if not self.selected:
            self.date_lbl.text = "Ajoutez au moins un chant."
            return

        songs_data = []
        for i, (song_id, func) in enumerate(self.selected.items(), start=1):
            songs_data.append({"song_id": song_id, "position": i, "function": func})

        prog = app.current_program
        status = self._current_status()
        try:
            if prog:
                self.program_service.update_program(
                    prog.id, title, self.selected_date, songs_data, status,
                    actor_user_id=app.current_user.id)
            else:
                self.program_service.create_program(
                    app.current_choir.id, title, self.selected_date, songs_data,
                    None, app.current_user.id, status)
        except Exception as e:
            self.date_lbl.text = f"Erreur: {e}"
            return
        app.goto_tab("programs")

    def go_back(self, *args):
        App.get_running_app().goto_tab("programs")
