import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from kivy.clock import Clock
from kivymd.uix.screen import MDScreen

from app.core.app_config import AppConfig
from app.core.lazy_screen_manager import LazyMDScreenManager
from app.database.connection import DatabaseConnection


class TestLazyScreenManager(unittest.TestCase):
    def test_startup_error_is_shown_instead_of_closing_the_app(self):
        from kivy.uix.textinput import TextInput
        from main import ChoralBookApp

        app = ChoralBookApp()
        with patch.object(
            app,
            "_build_inner",
            side_effect=RuntimeError("startup diagnostic"),
        ):
            screen = app.build()

        details = [
            widget
            for widget in screen.walk()
            if isinstance(widget, TextInput)
        ]
        self.assertEqual(len(details), 1)
        self.assertIn("startup diagnostic", details[0].text)

    def test_lazy_screen_instantiated_only_on_first_navigation(self):
        sm = LazyMDScreenManager()
        sm.add_widget(MDScreen(name="home"))

        calls = []

        def build_second(name):
            calls.append(name)
            return MDScreen(name=name)

        sm.register_lazy("second", build_second)

        self.assertEqual([s.name for s in sm.screens], ["home"])
        self.assertEqual(sm.screen_names, ["home", "second"])
        self.assertTrue(sm.has_screen("second"))
        self.assertEqual(calls, [])

        sm.current = "second"

        self.assertEqual(calls, ["second"])
        self.assertEqual(sm.current, "second")
        self.assertEqual([s.name for s in sm.screens], ["home", "second"])

        # Accessing the already-built screen again must not re-invoke the factory.
        same_screen = sm.get_screen("second")
        self.assertEqual(same_screen.name, "second")
        self.assertEqual(calls, ["second"])

    def test_choralbook_app_loads_only_home_at_startup(self):
        original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_lazy_startup.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None
        try:
            from main import ChoralBookApp

            app = ChoralBookApp()
            app._run_prepare()
            for _ in range(5):
                Clock.tick()

            self.assertEqual([s.name for s in app.tab_sm.screens], ["home"])
            self.assertEqual([s.name for s in app.root_sm.screens], ["main"])
            self.assertIn("sync", app.tab_sm.screen_names)
            self.assertIn("settings", app.root_sm.screen_names)

            # Switching tab and opening a secondary screen builds them lazily.
            app.nav_bar.switch_tab("choirs")
            self.assertEqual(app.tab_sm.current, "choirs")
            self.assertIn("choirs", [s.name for s in app.tab_sm.screens])
            self.assertNotIn("sync", [s.name for s in app.tab_sm.screens])

            app.nav_bar.switch_tab("home")
            home_screen = app.tab_sm.get_screen("home")
            home_screen.show_welcome_dialog()
            self.assertIsNotNone(home_screen._choir_dialog)
            home_screen._choir_dialog.dismiss()

            self.assertEqual(
                tuple(app.nav_bar.bg_color.rgba),
                (1.0, 1.0, 1.0, 0.85),
            )
            app.nav_bar.update_theme("Dark")
            self.assertEqual(
                tuple(app.nav_bar.bg_color.rgba),
                (18/255.0, 20/255.0, 29/255.0, 1.0),
            )

            home_screen.choir_service.create_choir(
                "Chorale de test",
                owner_id=app.current_user.id,
            )
            home_screen.show_welcome_dialog()
            self.assertIsNotNone(home_screen._choir_dialog)
            home_screen._choir_dialog.dismiss()

            app.open_screen("settings")
            self.assertEqual(app.root_sm.current, "settings")
            self.assertIn("settings", [s.name for s in app.root_sm.screens])

            app.go_back()
            self.assertEqual(app.root_sm.current, "main")
        finally:
            DatabaseConnection().close()
            db_path = AppConfig.get_db_path()
            if os.path.exists(db_path):
                try:
                    os.remove(db_path)
                except OSError:
                    pass
            AppConfig.DB_NAME = original_db_name
            DatabaseConnection._connection = None
            DatabaseConnection._instance = None

    def test_inactive_banner_distinguishes_selection_from_creation(self):
        from app.screens.choir import choir

        name_label = SimpleNamespace(text="")
        role_label = SimpleNamespace(text="")
        screen = SimpleNamespace(
            ids={
                "active_choir_name_lbl": name_label,
                "active_choir_role_lbl": role_label,
            },
            choir_service=Mock(),
        )
        app = SimpleNamespace(
            current_choir=None,
            current_user=SimpleNamespace(id=7),
        )

        with patch.object(choir.App, "get_running_app", return_value=app):
            screen.choir_service.list_user_choirs.return_value = [object()]
            choir.ChoirScreen.refresh_active_banner(screen)
            self.assertEqual(name_label.text, "Aucune chorale active")
            self.assertEqual(
                role_label.text,
                "Sélectionnez une chorale ci-dessous",
            )

            screen.choir_service.list_user_choirs.return_value = []
            choir.ChoirScreen.refresh_active_banner(screen)
            self.assertEqual(name_label.text, "Aucune chorale")
            self.assertEqual(
                role_label.text,
                "Créez une nouvelle chorale ci-dessous",
            )

    def test_home_no_choir_message_distinguishes_selection_from_creation(self):
        from app.screens.home import home

        screen = SimpleNamespace(choir_service=Mock())
        app = SimpleNamespace(current_user=SimpleNamespace(id=7))

        with patch.object(home.App, "get_running_app", return_value=app):
            screen.choir_service.list_user_choirs.return_value = [object()]
            self.assertEqual(
                home.HomeScreen._get_no_choir_message(screen),
                "Aucune chorale active.\n"
                "Sélectionnez une chorale pour continuer.",
            )

            screen.choir_service.list_user_choirs.return_value = []
            self.assertEqual(
                home.HomeScreen._get_no_choir_message(screen),
                "Aucune chorale n'existe encore.\n"
                "Créez votre première chorale pour commencer.",
            )


if __name__ == "__main__":
    unittest.main()
