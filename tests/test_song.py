import os
import unittest
from app.core.app_config import AppConfig
from app.database.connection import DatabaseConnection
from app.services.user_service import UserService
from app.services.choir_service import ChoirService
from app.services.song_service import SongService
from app.core.exceptions import (
    CategoryInUseError, PermissionDeniedError, EmptySongContentError
)

class TestSongService(unittest.TestCase):
    def setUp(self):
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_songs.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None
        
        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.song_service = SongService()
        
        # Setup mock user and choir
        self.user = self.user_service.get_or_create_local_user(name="Test User")
        self.choir = self.choir_service.create_choir(name="Test Choir", owner_id=self.user.id)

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

    def test_create_song_success(self):
        blocks_data = [
            {"type": "couplet", "content": "Couplet 1 paroles"},
            {"type": "refrain", "content": "Refrain paroles"}
        ]
        song = self.song_service.create_song(
            choir_id=self.choir.id,
            title="Chant Test 1",
            blocks_data=blocks_data,
            created_by=self.user.id
        )
        self.assertIsNotNone(song.id)
        self.assertEqual(song.number, 1)
        self.assertEqual(len(song.blocks), 2)
        
        # Check second song gets number 2
        song2 = self.song_service.create_song(
            choir_id=self.choir.id,
            title="Chant Test 2",
            blocks_data=blocks_data,
            created_by=self.user.id
        )
        self.assertEqual(song2.number, 2)

    def test_create_category_when_missing_and_reuse_existing(self):
        self.assertIsNone(
            self.song_service.song_repo.get_category_by_name(
                self.choir.id, "Nouvelle catégorie"
            )
        )

        category_id = self.song_service.create_category(
            self.choir.id, "Nouvelle catégorie", self.user.id
        )

        self.assertIsNotNone(category_id)
        self.assertEqual(
            self.song_service.create_category(
                self.choir.id, " Nouvelle catégorie ", self.user.id
            ),
            category_id,
        )

    def test_apply_synced_category_when_name_is_missing(self):
        category_id, changed = self.song_service.song_repo.apply_synced_category(
            "synced-category-uuid",
            self.choir.id,
            "Catégorie synchronisée",
            self.user.id,
        )

        self.assertTrue(changed)
        category = self.song_service.song_repo.get_category_by_id(category_id)
        self.assertEqual(category["name"], "Catégorie synchronisée")

    def test_create_song_empty_title_fails(self):
        blocks_data = [{"type": "couplet", "content": "Content"}]
        with self.assertRaises(EmptySongContentError):
            self.song_service.create_song(
                choir_id=self.choir.id,
                title="",
                blocks_data=blocks_data,
                created_by=self.user.id
            )

    def test_logical_delete_and_restore(self):
        category_id = self.song_service.create_category(
            self.choir.id, "Louange", self.user.id
        )
        blocks_data = [{"type": "couplet", "content": "Content"}]
        song = self.song_service.create_song(
            choir_id=self.choir.id,
            title="Chant A Supprimer",
            blocks_data=blocks_data,
            category_id=category_id,
            created_by=self.user.id
        )
        
        # Logically delete
        self.song_service.logical_delete_song(song.id, self.user.id)
        
        # Retrieve and verify it is logically deleted
        deleted_song = self.song_service.get_song(song.id)
        self.assertEqual(deleted_song.is_deleted, 1)
        self.assertEqual(deleted_song.category_id, category_id)
        self.assertIsNotNone(self.song_service.song_repo.get_category_by_id(category_id))
        with self.assertRaises(CategoryInUseError):
            self.song_service.delete_category(
                self.choir.id, category_id, self.user.id
            )
        
        # Check it is in recycle bin list
        bin_items = self.song_service.get_recycle_bin_songs(self.choir.id)
        self.assertEqual(len(bin_items), 1)
        self.assertEqual(bin_items[0]["song"].uuid, song.uuid)
        
        # Restore song
        self.song_service.restore_song(song.uuid, self.user.id)
        restored = self.song_service.get_song(song.id)
        self.assertEqual(restored.is_deleted, 0)
        self.assertEqual(restored.category_id, category_id)
        self.assertIn(
            category_id,
            [category["id"] for category in self.song_service.list_categories(self.choir.id)],
        )

    def test_category_used_only_by_deleted_song_is_hidden_until_restore(self):
        category_id = self.song_service.create_category(
            self.choir.id, "Psaume", self.user.id
        )
        song = self.song_service.create_song(
            choir_id=self.choir.id,
            title="Chant supprimé",
            blocks_data=[{"type": "couplet", "content": "Paroles"}],
            category_id=category_id,
            created_by=self.user.id,
        )

        self.song_service.logical_delete_song(song.id, self.user.id)

        visible_ids = [
            category["id"]
            for category in self.song_service.list_categories(self.choir.id)
        ]
        all_ids = [
            category["id"]
            for category in self.song_service.list_all_categories(self.choir.id)
        ]
        self.assertNotIn(category_id, visible_ids)
        self.assertIn(category_id, all_ids)

        self.song_service.restore_song(song.uuid, self.user.id)
        visible_ids = [
            category["id"]
            for category in self.song_service.list_categories(self.choir.id)
        ]
        self.assertIn(category_id, visible_ids)

    def test_version_history_and_restore(self):
        blocks_v1 = [{"type": "couplet", "content": "Version 1"}]
        song = self.song_service.create_song(
            choir_id=self.choir.id, title="Chant Historique",
            blocks_data=blocks_v1, created_by=self.user.id)
        self.assertEqual(song.version, 1)

        # Modify -> creates version 2
        self.song_service.update_song(
            song.id, "Chant Historique", [{"type": "couplet", "content": "Version 2"}],
            None, self.user.id)
        updated = self.song_service.get_song(song.id)
        self.assertEqual(updated.blocks[0].content, "Version 2")
        self.assertEqual(updated.version, 2)

        # History must contain both versions
        versions = self.song_service.get_song_history(song.uuid)
        self.assertGreaterEqual(len(versions), 2)

        # Restore version 1
        self.song_service.restore_version(song.uuid, 1, self.user.id)
        restored = self.song_service.get_song(song.id)
        self.assertEqual(restored.blocks[0].content, "Version 1")

    def test_purge_recycle_bin_admin_only(self):
        category_id = self.song_service.create_category(
            self.choir.id, "À purger", self.user.id
        )
        song = self.song_service.create_song(
            choir_id=self.choir.id, title="À purger",
            blocks_data=[{"type": "couplet", "content": "X"}],
            category_id=category_id, created_by=self.user.id)
        self.song_service.logical_delete_song(song.id, self.user.id)
        self.assertIsNotNone(self.song_service.song_repo.get_category_by_id(category_id))

        # The owner is ADMIN, so purge works
        count = self.song_service.purge_recycle_bin(self.choir.id, self.user.id, days_old=0)
        self.assertGreaterEqual(count, 1)
        self.assertEqual(len(self.song_service.get_recycle_bin_songs(self.choir.id)), 0)
        self.assertIsNone(self.song_service.song_repo.get_category_by_id(category_id))

    def test_category_is_deleted_only_after_its_last_song_is_purged(self):
        category_id = self.song_service.create_category(
            self.choir.id, "Partagée", self.user.id
        )
        songs = [
            self.song_service.create_song(
                choir_id=self.choir.id,
                title=f"Chant {number}",
                blocks_data=[{"type": "couplet", "content": "Paroles"}],
                category_id=category_id,
                created_by=self.user.id,
            )
            for number in (1, 2)
        ]

        self.song_service.logical_delete_song(songs[0].id, self.user.id)
        self.song_service.permanently_delete_song(
            self.choir.id, songs[0].uuid, self.user.id
        )
        self.assertIsNotNone(self.song_service.song_repo.get_category_by_id(category_id))

        self.song_service.logical_delete_song(songs[1].id, self.user.id)
        self.assertIsNotNone(self.song_service.song_repo.get_category_by_id(category_id))
        self.song_service.permanently_delete_song(
            self.choir.id, songs[1].uuid, self.user.id
        )
        self.assertIsNone(self.song_service.song_repo.get_category_by_id(category_id))

    def test_chorus_color_violet(self):
        from app.themes.theme_manager import ThemeManager
        tm = ThemeManager()
        tm.theme_style = "Light"
        self.assertEqual(tm.get_chorus_color(), "#673AB7")
        tm.theme_style = "Dark"
        self.assertEqual(tm.get_chorus_color(), "#B388FF")

    def test_blocks_couplet_refrain_types(self):
        blocks_data = [
            {"type": "couplet", "content": "Paroles couplet 1"},
            {"type": "refrain", "content": "Paroles refrain"},
            {"type": "couplet", "content": "Paroles couplet 2"}
        ]
        song = self.song_service.create_song(
            choir_id=self.choir.id,
            title="Chant Couplets Refrains",
            blocks_data=blocks_data,
            created_by=self.user.id
        )
        self.assertEqual(len(song.blocks), 3)
        self.assertEqual(song.blocks[0].type, "couplet")
        self.assertEqual(song.blocks[1].type, "refrain")
        self.assertEqual(song.blocks[2].type, "couplet")

    def test_chorus_label_inline_verse_number(self):
        from unittest.mock import patch
        from app.themes.theme_manager import ThemeManager
        tm = ThemeManager()
        tm.theme_style = "Light"
        chorus_color = tm.get_chorus_color()
        self.assertEqual(chorus_color, "#673AB7")

        with patch("kivymd.uix.label.MDLabel.__init__", return_value=None):
            from app.widgets.chorus_label import ChorusLabel
            lbl = ChorusLabel.__new__(ChorusLabel)
            lbl.theme_mgr = tm
            lbl.block_type = "couplet"
            lbl.text_content = "Première ligne"
            lbl.font_size_val = 20
            lbl.verse_number = 1
            lbl._render_text()
    def test_couplet_and_refrain_block_widgets(self):
        from unittest.mock import patch
        from app.themes.theme_manager import ThemeManager
        tm = ThemeManager()
        tm.theme_style = "Light"

        with patch("kivymd.uix.label.MDLabel.__init__", return_value=None), \
             patch("kivy.uix.boxlayout.BoxLayout.__init__", return_value=None), \
             patch("kivy.uix.anchorlayout.AnchorLayout.__init__", return_value=None), \
             patch("kivy.uix.widget.Widget.__init__", return_value=None):
            from app.widgets.chorus_label import CoupletBlockWidget, RefrainBlockWidget
            w1 = CoupletBlockWidget.__new__(CoupletBlockWidget)
            w1.verse_number = 1
            w1.text_content = "Paroles couplet"
            w1.font_size_val = 20
            w1.theme_mgr = tm
            w1._on_theme_change(None, "Light")
            self.assertEqual(w1.verse_number, 1)

            w2 = RefrainBlockWidget.__new__(RefrainBlockWidget)
            w2.text_content = "Paroles refrain"
            w2.font_size_val = 20
            w2.theme_mgr = tm
            w2._on_theme_change(None, "Light")
            self.assertEqual(w2.text_content, "Paroles refrain")

