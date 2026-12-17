import gc
import os
import time
import unittest
import uuid
import weakref

from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivymd.app import MDApp

from app.core.app_config import AppConfig
from app.core.song_search import SongSearchIndex, normalize_search_text
from app.database.connection import DatabaseConnection
from app.models.choir import Choir
from app.models.program import Program
from app.models.song import Song
from app.models.user import User
from app.screens.choir.choir import ChoirCard
from app.screens.home.home import HomeScreen
from app.screens.members.members import MemberCard
from app.screens.programs.programs import ProgramCard
from app.services.choir_service import ChoirService
from app.services.song_service import SongService
from app.services.user_service import UserService
from app.themes.theme_manager import ThemeManager
from app.widgets.card_lifecycle import clear_layout_cards
from app.widgets.song_card import SongCard


class _DummyApp(MDApp):
    current_user = None
    current_choir = None

    def build(self):
        return None


def _ensure_dummy_app():
    app = App.get_running_app()
    if app is None:
        app = _DummyApp()
        App._running_app = app
    return app


class TestSongSummaryAndSearchIndex(unittest.TestCase):
    def setUp(self):
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_search_index.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.song_service = SongService()

        self.user = self.user_service.get_or_create_local_user(name="Search Tester")
        self.choir = self.choir_service.create_choir(
            name="Chorale Rapide", owner_id=self.user.id
        )
        self.cat_louange = self.song_service.create_category(
            self.choir.id, "Louange", self.user.id
        )
        self.cat_entree = self.song_service.create_category(
            self.choir.id, "Entrée", self.user.id
        )

        self.s1 = self.song_service.create_song(
            self.choir.id,
            "Alléluia Gloire",
            [{"type": "couplet", "content": "Paroles 1"}],
            category_id=self.cat_louange,
            created_by=self.user.id,
        )
        self.s2 = self.song_service.create_song(
            self.choir.id,
            "Venez Chantons",
            [{"type": "refrain", "content": "Paroles 2"}],
            category_id=self.cat_entree,
            created_by=self.user.id,
        )
        self.s3 = self.song_service.create_song(
            self.choir.id,
            "Éternel Bonheur",
            [{"type": "couplet", "content": "Paroles 3"}],
            category_id=self.cat_louange,
            created_by=self.user.id,
        )
        self.s4_deleted = self.song_service.create_song(
            self.choir.id,
            "Chant Supprimé",
            [{"type": "couplet", "content": "Paroles 4"}],
            category_id=self.cat_louange,
            created_by=self.user.id,
        )
        self.song_service.logical_delete_song(self.s4_deleted.id, self.user.id)
        self.song_service.add_favorite(self.user.id, self.s2.id)

    def tearDown(self):
        DatabaseConnection().close()
        db_path = AppConfig.get_db_path()
        if os.path.exists(db_path):
            try:
                os.remove(db_path)
            except OSError:
                pass
        AppConfig.DB_NAME = self.original_db_name
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

    def test_list_song_summaries_runs_single_query_with_fav_and_category(self):
        db = self.song_service.song_repo.db
        query_count = 0
        original_fetch_all = db.fetch_all

        def counting_fetch_all(query, params=()):
            nonlocal query_count
            query_count += 1
            return original_fetch_all(query, params)

        db.fetch_all = counting_fetch_all
        try:
            summaries = self.song_service.list_song_summaries(
                self.choir.id, user_id=self.user.id
            )
        finally:
            db.fetch_all = original_fetch_all

        self.assertEqual(query_count, 1)
        self.assertEqual([s.id for s in summaries], [self.s1.id, self.s2.id, self.s3.id])
        self.assertEqual(summaries[0].category_name, "Louange")
        self.assertFalse(summaries[0].is_favorite)
        self.assertTrue(summaries[1].is_favorite)
        self.assertEqual(summaries[0].blocks, [])

    def test_search_index_handles_accents_numbers_categories_and_prefix(self):
        summaries = self.song_service.list_song_summaries(
            self.choir.id, user_id=self.user.id
        )
        index = SongSearchIndex()
        index.set_songs(summaries)

        # Accent-insensitive live search + prefix narrowing
        self.assertEqual(normalize_search_text("Alléluia"), "alleluia")
        res1 = index.filter_items("al")
        self.assertEqual([item["song"].id for item in res1], [self.s1.id])
        res2 = index.filter_items("alle")
        self.assertEqual([item["song"].id for item in res2], [self.s1.id])
        res3 = index.filter_items("eter")
        self.assertEqual([item["song"].id for item in res3], [self.s3.id])

        # Number & padded number search
        res_num = index.filter_items("002")
        self.assertEqual([item["song"].id for item in res_num], [self.s2.id])

        # O(1) category filter + combined search
        res_cat = index.filter_items("", category_id=self.cat_louange)
        self.assertEqual([item["song"].id for item in res_cat], [self.s1.id, self.s3.id])
        res_cat_q = index.filter_items("gl", category_id=self.cat_louange)
        self.assertEqual([item["song"].id for item in res_cat_q], [self.s1.id])

        # O(1) favorite update
        index.update_favorite(self.s1.id, True)
        res_fav = index.filter_items("al")
        self.assertTrue(res_fav[0]["is_favorite"])


