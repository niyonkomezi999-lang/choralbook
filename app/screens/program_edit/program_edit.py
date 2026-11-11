"""
ProgramEditScreen — Logique métier et construction visuelle dynamique
Design séparé dans program_edit.kv (Doc 10 §5)
Kivy 2.3.1 / KivyMD 2.0.1.dev0
Structure : screens/program_edit/ (Doc 10 §5)
"""

from kivymd.uix.screen import MDScreen
from kivymd.uix.label import MDLabel, MDIcon
from kivymd.uix.selectioncontrol import MDCheckbox
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.factory import Factory
from kivy.uix.textinput import TextInput
from kivy.app import App
from kivy.metrics import dp
from kivy.graphics import Color, RoundedRectangle, Line
from app.core.exceptions import ChoralBookError
from app.services.program_service import ProgramService
from app.services.song_service import SongService
from app.core.constants import STATUS_PRIVATE, STATUS_SHARED, STATUS_OFFICIAL
from app.themes.theme_manager import ThemeManager
from app.widgets.song_card import (
    C_TITLE_LIGHT, C_TITLE_DARK,
    C_TEXT_MUTED_LIGHT, C_TEXT_MUTED_DARK,
    C_CARD_BORDER_LIGHT, C_CARD_BORDER_DARK,
    C_BADGE_BG_LIGHT, C_BADGE_BG_DARK, C_BADGE_TEXT
)

PROGRAM_FUNCTIONS = ['Entrée', 'Kyrie', 'Gloria', 'Offertoire', 'Communion', 'Sortie', 'Autre']
ADD_FUNCTION_OPTION = "+ Ajouter"

STATUS_CHOICES = [("Privé", STATUS_PRIVATE), ("Partagé", STATUS_SHARED), ("Officiel", STATUS_OFFICIAL)]


