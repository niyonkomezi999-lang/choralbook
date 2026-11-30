import os
import unittest
import uuid
from app.core.app_config import AppConfig
from app.database.connection import DatabaseConnection
from app.repositories.user_repository import UserRepository
from app.models.user import User
from app.services.user_service import UserService
from app.services.choir_service import ChoirService
from app.services.song_service import SongService
from app.services.program_service import ProgramService
from app.repositories.program_repository import ProgramRepository
from app.sync.conflict import ConflictManager
from app.core.exceptions import PermissionDeniedError
from app.core.constants import STATUS_PRIVATE, STATUS_SHARED
from app.sync.signatures import DeviceKeyStore, ProgramSignatureService


class TestProgramService(unittest.TestCase):
    def setUp(self):
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_program.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.song_service = SongService()
        self.program_service = ProgramService()
        self.program_repo = ProgramRepository()

        self.user = self.user_service.get_or_create_local_user(name="Program User")
        self.choir = self.choir_service.create_choir(name="Program Choir", owner_id=self.user.id)

        self.s1 = self.song_service.create_song(
            choir_id=self.choir.id, title="Entrée",
            blocks_data=[{"type": "couplet", "content": "ABC"}], created_by=self.user.id)
        self.s2 = self.song_service.create_song(
            choir_id=self.choir.id, title="Gloria",
            blocks_data=[{"type": "refrain", "content": "DEF"}], created_by=self.user.id)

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

    def _song_data(self):
        return [
            {"song_id": self.s1.id, "position": 1, "function": "Entrée"},
            {"song_id": self.s2.id, "position": 2, "function": "Gloria"},
        ]

    def test_create_program_success(self):
        prog = self.program_service.create_program(
            self.choir.id, "Messe du dimanche", "2026-12-25",
            self._song_data(), None, self.user.id)
        self.assertIsNotNone(prog.id)
        self.assertEqual(prog.status, STATUS_PRIVATE)
        self.assertEqual(len(prog.songs), 2)
        # expiration = event_date + 1 day
        self.assertEqual(prog.expiration_date, "2026-12-26")

    def test_create_program_with_status(self):
        prog = self.program_service.create_program(
            self.choir.id, "Messe officielle", "2026-12-25",
            self._song_data(), "Note", self.user.id, status=STATUS_SHARED)
        self.assertEqual(prog.status, STATUS_SHARED)

    def test_create_program_rejects_song_from_another_choir(self):
        other_choir = self.choir_service.create_choir(
            name="Other Choir", owner_id=self.user.id
        )
        other_song = self.song_service.create_song(
            choir_id=other_choir.id, title="Autre chant",
            blocks_data=[{"type": "couplet", "content": "XYZ"}],
            created_by=self.user.id
        )
        songs = self._song_data()
        songs.append({
            "song_id": other_song.id, "position": 3, "function": "Sortie"
        })

        with self.assertRaises(PermissionDeniedError):
            self.program_service.create_program(
                self.choir.id, "Programme invalide", "2026-12-25",
                songs, None, self.user.id
            )

        self.assertEqual(self.program_repo.get_by_choir(self.choir.id), [])

    def test_update_program_rejects_song_from_another_choir(self):
        other_choir = self.choir_service.create_choir(
            name="Other Choir", owner_id=self.user.id
        )
        other_song = self.song_service.create_song(
            choir_id=other_choir.id, title="Autre chant",
            blocks_data=[{"type": "couplet", "content": "XYZ"}],
            created_by=self.user.id
        )
        program = self.program_service.create_program(
            self.choir.id, "Messe", "2026-12-25",
            self._song_data(), None, self.user.id
        )

        with self.assertRaises(PermissionDeniedError):
            self.program_service.update_program(
                program.id, "Messe modifiée", "2026-12-25",
                [{"song_id": other_song.id, "position": 1, "function": "Entrée"}],
                STATUS_PRIVATE, actor_user_id=self.user.id
            )

        saved = self.program_service.get_program(program.id)
        self.assertEqual([song.id for song, _, _ in saved.songs], [self.s1.id, self.s2.id])

    def test_repository_rejects_cross_choir_song_and_rolls_back_update(self):
        other_choir = self.choir_service.create_choir(
            name="Other Choir", owner_id=self.user.id
        )
        other_song = self.song_service.create_song(
            choir_id=other_choir.id, title="Autre chant",
            blocks_data=[{"type": "couplet", "content": "XYZ"}],
            created_by=self.user.id
        )
        program = self.program_service.create_program(
            self.choir.id, "Messe", "2026-12-25",
            self._song_data(), None, self.user.id
        )
        program.songs = [(other_song, 1, "Entrée")]
        identity = DeviceKeyStore().get_or_create(self.user.id, "local-default")
        ProgramSignatureService.sign_program(program, identity)

        with self.assertRaises(PermissionDeniedError):
            self.program_repo.update(program, self.user.id)

        saved = self.program_service.get_program(program.id)
        self.assertEqual([song.id for song, _, _ in saved.songs], [self.s1.id, self.s2.id])

    def test_update_program_status_and_songs(self):
        prog = self.program_service.create_program(
            self.choir.id, "Messe", "2026-12-25", self._song_data(), None, self.user.id)
        new_data = [{"song_id": self.s1.id, "position": 1, "function": "Kyrie"}]
        self.program_service.update_program(
            prog.id, "Messe modifiée", "2027-01-01", new_data,
            STATUS_SHARED, actor_user_id=self.user.id)

        updated = self.program_service.get_program(prog.id)
        self.assertEqual(updated.title, "Messe modifiée")
        self.assertEqual(updated.status, STATUS_SHARED)
        self.assertEqual(len(updated.songs), 1)
        self.assertEqual(updated.songs[0][2], "Kyrie")

    def test_delete_program(self):
        prog = self.program_service.create_program(
            self.choir.id, "À supprimer", "2026-12-25", self._song_data(), None, self.user.id)
        self.program_service.delete_program(prog.id, self.user.id)
        self.assertIsNone(self.program_service.get_program(prog.id))

    def test_create_program_empty_title_fails(self):
        with self.assertRaises(ValueError):
            self.program_service.create_program(
                self.choir.id, "", "2026-12-25", self._song_data(), None, self.user.id)

    def test_member_can_create_program_but_cannot_edit_another_members_program(self):
        member = UserRepository().create(User(uuid=str(uuid.uuid4()), name="Member"))
        self.choir_service.join_choir(self.choir.uuid, member.id)
        program = self.program_service.create_program(
            self.choir.id, "Messe", "2026-12-25", self._song_data(), None, member.id)

        self.assertEqual(program.owner_id, member.id)
        with self.assertRaises(PermissionDeniedError):
            self.program_service.update_program(
                program.id, "Messe modifiée", "2026-12-25",
                self._song_data(), STATUS_PRIVATE, actor_user_id=self.user.id)

    def test_custom_program_functions_are_choir_scoped_and_archivable(self):
        created = self.program_service.create_program_function(
            self.choir.id, "Psaume", self.user.id
        )
        self.assertEqual(created["name"], "Psaume")
        other_choir = self.choir_service.create_choir(
            name="Other Choir", owner_id=self.user.id
        )
        self.assertNotIn(
            created["uuid"],
            {
                row["uuid"] for row in self.program_service.get_program_functions(
                    other_choir.id, include_archived=True
                )
            }
        )

        with self.assertRaises(ValueError):
            self.program_service.create_program_function(
                self.choir.id, "psaume", self.user.id
            )

        renamed = self.program_service.rename_program_function(
            self.choir.id, created["uuid"], "Psaume responsorial", self.user.id
        )
        self.assertEqual(renamed["name"], "Psaume responsorial")

        self.program_service.archive_program_function(
            self.choir.id, created["uuid"], self.user.id
        )
        archived = next(
            row for row in self.program_service.get_program_functions(
                self.choir.id, include_archived=True
            ) if row["uuid"] == created["uuid"]
        )
        self.assertTrue(archived["is_archived"])

    def test_owner_can_transfer_program_to_enrolled_member(self):
        member = UserRepository().create(User(uuid=str(uuid.uuid4()), name="Member"))
        self.choir_service.join_choir(self.choir.uuid, member.id)
        DeviceKeyStore().get_or_create(member.id, "member-device")
        program = self.program_service.create_program(
            self.choir.id, "Messe", "2026-12-25",
            self._song_data(), None, self.user.id
        )

        transferred = self.program_service.transfer_ownership(
            program.id, member.id, self.user.id
        )

        self.assertEqual(transferred.owner_id, member.id)
        with self.assertRaises(PermissionDeniedError):
            self.program_service.update_program(
                program.id, "Messe modifiée", "2026-12-25",
                self._song_data(), STATUS_PRIVATE, actor_user_id=self.user.id)

    def test_expired_program_is_listed_as_archived_without_mutating_owner_data(self):
        expired = self.program_service.create_program(
            self.choir.id, "Vieille messe", "2020-01-01", self._song_data(), None, self.user.id)
        archived = self.program_service.get_archived_programs(self.choir.id)
        self.assertIn(expired.id, [program.id for program in archived])
        self.assertEqual(self.program_service.get_program(expired.id).status, STATUS_PRIVATE)

    def test_private_program_cannot_be_imported_from_sync(self):
        private_program = self.program_service.create_program(
            self.choir.id, "Messe privée", "2026-12-25",
            self._song_data(), None, self.user.id
        )
        with self.assertRaises(PermissionDeniedError):
            self.program_repo.apply_synced_program(
                private_program, self.user.id, ConflictManager()
            )

    def test_program_conflict_cannot_bypass_owner_signature(self):
        program = self.program_service.create_program(
            self.choir.id, "Messe officielle", "2026-12-25",
            self._song_data(), None, self.user.id
        )
        conflict_mgr = ConflictManager()
        conflict_mgr.add_conflict(
            program.uuid, "PROGRAM",
            {"title": program.title},
            {"title": "Version forgée"}
        )
        conflict_id = conflict_mgr.get_pending_conflicts()[0]["id"]

        with self.assertRaises(PermissionDeniedError):
            conflict_mgr.resolve_program_conflict(
                conflict_id, {"title": "Version forgée"}, self.user.id
            )
        with self.assertRaises(PermissionDeniedError):
            self.program_repo.apply_conflict_snapshot(
                program.uuid, {"title": "Version forgée"}, self.user.id
            )

        self.assertEqual(self.program_repo.get_by_id(program.id).title, "Messe officielle")


if __name__ == "__main__":
    unittest.main()
