import os
import unittest

from kivy.clock import Clock
from kivymd.uix.screen import MDScreen

from app.core.app_config import AppConfig
from app.core.lazy_screen_manager import LazyMDScreenManager
from app.database.connection import DatabaseConnection


class TestLazyScreenManager(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