class ProgramFunctionSpinnerOption(SpinnerOption):
    """Dropdown option styled like the program function badge."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.font_size = "12sp"
        self.height = dp(40)
        self.size_hint_y = None
        self.halign = "center"
        self.valign = "middle"
        self.bind(
            pos=self._redraw,
            size=self._redraw,
            state=self._update_colors,
        )
        self._theme_manager = ThemeManager()
        self._theme_manager.bind(theme_style=self._on_theme_change)
        self._update_colors()

    def _on_theme_change(self, _manager, _style):
        self._update_colors()

    def _update_colors(self, *_args):
        is_dark = self._theme_manager.theme_style == "Dark"
        if is_dark:
            self._card_color = (
                (53/255, 43/255, 80/255, 1)
                if self.state == "down"
                else (30/255, 25/255, 52/255, 1)
            )
            self.color = C_TITLE_DARK
        else:
            self._card_color = (
                (224/255, 213/255, 255/255, 1)
                if self.state == "down"
                else (0.94, 0.92, 1, 1)
            )
            self.color = C_TITLE_LIGHT
        self._redraw()

    def _redraw(self, *_args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*getattr(self, "_card_color", (0.94, 0.92, 1, 1)))
            RoundedRectangle(
                pos=(self.x + dp(2), self.y + dp(2)),
                size=(max(0, self.width - dp(4)), max(0, self.height - dp(4))),
                radius=[dp(4)],
            )

    def on_parent(self, _instance, parent):
        if parent is None and hasattr(self, "_theme_manager"):
            self._theme_manager.unbind(theme_style=self._on_theme_change)


Factory.register(
    "ProgramFunctionSpinnerOption", cls=ProgramFunctionSpinnerOption
)


class AddFunctionModal(ModalView):
    """Dialog d'ajout de fonction assorti à la modale de suppression."""

    def __init__(self, on_add, on_cancel, **kwargs):
        kwargs.setdefault("size_hint", (0.88, None))
        kwargs.setdefault("auto_dismiss", True)
        kwargs.setdefault("background", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("overlay_color", (0, 0, 0, 0.55))
        super().__init__(**kwargs)

        self.on_add_callback = on_add
        self.on_cancel_callback = on_cancel
        self.height = dp(250)

        app = App.get_running_app()
        style = app.theme_cls.theme_style if app and hasattr(app, "theme_cls") else "Light"
        is_dark = style == "Dark"
        bg_color = (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
        border_color = (37/255, 42/255, 58/255, 0.8) if is_dark else (226/255, 232/255, 240/255, 1)
        title_color = C_TITLE_DARK if is_dark else C_TITLE_LIGHT
        muted_color = C_TEXT_MUTED_DARK if is_dark else C_TEXT_MUTED_LIGHT
        field_bg = (26/255, 29/255, 43/255, 1) if is_dark else (248/255, 250/255, 252/255, 1)
        cancel_bg = field_bg

        layout = BoxLayout(
            orientation="vertical", spacing=dp(14), padding=dp(20)
        )
        with layout.canvas.before:
            Color(*bg_color)
            self._rect = RoundedRectangle(pos=layout.pos, size=layout.size, radius=[dp(18)])
            Color(*border_color)
            self._border = Line(
                rounded_rectangle=(
                    layout.x + 0.5, layout.y + 0.5,
                    layout.width - 1, layout.height - 1, dp(18)
                ),
                width=1,
            )
        layout.bind(pos=self._update_card, size=self._update_card)

        header = BoxLayout(
            orientation="horizontal", spacing=dp(10),
            size_hint_y=None, height=dp(32)
        )
        icon_box = AnchorLayout(
            anchor_x="center", anchor_y="center",
            size_hint=(None, None), size=(dp(32), dp(32))
        )
        with icon_box.canvas.before:
            Color(124/255, 77/255, 255/255, 0.15)
            icon_rect = RoundedRectangle(
                pos=icon_box.pos, size=icon_box.size, radius=[dp(8)]
            )
        icon_box.bind(
            pos=lambda _inst, value: setattr(icon_rect, "pos", value),
            size=lambda _inst, value: setattr(icon_rect, "size", value),
        )
        icon_box.add_widget(MDIcon(
            icon="plus",
            theme_icon_color="Custom",
            icon_color=(124/255, 77/255, 255/255, 1),
            size_hint=(None, None),
            size=(dp(18), dp(18)),
            font_size="16sp",
            pos_hint={"center_y": .5},
        ))
        header.add_widget(icon_box)

        title = Label(
            text=f"[color={'#F4F4F5' if is_dark else '#0F172A'}][b]Ajouter une fonction[/b][/color]",
            markup=True, font_size="17sp", color=title_color,
            halign="left", valign="center",
        )
        title.bind(size=title.setter("text_size"))
        header.add_widget(title)
        layout.add_widget(header)

        supporting = Label(
            text="Saisissez le nom de la nouvelle fonction.",
            font_size="13sp", color=muted_color,
            size_hint_y=None, height=dp(20),
            halign="left", valign="center",
        )
        supporting.bind(size=supporting.setter("text_size"))
        layout.add_widget(supporting)

        field_box = BoxLayout(
            size_hint_y=None, height=dp(44),
            padding=[dp(10), dp(4), dp(10), dp(4)]
        )
        with field_box.canvas.before:
            Color(*field_bg)
            field_rect = RoundedRectangle(
                pos=field_box.pos, size=field_box.size, radius=[dp(10)]
            )
            Color(*border_color)
            field_border = Line(
                rounded_rectangle=(
                    field_box.x + 0.5, field_box.y + 0.5,
                    field_box.width - 1, field_box.height - 1, dp(10)
                ),
                width=1,
            )
        field_box.bind(
            pos=lambda _inst, value: self._update_field_rect(
                field_rect, field_border, field_box
            ),
            size=lambda _inst, value: self._update_field_rect(
                field_rect, field_border, field_box
            ),
        )
        self.field = TextInput(
            hint_text="Nom de la fonction",
            multiline=False,
            font_size="14sp",
            foreground_color=title_color,
            hint_text_color=muted_color,
            cursor_color=(124/255, 77/255, 255/255, 1),
            background_normal="",
            background_active="",
            background_color=(0, 0, 0, 0),
        )
        self.field.bind(on_text_validate=lambda *_: self._submit())
        field_box.add_widget(self.field)
        layout.add_widget(field_box)

        buttons = BoxLayout(
            orientation="horizontal", spacing=dp(10),
            size_hint_y=None, height=dp(42)
        )
        buttons.add_widget(self._make_button(
            "Annuler", cancel_bg, title_color,
            lambda *_: self._cancel()
        ))
        buttons.add_widget(self._make_button(
            "Ajouter", (124/255, 77/255, 255/255, 1), (1, 1, 1, 1),
            lambda *_: self._submit()
        ))
        layout.add_widget(buttons)
        self.add_widget(layout)

    @staticmethod
    def _make_button(text, background, foreground, on_release):
        button = Button(
            text=text, font_size="14sp", bold=True,
            color=foreground,
            background_normal="", background_down="",
            background_color=(0, 0, 0, 0),
            size_hint=(0.5, 1),
        )
        with button.canvas.before:
            Color(*background)
            rect = RoundedRectangle(
                pos=button.pos, size=button.size, radius=[dp(12)]
            )
        button.bind(
            pos=lambda _inst, value: setattr(rect, "pos", value),
            size=lambda _inst, value: setattr(rect, "size", value),
        )
        button.bind(on_release=on_release)
        return button

    @staticmethod
    def _update_field_rect(rect, border, widget):
        rect.pos = widget.pos
        rect.size = widget.size
        border.rounded_rectangle = (
            widget.x + 0.5, widget.y + 0.5,
            widget.width - 1, widget.height - 1, dp(10)
        )

    def _update_card(self, widget, *_args):
        self._rect.pos = widget.pos
        self._rect.size = widget.size
        self._border.rounded_rectangle = (
            widget.x + 0.5, widget.y + 0.5,
            widget.width - 1, widget.height - 1, dp(18)
        )

    def _submit(self):
        if self.on_add_callback:
            self.on_add_callback(self.field.text)

    def _cancel(self):
        self.dismiss()
        if self.on_cancel_callback:
            self.on_cancel_callback()


class ProgramEditScreen(MDScreen):
    """Création / édition d'un programme de célébration (Doc 5 §10, Doc 9 V2.5)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.program_service = ProgramService()
        self.song_service = SongService()
        self.selected = {}  # song_id -> function
        self.selected_function_uuids = {}
        self.selected_date = None
        self.search_query = ""
        self.read_only = False
        self._function_dialog = None

    def pick_date(self, instance=None):
        if self.read_only:
            return
        from kivymd.uix.pickers import MDModalDatePicker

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
            pass

        picker = MDModalDatePicker()
        picker.bind(on_ok=on_ok, on_cancel=on_cancel, on_edit=on_edit)
        picker.open()

    def on_pre_enter(self, *args):
        app = App.get_running_app()
        self.selected = {}
        self.selected_function_uuids = {}
        self.selected_date = None
        self.search_query = ""

        date_lbl = self.ids.get("date_lbl")
        title_field = self.ids.get("title_field")
        status_spin = self.ids.get("status_spin")
        status_lbl = self.ids.get("status_lbl")
        toolbar_title = self.ids.get("toolbar_title")
        search_field = self.ids.get("search_field")

        if search_field:
            search_field.text = ""
        if date_lbl:
            date_lbl.text = "Date: (à choisir)"
        if title_field:
            title_field.text = ""
        if status_spin:
            status_spin.text = "Privé"
        if status_lbl:
            status_lbl.text = "Statut: Privé"

        prog = app.current_program
        self.read_only = bool(
            prog and not self.program_service.can_edit_program(
                prog.id, app.current_user.id,
                getattr(app, "local_device_uuid", None)
            )
        )
        if prog:
            fresh_prog = self.program_service.get_program(prog.id)
            if fresh_prog:
                prog = fresh_prog
                app.current_program = fresh_prog

            if toolbar_title:
                toolbar_title.text = "Modifier le Programme"
            if title_field:
                title_field.text = prog.title
            if prog.event_date:
                self.selected_date = prog.event_date
                if date_lbl:
                    date_lbl.text = f"Date: {prog.event_date}"

            self.selected = {}
            if hasattr(prog, "songs") and prog.songs:
                for item in prog.songs:
                    if isinstance(item, (list, tuple)) and len(item) >= 3:
                        s_obj, pos_val, func_val = item[0], item[1], item[2]
                    elif isinstance(item, (list, tuple)) and len(item) == 2:
                        s_obj, func_val = item[0], item[1]
                        pos_val = len(self.selected) + 1
                    else:
                        s_obj, func_val = item, "Entrée"
                        pos_val = len(self.selected) + 1
                    self.selected[s_obj.id] = func_val
                    self.selected_function_uuids[s_obj.id] = prog.function_uuids.get(pos_val)

            status_label = next((lbl for lbl, val in STATUS_CHOICES if val == prog.status), "Privé")
            if status_spin:
                status_spin.text = status_label
            if status_lbl:
                status_lbl.text = f"Statut: {status_label}"
        else:
            if toolbar_title:
                toolbar_title.text = "Nouveau Programme"

        if title_field:
            title_field.disabled = self.read_only
        if status_spin:
            status_spin.disabled = self.read_only
        for save_id in ("save_btn_top", "save_btn_bottom"):
            save_btn = self.ids.get(save_id)
            if save_btn:
                save_btn.disabled = self.read_only
        for date_id in ("calendar_btn", "pick_date_btn"):
            date_btn = self.ids.get(date_id)
            if date_btn:
                date_btn.disabled = self.read_only
        self.refresh_songs()

    def on_search_text(self, text):
        self.search_query = text
        self.refresh_songs(search_query=text)

    def refresh_songs(self, search_query=None):
        if search_query is None:
            search_query = self.search_query

        songs_layout = self.ids.get("songs_layout")
        selected_count_lbl = self.ids.get("selected_count_lbl")

        if selected_count_lbl:
            selected_count_lbl.text = f"{len(self.selected)} chant(s) sélectionné(s)"

        if not songs_layout:
            return
        songs_layout.clear_widgets()

        app = App.get_running_app()
        if not app.current_choir:
            return

        songs = self.song_service.get_songs_by_choir(app.current_choir.id)

        # Filtrage éventuel
        if search_query.strip():
            q = search_query.lower().strip()
            songs = [
                s for s in songs
                if q in s.title.lower() or q in f"{s.number:03d}" or q in str(s.number)
            ]

        theme_style = getattr(ThemeManager(), "theme_style", "Light")
        is_dark = (theme_style == "Dark")
        function_rows = self.program_service.get_program_functions(
            app.current_choir.id, include_archived=True
        )
        selectable_functions = [
            row["name"] for row in function_rows
            if not row["is_archived"]
            or row["name"].casefold() in {
                name.casefold() for name in self.selected.values()
            }
        ]

        for s in songs:
            is_selected = s.id in self.selected
            row = BoxLayout(
                orientation="horizontal",
                spacing=dp(10),
                padding=[dp(10), dp(8), dp(10), dp(8)],
                size_hint_y=None,
                height=dp(56)
            )

            # Style de fond de carte du chant
            bg_color = (30/255, 25/255, 52/255, 1) if (is_selected and is_dark) else (
                (245/255, 240/255, 255/255, 1) if is_selected else (
                    (18/255, 20/255, 29/255, 1) if is_dark else (1, 1, 1, 1)
                )
            )
            border_color = (124/255, 77/255, 255/255, 1) if is_selected else (
                C_CARD_BORDER_DARK if is_dark else C_CARD_BORDER_LIGHT
            )
            line_width = 1.5 if is_selected else 1.0

            with row.canvas.before:
                Color(*bg_color)
                rect = RoundedRectangle(pos=row.pos, size=row.size, radius=[dp(12)])
                Color(*border_color)
                border = Line(rounded_rectangle=(row.x + 0.5, row.y + 0.5, row.width - 1, row.height - 1, dp(12)), width=line_width)

            def _update_rect(instance, value, r=rect, b=border):
                r.pos = instance.pos
                r.size = instance.size
                b.rounded_rectangle = (instance.x + 0.5, instance.y + 0.5, instance.width - 1, instance.height - 1, dp(12))

            row.bind(pos=_update_rect, size=_update_rect)

            # Checkbox
            chk = MDCheckbox(
                size_hint=(None, None),
                size=(dp(32), dp(32)),
                pos_hint={"center_y": .5},
                active=is_selected
            )
            chk.bind(active=lambda inst, val, sid=s.id: self._on_toggle(sid, val))
            chk.disabled = self.read_only

            # Badge Numéro
            num_str = f"{s.number:03d}" if isinstance(s.number, int) else str(s.number or "—")
            badge_box = AnchorLayout(anchor_x="center", anchor_y="center", size_hint=(None, None), size=(dp(36), dp(32)), pos_hint={"center_y": .5})
            badge_bg = C_BADGE_BG_DARK if is_dark else C_BADGE_BG_LIGHT
            with badge_box.canvas.before:
                Color(*badge_bg)
                b_rect = RoundedRectangle(pos=badge_box.pos, size=badge_box.size, radius=[dp(8)])
            badge_box.bind(pos=lambda inst, val, r=b_rect: setattr(r, 'pos', val), size=lambda inst, val, r=b_rect: setattr(r, 'size', val))

            num_lbl = MDLabel(
                text=num_str,
                font_size="12sp",
                bold=True,
                halign="center",
                valign="center",
                theme_text_color="Custom",
                text_color=C_BADGE_TEXT,
                size_hint=(1, 1)
            )
            badge_box.add_widget(num_lbl)

            # Titre du chant
            title_lbl = MDLabel(
                text=s.title,
                font_size="14sp",
                bold=True,
                halign="left",
                valign="center",
                shorten=True,
                max_lines=1,
                theme_text_color="Custom",
                text_color=C_TITLE_DARK if is_dark else C_TITLE_LIGHT,
                pos_hint={"center_y": .5}
            )

            # Rôle / Fonction Spinner
            selected_function = self.selected.get(s.id, "Entrée")
            func_spin = Spinner(
                text=selected_function,
                values=tuple(selectable_functions + [ADD_FUNCTION_OPTION]),
                option_cls="ProgramFunctionSpinnerOption",
                size_hint=(None, None),
                width=dp(105),
                height=dp(36),
                pos_hint={"center_y": .5},
                font_size="12sp",
                background_normal="",
                background_color=(26/255, 29/255, 43/255, 1) if is_dark else (0.94, 0.92, 1, 1),
                color=C_TITLE_DARK if is_dark else C_TITLE_LIGHT
            )
            func_spin.disabled = self.read_only
            func_spin.bind(text=lambda inst, val, sid=s.id: self._on_func(sid, val))

            row.add_widget(chk)
            row.add_widget(badge_box)
            row.add_widget(title_lbl)
            row.add_widget(func_spin)
            songs_layout.add_widget(row)

    def _on_toggle(self, song_id, active):
        if active:
            if song_id not in self.selected:
                self.selected[song_id] = 'Entrée'
                self.selected_function_uuids.pop(song_id, None)
        else:
            self.selected.pop(song_id, None)
            self.selected_function_uuids.pop(song_id, None)

        selected_count_lbl = self.ids.get("selected_count_lbl")
        if selected_count_lbl:
            selected_count_lbl.text = f"{len(self.selected)} chant(s) sélectionné(s)"

        self.refresh_songs()

    def _on_func(self, song_id, value):
        if value == ADD_FUNCTION_OPTION:
            self._show_new_function_dialog(song_id)
            return
        self.selected_function_uuids.pop(song_id, None)
        if song_id not in self.selected:
            self.selected[song_id] = value
            self.refresh_songs()
        else:
            self.selected[song_id] = value
        app = App.get_running_app()
        if app and app.current_choir:
            function = next((
                row for row in self.program_service.get_program_functions(
                    app.current_choir.id, include_archived=True
                ) if row["name"].casefold() == value.casefold()
            ), None)
            if function:
                self.selected_function_uuids[song_id] = function["uuid"]

    def _show_new_function_dialog(self, song_id):
        if self._function_dialog:
            self._function_dialog.dismiss()
        self._function_dialog = AddFunctionModal(
            on_add=lambda name: self._add_function(song_id, name),
            on_cancel=self._cancel_function_dialog,
        )
        self._function_dialog.open()

    def _add_function(self, song_id, name):
        app = App.get_running_app()
        try:
            function = self.program_service.create_program_function(
                app.current_choir.id, name, app.current_user.id
            )
        except (ChoralBookError, ValueError) as exc:
            date_lbl = self.ids.get("date_lbl")
            if date_lbl:
                date_lbl.text = f"Erreur: {exc}"
            return
        self.selected[song_id] = function["name"]
        self.selected_function_uuids[song_id] = function["uuid"]
        self._dismiss_function_dialog()
        self.refresh_songs()

    def _dismiss_function_dialog(self):
        if self._function_dialog:
            self._function_dialog.dismiss()
            self._function_dialog = None

    def _cancel_function_dialog(self):
        self._dismiss_function_dialog()
        self.refresh_songs()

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
        prog = app.current_program
        if prog and self.read_only:
            date_lbl.text = "Ce programme partagé est en lecture seule."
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
            songs_data.append({
                "song_id": song_id,
                "position": i,
                "function": func,
                "function_uuid": self.selected_function_uuids.get(song_id),
            })

        status = self._current_status()
        try:
            if prog:
                self.program_service.update_program(
                    prog.id, title, self.selected_date, songs_data, status,
                    actor_user_id=app.current_user.id,
                    device_uuid=getattr(app, "local_device_uuid", None))
                app.current_program = self.program_service.get_program(prog.id)
            else:
                new_prog = self.program_service.create_program(
                    app.current_choir.id, title, self.selected_date, songs_data,
                    None, app.current_user.id, status,
                    device_uuid=getattr(app, "local_device_uuid", None))
                app.current_program = new_prog
        except (ChoralBookError, ValueError) as e:
            date_lbl.text = f"Erreur: {e}"
            return

        if hasattr(app, "go_back") and hasattr(app, "navigation_stack") and app.navigation_stack:
            app.go_back()
        elif hasattr(app, "goto_tab"):
            app.goto_tab("programs")

    def go_back(self, *args):
        app = App.get_running_app()
        if hasattr(app, "go_back") and hasattr(app, "navigation_stack") and app.navigation_stack:
            app.go_back()
        elif hasattr(app, "goto_tab"):
            app.goto_tab("programs")


# ── Chargement automatique du fichier KV (design séparé — Doc 10 §5) ─────────
from kivy.lang import Builder
import os as _os

_kv_path = _os.path.join(_os.path.dirname(__file__), "program_edit.kv")
if _os.path.exists(_kv_path):
    Builder.load_file(_kv_path)