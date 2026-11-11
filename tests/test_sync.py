import os
import unittest
import json
from app.core.app_config import AppConfig
from app.database.connection import DatabaseConnection
from app.models.song import Song
from app.models.song_block import SongBlock
from app.sync.compare import CatalogComparer
from app.sync.merge import merge_songs

class TestSyncEngine(unittest.TestCase):
    def setUp(self):
        # We don't necessarily need a database file to test raw comparer/merger logic
        # as they take standard Python objects, but we'll init test database config just in case.
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_sync.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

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

    def test_merge_no_conflict_different_blocks(self):
        # Setup two versions of a song where different blocks were modified
        block1_uuid = "block-1111"
        block2_uuid = "block-2222"
        song_uuid = "song-5555"
        
        # Local version (A): block 1 modified
        blocks_a = [
            SongBlock(uuid=block1_uuid, song_id=1, order_number=1, type="couplet", content="Couplet 1 - Modifié localement", version=2),
            SongBlock(uuid=block2_uuid, song_id=1, order_number=2, type="refrain", content="Refrain - Original", version=1)
        ]
        song_a = Song(uuid=song_uuid, choir_id=1, number=1, title="Gloria", version=2, blocks=blocks_a)
        
        # Remote version (B): block 2 modified
        blocks_b = [
            SongBlock(uuid=block1_uuid, song_id=2, order_number=1, type="couplet", content="Couplet 1 - Original", version=1),
            SongBlock(uuid=block2_uuid, song_id=2, order_number=2, type="refrain", content="Refrain - Modifié à distance", version=2)
        ]
        song_b = Song(uuid=song_uuid, choir_id=1, number=1, title="Gloria", version=2, blocks=blocks_b)
        
        # Execute merge
        result = merge_songs(song_a, song_b)
        
        # Verify
        self.assertFalse(result.has_conflict)
        self.assertEqual(len(result.song.blocks), 2)
        
        # Verify block 1 matches modified A (local) and block 2 matches modified B (remote)
        blocks_dict = {b.uuid: b for b in result.song.blocks}
        self.assertEqual(blocks_dict[block1_uuid].content, "Couplet 1 - Modifié localement")
        self.assertEqual(blocks_dict[block1_uuid].version, 2)
        self.assertEqual(blocks_dict[block2_uuid].content, "Refrain - Modifié à distance")
        self.assertEqual(blocks_dict[block2_uuid].version, 2)

    def test_merge_conflict_same_block(self):
        # Setup two versions of a song where the same block was modified independently
        block_uuid = "block-1111"
        song_uuid = "song-5555"
        
        # Local version (A)
        blocks_a = [
            SongBlock(uuid=block_uuid, song_id=1, order_number=1, type="couplet", content="Couplet 1 - Version A", version=2)
        ]
        song_a = Song(uuid=song_uuid, choir_id=1, number=1, title="Gloria", version=2, blocks=blocks_a)
        
        # Remote version (B)
        blocks_b = [
            SongBlock(uuid=block_uuid, song_id=2, order_number=1, type="couplet", content="Couplet 1 - Version B", version=2)
        ]
        song_b = Song(uuid=song_uuid, choir_id=1, number=1, title="Gloria", version=2, blocks=blocks_b)
        
        # Execute merge
        result = merge_songs(song_a, song_b)
        
        # Verify conflict is detected
        self.assertTrue(result.has_conflict)
        self.assertEqual(len(result.conflicts), 1)
        self.assertEqual(result.conflicts[0]["object_uuid"], block_uuid)
        self.assertEqual(result.conflicts[0]["type"], "SONG_BLOCK")

    def test_compare_manifests(self):
        local_manifest = {
            "songs": [
                {"uuid": "song1", "version": 1, "is_deleted": 0, "updated_at": "2026-07-08 10:00:00"},
                {"uuid": "song2", "version": 2, "is_deleted": 0, "updated_at": "2026-07-08 10:00:00"}
            ],
            "categories": [],
            "programs": []
        }
        
        remote_manifest = {
            "songs": [
                {"uuid": "song1", "version": 2, "is_deleted": 0, "updated_at": "2026-07-08 10:30:00"}, # Remote has newer version
                {"uuid": "song2", "version": 2, "is_deleted": 0, "updated_at": "2026-07-08 10:00:00"}, # Same
                {"uuid": "song3", "version": 1, "is_deleted": 0, "updated_at": "2026-07-08 10:30:00"}  # New on remote
            ],
            "categories": [],
            "programs": []
        }
        
        comparison = CatalogComparer.compare_catalogs(local_manifest, remote_manifest)
        
        # We need to pull song1 (newer on remote) and song3 (missing locally)
        self.assertIn("song1", comparison["pull_songs"])
        self.assertIn("song3", comparison["pull_songs"])
        self.assertNotIn("song2", comparison["pull_songs"])
        
        # No local newer songs
        self.assertEqual(len(comparison["push_songs"]), 0)

    def test_merge_song_metadata_conflict(self):
        # Same version but divergent title -> real SONG conflict must be recorded
        block_uuid = "block-meta"
        song_uuid = "song-meta"
        blocks_a = [SongBlock(uuid=block_uuid, song_id=1, order_number=1, type="couplet", content="Identique", version=1)]
        song_a = Song(uuid=song_uuid, choir_id=1, number=1, title="Gloria A", category_id=1, version=2, blocks=blocks_a)
        blocks_b = [SongBlock(uuid=block_uuid, song_id=2, order_number=1, type="couplet", content="Identique", version=1)]
        song_b = Song(uuid=song_uuid, choir_id=1, number=1, title="Gloria B", category_id=2, version=2, blocks=blocks_b)

        result = merge_songs(song_a, song_b)

        self.assertTrue(result.has_conflict)
        song_conflicts = [c for c in result.conflicts if c["type"] == "SONG"]
        self.assertEqual(len(song_conflicts), 1)
        self.assertEqual(song_conflicts[0]["object_uuid"], song_uuid)

    def test_merge_deletion_conflict(self):
        # Same version, one side deleted -> SONG_DELETION conflict
        song_uuid = "song-del"
        song_a = Song(uuid=song_uuid, choir_id=1, number=1, title="Gloria", version=2, is_deleted=0, blocks=[])
        song_b = Song(uuid=song_uuid, choir_id=1, number=1, title="Gloria", version=2, is_deleted=1, blocks=[])

        result = merge_songs(song_a, song_b)

        self.assertTrue(result.has_conflict)
        del_conflicts = [c for c in result.conflicts if c["type"] == "SONG_DELETION"]
        self.assertEqual(len(del_conflicts), 1)
        self.assertEqual(json.loads(del_conflicts[0]["version_a"])["is_deleted"], 0)
        self.assertEqual(json.loads(del_conflicts[0]["version_b"])["is_deleted"], 1)

    def test_compare_flags_same_version_divergent_content(self):
        local_manifest = {
            "songs": [
                {"uuid": "s1", "version": 3, "title": "A", "category_id": 1, "is_deleted": 0, "updated_at": "2026-07-08 10:00:00"}
            ],
            "categories": [],
            "programs": []
        }
        remote_manifest = {
            "songs": [
                {"uuid": "s1", "version": 3, "title": "B", "category_id": 1, "is_deleted": 0, "updated_at": "2026-07-08 10:30:00"}
            ],
            "categories": [],
            "programs": []
        }
        comparison = CatalogComparer.compare_catalogs(local_manifest, remote_manifest)
        # Same version but divergent -> must be exchanged & merged by both sides
        self.assertIn("s1", comparison["merge_songs"])
        self.assertIn("s1", comparison["pull_songs"])
        self.assertIn("s1", comparison["push_songs"])

    def test_compare_detects_divergent_blocks_without_lyrics_in_manifest(self):
        local_manifest = {
            "songs": [{
                "uuid": "song-blocks",
                "version": 2,
                "is_deleted": 0,
                "blocks": [{"uuid": "block-1", "version": 2, "fingerprint": "local"}]
            }],
            "categories": [],
            "programs": []
        }
        remote_manifest = {
            "songs": [{
                "uuid": "song-blocks",
                "version": 2,
                "is_deleted": 0,
                "blocks": [{"uuid": "block-1", "version": 2, "fingerprint": "remote"}]
            }],
            "categories": [],
            "programs": []
        }
        comparison = CatalogComparer.compare_catalogs(local_manifest, remote_manifest)
        self.assertIn("song-blocks", comparison["merge_songs"])
        self.assertIn("song-blocks", comparison["pull_songs"])
        self.assertIn("song-blocks", comparison["push_songs"])

    def test_compare_uses_program_versions_and_flags_equal_version_conflicts(self):
        local = {
            "user_uuid": "owner",
            "songs": [],
            "categories": [],
            "programs": [{
                "uuid": "program-1", "version": 4, "title": "Local",
                "description": None, "event_date": "2026-10-01",
                "expiration_date": "2026-10-02", "status": "SHARED",
                "owner_uuid": "owner", "ownership_generation": 1, "songs": []
            }]
        }
        remote = {
            "user_uuid": "owner",
            "songs": [],
            "categories": [],
            "programs": [{
                "uuid": "program-1", "version": 4, "title": "Remote",
                "description": None, "event_date": "2026-10-01",
                "expiration_date": "2026-10-02", "status": "SHARED",
                "owner_uuid": "owner", "ownership_generation": 1, "songs": []
            }]
        }
        comparison = CatalogComparer.compare_catalogs(local, remote)
        self.assertIn("program-1", comparison["pull_programs"])
        self.assertIn("program-1", comparison["push_programs"])


