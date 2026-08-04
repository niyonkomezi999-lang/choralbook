"""
ProgramEditScreen — Logique métier uniquement
Design séparé dans program_edit.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/program_edit/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.button import MDButton, MDButtonText
from kivymd.uix.label import MDLabel
from kivymd.uix.selectioncontrol import MDCheckbox
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.spinner import Spinner
from kivy.app import App
from kivy.metrics import dp
from app.services.program_service import ProgramService
from app.services.song_service import SongService
from app.core.constants import STATUS_PRIVATE, STATUS_SHARED, STATUS_OFFICIAL

PROGRAM_FUNCTIONS = ['Entrée', 'Kyrie', 'Gloria', 'Offertoire', 'Communion', 'Sortie', 'Autre']

STATUS_CHOICES = [("Privé", STATUS_PRIVATE), ("Partagé", STATUS_SHARED), ("Officiel", STATUS_OFFICIAL)]


class ProgramEditScreen(MDScreen):
    """Création / édition d'un programme de célébration (Doc 5 §10, Doc 9 V2.5)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.program_service = ProgramService()
        self.song_service = SongService()
        self.selected = {}  # song_id -> function
        self.selected_date = None

    def pick_date(self, instance=None):
        from kivymd.uix.pickers import MDModalDatePicker
        from datetime import date

        def on_ok(instance, *args):
            selected = picker.get_date()
            if selected:
                value = selected[0]
                self.selected_date = value.strftime("%Y-%m-%d")
                date_lbl = self.ids.get("date_lbl")
                if date_lbl:
                    date_lbl.text = f"Date: {self.selected_date}"
            picker.dismiss()

        def on_cancel(instance, *args):
            picker.dismiss()

        def on_edit(instance, *args):
            # L'icône stylo ouvre l'édition de la date en texte
            # Le picker gère cela automatiquement, pas besoin d'action spéciale
            pass

        picker = MDModalDatePicker()
        picker.bind(on_ok=on_ok, on_cancel=on_cancel, on_edit=on_edit)
        picker.open()

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        self.selected = {}
        self.selected_date = None
        date_lbl = self.ids.get("date_lbl")
        title_field = self.ids.get("title_field")
        status_spin = self.ids.get("status_spin")
        status_lbl = self.ids.get("status_lbl")
        toolbar_title = self.ids.get("toolbar_title")

        if date_lbl:
            date_lbl.text = "Date: (à choisir)"
        if title_field:
            title_field.text = ""
        if status_spin:
            status_spin.text = "Privé"
        if status_lbl:
            status_lbl.text = "Statut: Privé"

        prog = app.current_program
        if prog:
            if toolbar_title:
                toolbar_title.text = "Modifier le Programme"
            if title_field:
                title_field.text = prog.title
            if prog.event_date:
                self.selected_date = prog.event_date
                if date_lbl:
                    date_lbl.text = f"Date: {prog.event_date}"
            self.selected = {s.id: func for s, pos, func in prog.songs}
            status_label = next((lbl for lbl, val in STATUS_CHOICES if val == prog.status), "Privé")
            if status_spin:
                status_spin.text = status_label
            if status_lbl:
                status_lbl.text = f"Statut: {status_label}"
        else:
            if toolbar_title:
                toolbar_title.text = "Nouveau Programme"

        self.refresh_songs()

    def refresh_songs(self):
        songs_layout = self.ids.get("songs_layout")
        if not songs_layout:
            return
        songs_layout.clear_widgets()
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
            songs_layout.add_widget(row)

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
        status_lbl = self.ids.get("status_lbl")
        if status_lbl:
            status_lbl.text = f"Statut: {value}"

    def _current_status(self):
        status_spin = self.ids.get("status_spin")
        if status_spin:
            return next((val for lbl, val in STATUS_CHOICES if lbl == status_spin.text), STATUS_PRIVATE)
        return STATUS_PRIVATE

    def save_program(self, instance=None):
        app = App.get_running_app()
        if not app.current_choir:
            return
        title_field = self.ids.get("title_field")
        date_lbl = self.ids.get("date_lbl")
        if not title_field or not date_lbl:
            return
        title = title_field.text.strip()
        if not title:
            date_lbl.text = "Titre requis !"
            return
        if not self.selected_date:
            date_lbl.text = "Date requise !"
            return
        if not self.selected:
            date_lbl.text = "Ajoutez au moins un chant."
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
            date_lbl.text = f"Erreur: {e}"
            return
        app.goto_tab("programs")

    def go_back(self, *args):
        App.get_running_app().goto_tab("programs")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "program_edit.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)