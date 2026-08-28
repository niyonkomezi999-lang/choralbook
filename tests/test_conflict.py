import os
import unittest
from app.core.app_config import AppConfig
from app.database.connection import DatabaseConnection
from app.services.user_service import UserService
from app.services.choir_service import ChoirService
from app.services.song_service import SongService
from app.repositories.song_repository import SongRepository
from app.sync.conflict import ConflictManager


class TestConflictResolution(unittest.TestCase):
    def setUp(self):
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_conflict_res.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.song_service = SongService()
        self.song_repo = SongRepository()
        self.conflict_mgr = ConflictManager()

        self.user = self.user_service.get_or_create_local_user(name="Conflict User")
        self.choir = self.choir_service.create_choir(name="Conflict Choir", owner_id=self.user.id)
        self.song = self.song_service.create_song(
            choir_id=self.choir.id, title="Chant Conflit",
            blocks_data=[{"type": "couplet", "content": "Local"}],
            created_by=self.user.id)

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

    def _first_conflict_id(self):
        return self.conflict_mgr.get_pending_conflicts()[0]["id"]

    def test_resolve_block_conflict(self):
        block = self.song.blocks[0]
        block_a = {"uuid": block.uuid, "type": block.type, "content": "Local", "version": block.version}
        block_b = {"uuid": block.uuid, "type": block.type, "content": "Distant", "version": block.version}
        self.conflict_mgr.add_conflict(block.uuid, "SONG_BLOCK", block_a, block_b)

        self.conflict_mgr.resolve_block_conflict(self._first_conflict_id(), block_b, self.user.id)

        persisted = self.song_repo.get_by_uuid(self.song.uuid)
        self.assertEqual(persisted.blocks[0].content, "Distant")
        self.assertEqual(len(self.conflict_mgr.get_pending_conflicts()), 0)

    def test_resolve_song_conflict(self):
        meta_a = {"title": "Local", "category_id": None}
        meta_b = {"title": "Distant", "category_id": None}
        self.conflict_mgr.add_conflict(self.song.uuid, "SONG", meta_a, meta_b)

        self.conflict_mgr.resolve_song_conflict(self._first_conflict_id(), meta_b, self.user.id)

        persisted = self.song_repo.get_by_uuid(self.song.uuid)
        self.assertEqual(persisted.title, "Distant")
        self.assertEqual(len(self.conflict_mgr.get_pending_conflicts()), 0)

    def test_resolve_deletion_conflict_keep_active(self):
        del_a = {"is_deleted": 0, "version": self.song.version}
        del_b = {"is_deleted": 1, "version": self.song.version}
        self.conflict_mgr.add_conflict(self.song.uuid, "SONG_DELETION", del_a, del_b)

        self.conflict_mgr.resolve_deletion_conflict(self._first_conflict_id(), keep_active=True, actor_user_id=self.user.id)

        persisted = self.song_repo.get_by_uuid(self.song.uuid)
        self.assertEqual(persisted.is_deleted, 0)
        self.assertEqual(len(self.song_repo.get_recycle_bin(self.choir.id)), 0)

    def test_resolve_deletion_conflict_keep_deleted(self):
        del_a = {"is_deleted": 0, "version": self.song.version}
        del_b = {"is_deleted": 1, "version": self.song.version}
        self.conflict_mgr.add_conflict(self.song.uuid, "SONG_DELETION", del_a, del_b)

        self.conflict_mgr.resolve_deletion_conflict(self._first_conflict_id(), keep_active=False, actor_user_id=self.user.id)

        persisted = self.song_repo.get_by_uuid(self.song.uuid)
        self.assertEqual(persisted.is_deleted, 1)
        self.assertEqual(len(self.song_repo.get_recycle_bin(self.choir.id)), 1)


if __name__ == "__main__":
    unittest.main()