class TestCardLifecycleMemoryLeak(unittest.TestCase):
    def setUp(self):
        self.app = _ensure_dummy_app()
        self.tm = ThemeManager()
        self.initial_theme = self.tm.theme_style
        self.initial_observers = len(self.tm.get_property_observers("theme_style"))

    def tearDown(self):
        self.tm.theme_style = self.initial_theme
        gc.collect()

    def test_all_cards_unbind_and_are_garbage_collected_after_clear(self):
        container = BoxLayout()

        song = Song(
            id=1, uuid=str(uuid.uuid4()), choir_id=1, number=1, title="Test Chant"
        )
        song.category_name = "Louange"
        song.is_favorite = False
        choir = Choir(id=1, uuid=str(uuid.uuid4()), name="Chorale A")
        program = Program(
            id=1,
            uuid=str(uuid.uuid4()),
            choir_id=1,
            title="Culte",
            event_date="2026-12-20",
            status="PRIVATE",
        )
        user = User(id=1, uuid=str(uuid.uuid4()), name="Membre")

        cards = [
            SongCard(song=song),
            ChoirCard(choir=choir, role="ADMIN"),
            ProgramCard(program=program),
            MemberCard(user=user, role="MEMBER", is_self=True),
        ]
        refs = [weakref.ref(card) for card in cards]
        for card in cards:
            container.add_widget(card)

        self.assertEqual(
            len(self.tm.get_property_observers("theme_style")),
            self.initial_observers + 4,
        )

        # Switching theme while attached updates all 4 cards cleanly.
        self.tm.theme_style = "Dark" if self.initial_theme == "Light" else "Light"

        cards.clear()
        clear_layout_cards(container)
        gc.collect()

        self.assertEqual(
            len(self.tm.get_property_observers("theme_style")),
            self.initial_observers,
        )
        for ref in refs:
            self.assertIsNone(ref())


class TestHomeScreenInstantSearch(unittest.TestCase):
    def setUp(self):
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_home_rv.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

        self.app = _ensure_dummy_app()
        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.song_service = SongService()

        self.user = self.user_service.get_or_create_local_user(name="Home Tester")
        self.choir = self.choir_service.create_choir(
            name="Chorale Home", owner_id=self.user.id
        )
        self.cat_a = self.song_service.create_category(
            self.choir.id, "Adoration", self.user.id
        )
        self.cat_b = self.song_service.create_category(
            self.choir.id, "Action de grâce", self.user.id
        )

        for i in range(1, 201):
            cat_id = self.cat_a if i % 2 == 0 else self.cat_b
            title = f"Cantique Spécial {i}" if i == 150 else f"Chant Numéro {i}"
            self.song_service.create_song(
                self.choir.id,
                title,
                [{"type": "couplet", "content": f"Couplet {i}"}],
                category_id=cat_id,
                created_by=self.user.id,
            )

        self.app.current_user = self.user
        self.app.current_choir = self.choir

    def tearDown(self):
        self.app.current_user = None
        self.app.current_choir = None
        DatabaseConnection().close()
        db_path = AppConfig.get_db_path()
        if os.path.exists(db_path):
            try:
                os.remove(db_path)
            except OSError:
                pass
        AppConfig.DB_NAME = self.original_db_name
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

    def test_instant_search_and_category_filter_make_zero_sql_queries(self):
        screen = HomeScreen(name="home")
        screen.size = (400, 750)
        screen.on_pre_enter()
        for _ in range(5):
            Clock.tick()

        rv = screen.ids["songs_rv"]
        self.assertEqual(len(rv.data), 200)

        # Ensure live typing and category selection do NOT hit SQLite again.
        def fail_sql(*args, **kwargs):
            raise AssertionError("SQLite must not be queried during live search/filter")

        screen.song_service.list_song_summaries = fail_sql
        screen.song_service.search_songs = fail_sql
        screen.song_service.list_categories = fail_sql

        start = time.perf_counter()
        for prefix in ("c", "ca", "can", "canti", "cantique special"):
            screen._on_search_text(None, prefix)
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        self.assertEqual(len(rv.data), 1)
        self.assertEqual(rv.data[0]["song"].number, 150)
        self.assertLess(elapsed_ms, 50.0)

        screen._on_search_text(None, "")
        self.assertEqual(len(rv.data), 200)

        screen.select_category(self.cat_a)
        self.assertEqual(len(rv.data), 100)
        self.assertTrue(all(item["song"].category_id == self.cat_a for item in rv.data))
        self.assertFalse(
            screen._category_chips[self.cat_a].ids["chip_label"].bold
        )

        screen.select_category(None)
        self.assertEqual(len(rv.data), 200)


if __name__ == "__main__":
    unittest.main()
