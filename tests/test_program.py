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
from app.models.program import Program
from app.sync.conflict import ConflictManager
from app.core.exceptions import PermissionDeniedError
from app.core.constants import ROLE_MEMBER, STATUS_PRIVATE, STATUS_SHARED, STATUS_ARCHIVED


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

    def test_create_program_permission_denied_for_member(self):
        # Crée un utilisateur distinct (get_or_create_local_user renvoie toujours
        # le même profil local, donc on passe par le repository).
        member = UserRepository().create(User(uuid=str(uuid.uuid4()), name="Member"))
        self.choir_service.join_choir(self.choir.uuid, member.id)
        with self.assertRaises(PermissionDeniedError):
            self.program_service.create_program(
                self.choir.id, "Messe", "2026-12-25", self._song_data(), None, member.id)

    def test_auto_archive_expired_program(self):
        expired = self.program_service.create_program(
            self.choir.id, "Vieille messe", "2020-01-01", self._song_data(), None, self.user.id)
        # Triggering get_upcoming auto-archives past programs
        self.program_service.get_upcoming_programs(self.choir.id)
        archived = self.program_service.get_program(expired.id)
        self.assertEqual(archived.status, STATUS_ARCHIVED)

    def test_program_version_conflict_is_recorded_and_resolvable(self):
        created = self.program_service.create_program(
            self.choir.id, "Messe", "2026-12-25", self._song_data(), None, self.user.id
        )
        local = self.program_repo.get_by_id(created.id)
        remote = Program(
            uuid=local.uuid,
            choir_id=local.choir_id,
            title="Messe distante",
            event_date=local.event_date,
            expiration_date=local.expiration_date,
            status=local.status,
            description=local.description,
            version=local.version,
            songs=list(local.songs)
        )
        conflicts = ConflictManager()
        _, changed, has_conflict = self.program_repo.apply_synced_program(
            remote, self.user.id, conflicts, "local-user", "remote-user"
        )
        self.assertTrue(changed)
        self.assertTrue(has_conflict)
        pending = conflicts.get_pending_conflicts()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["type"], "PROGRAM")
        self.assertEqual(self.program_repo.get_by_id(created.id).version, 2)

        conflicts.resolve_program_conflict(
            pending[0]["id"], pending[0]["version_b"], self.user.id
        )
        resolved = self.program_repo.get_by_id(created.id)
        self.assertEqual(resolved.title, "Messe distante")
        self.assertEqual(resolved.version, 3)
        self.assertEqual(conflicts.get_pending_conflicts(), [])


if __name__ == "__main__":
    unittest.main()
