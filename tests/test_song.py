import os
import unittest
from app.core.app_config import AppConfig
from app.database.connection import DatabaseConnection
from app.services.user_service import UserService
from app.services.choir_service import ChoirService
from app.services.song_service import SongService
from app.core.exceptions import PermissionDeniedError, EmptySongContentError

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
        blocks_data = [{"type": "couplet", "content": "Content"}]
        song = self.song_service.create_song(
            choir_id=self.choir.id,
            title="Chant A Supprimer",
            blocks_data=blocks_data,
            created_by=self.user.id
        )
        
        # Logically delete
        self.song_service.logical_delete_song(song.id, self.user.id)
        
        # Retrieve and verify it is logically deleted
        deleted_song = self.song_service.get_song(song.id)
        self.assertEqual(deleted_song.is_deleted, 1)
        
        # Check it is in recycle bin list
        bin_items = self.song_service.get_recycle_bin_songs(self.choir.id)
        self.assertEqual(len(bin_items), 1)
        self.assertEqual(bin_items[0]["song"].uuid, song.uuid)
        
        # Restore song
        self.song_service.restore_song(song.uuid, self.user.id)
        restored = self.song_service.get_song(song.id)
        self.assertEqual(restored.is_deleted, 0)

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
        song = self.song_service.create_song(
            choir_id=self.choir.id, title="À purger",
            blocks_data=[{"type": "couplet", "content": "X"}], created_by=self.user.id)
        self.song_service.logical_delete_song(song.id, self.user.id)

        # The owner is ADMIN, so purge works
        count = self.song_service.purge_recycle_bin(self.choir.id, self.user.id, days_old=0)
        self.assertGreaterEqual(count, 1)
        self.assertEqual(len(self.song_service.get_recycle_bin_songs(self.choir.id)), 0)