class TestConflictManager(unittest.TestCase):
    def setUp(self):
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_conflict.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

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

    def test_add_and_get_pending_conflict(self):
        from app.sync.conflict import ConflictManager
        mgr = ConflictManager()
        mgr.add_conflict("song-x", "SONG_BLOCK", {"content": "A"}, {"content": "B"})
        pending = mgr.get_pending_conflicts()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["object_uuid"], "song-x")
        self.assertEqual(pending[0]["version_a"]["content"], "A")
        self.assertEqual(pending[0]["version_b"]["content"], "B")
        self.assertEqual(pending[0]["status"], "PENDING")
        mgr.add_conflict("song-x", "SONG_BLOCK", {"content": "B"}, {"content": "A"})
        self.assertEqual(len(mgr.get_pending_conflicts()), 1)


class TestSyncIntegration(unittest.TestCase):
    def setUp(self):
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_sync_int.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

        from app.services.user_service import UserService
        from app.services.choir_service import ChoirService
        from app.services.song_service import SongService
        from app.repositories.song_repository import SongRepository
        from app.repositories.program_repository import ProgramRepository

        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.song_service = SongService()
        self.song_repo = SongRepository()
        self.program_repo = ProgramRepository()

        self.user = self.user_service.get_or_create_local_user(name="Sync User")
        self.choir = self.choir_service.create_choir(name="Sync Choir", owner_id=self.user.id)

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

    def test_build_manifest_uses_search_songs(self):
        # Reproduces the previous AttributeError: 'SongRepository' has no
        # attribute 'search_songs' crash on the sync manifest builder.
        self.song_service.create_song(
            choir_id=self.choir.id,
            title="Chant Manifest",
            blocks_data=[{"type": "couplet", "content": "Contenu"}],
            created_by=self.user.id
        )
        manifest = CatalogComparer.build_catalog_manifest(
            self.choir.id, self.song_repo, self.program_repo
        )
        self.assertEqual(len(manifest["songs"]), 1)
        self.assertEqual(manifest["songs"][0]["title"], "Chant Manifest")
        self.assertIn("blocks", manifest["songs"][0])
        self.assertNotIn("content", manifest["songs"][0]["blocks"][0])

    def test_receive_remote_song_merges_and_persists(self):
        # Simulate an incoming remote song (same uuid, newer version with a
        # changed block) and apply it through merge_songs + the repository.
        created = self.song_service.create_song(
            choir_id=self.choir.id,
            title="Chant Remote",
            blocks_data=[{"type": "couplet", "content": "Original"}],
            created_by=self.user.id
        )
        local = self.song_repo.get_by_uuid(created.uuid)

        # Build the "remote" representation as it arrives over the wire.
        remote_blocks = [
            SongBlock(uuid=local.blocks[0].uuid, song_id=None, order_number=1,
                      type="couplet", content="Modifié à distance", version=2)
        ]
        remote = Song(uuid=local.uuid, choir_id=self.choir.id, number=local.number,
                      title=local.title, category_id=local.category_id,
                      version=2, is_deleted=0, blocks=remote_blocks)

        result = merge_songs(local, remote)
        self.assertFalse(result.has_conflict)
        self.song_repo.apply_synced_song(local, self.user.id)

        # The change must be persisted in the database.
        # A peer update keeps the source version instead of creating a fake
        # local edit during synchronization.
        persisted = self.song_repo.get_by_uuid(created.uuid)
        self.assertEqual(persisted.blocks[0].content, "Modifié à distance")
        self.assertEqual(persisted.version, 2)

        _, changed = self.song_repo.apply_synced_song(local, self.user.id)
        self.assertFalse(changed)
        self.assertEqual(self.song_repo.get_by_uuid(created.uuid).version, 2)

    def test_delete_restore_versions_are_syncable(self):
        song = self.song_service.create_song(
            choir_id=self.choir.id,
            title="Chant supprimé",
            blocks_data=[{"type": "couplet", "content": "Texte"}],
            created_by=self.user.id
        )
        self.song_repo.logical_delete(song.id, self.user.id)
        deleted = self.song_repo.get_by_uuid(song.uuid)
        self.assertEqual(deleted.version, 2)
        self.assertEqual(deleted.is_deleted, 1)
        self.assertEqual(len(self.song_repo.get_recycle_bin(self.choir.id)), 1)

        self.song_repo.restore_song(song.uuid, self.user.id)
        restored = self.song_repo.get_by_uuid(song.uuid)
        self.assertEqual(restored.version, 3)
        self.assertEqual(restored.is_deleted, 0)
        self.assertEqual(self.song_repo.get_recycle_bin(self.choir.id), [])

    def test_sync_insert_preserves_deleted_state(self):
        deleted = Song(
            uuid="remote-deleted",
            choir_id=self.choir.id,
            number=50,
            title="Supprimé à distance",
            version=4,
            is_deleted=1,
            blocks=[
                SongBlock(
                    uuid="remote-deleted-block",
                    song_id=None,
                    order_number=1,
                    type="couplet",
                    content="Texte",
                    version=2
                )
            ]
        )
        persisted, changed = self.song_repo.apply_synced_song(deleted, self.user.id)
        self.assertTrue(changed)
        self.assertEqual(persisted.version, 4)
        self.assertEqual(self.song_repo.get_by_uuid(deleted.uuid).is_deleted, 1)
        self.assertEqual(len(self.song_repo.get_recycle_bin(self.choir.id)), 1)

    def test_same_category_name_with_different_uuids_does_not_churn_sync(self):
        local = {
            "songs": [{
                "uuid": "song-1", "version": 1, "title": "Chant",
                "category_uuid": "local-category", "category_name": "Noël",
                "is_deleted": 0, "blocks": []
            }],
            "categories": [{"uuid": "local-category", "name": "Noël"}],
            "programs": []
        }
        remote = {
            "songs": [{
                "uuid": "song-1", "version": 1, "title": "Chant",
                "category_uuid": "remote-category", "category_name": "Noël",
                "is_deleted": 0, "blocks": []
            }],
            "categories": [{"uuid": "remote-category", "name": "Noël"}],
            "programs": []
        }

        comparison = CatalogComparer.compare_catalogs(local, remote)

        self.assertNotIn("song-1", comparison["merge_songs"])
        self.assertEqual(comparison["pull_categories"], [])
        self.assertEqual(comparison["push_categories"], [])

    def test_apply_synced_category_reuses_existing_same_name(self):
        local_id = self.song_repo.create_category(
            "local-category", self.choir.id, "Noël", self.user.id
        )

        category_id, changed = self.song_repo.apply_synced_category(
            "remote-category", self.choir.id, "Noël", self.user.id
        )

        self.assertEqual(category_id, local_id)
        self.assertFalse(changed)
        self.assertEqual(
            self.song_repo.get_category_by_id(local_id)["uuid"], "local-category"
        )

    def test_category_rename_is_transferred_by_uuid(self):
        local = {
            "songs": [],
            "categories": [{"uuid": "category-1", "name": "Noël ancien"}],
            "programs": []
        }
        remote = {
            "songs": [],
            "categories": [{"uuid": "category-1", "name": "Noël"}],
            "programs": []
        }

        comparison = CatalogComparer.compare_catalogs(local, remote)

        self.assertEqual(comparison["pull_categories"], ["category-1"])
        self.assertEqual(comparison["push_categories"], ["category-1"])
