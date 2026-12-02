import os
import unittest
import uuid
from app.core.app_config import AppConfig
from app.database.connection import DatabaseConnection
from app.repositories.user_repository import UserRepository
from app.models.user import User
from app.services.user_service import UserService
from app.services.choir_service import ChoirService
from app.core.exceptions import PermissionDeniedError
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER


class TestChoirMemberManagement(unittest.TestCase):
    def setUp(self):
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_choir.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.user = self.user_service.get_or_create_local_user(name="Choir Admin")
        self.choir = self.choir_service.create_choir(
            name="Chorale Test", owner_id=self.user.id)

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

    def _other_user(self, name="Autre"):
        return UserRepository().create(User(uuid=str(uuid.uuid4()), name=name))

    def test_owner_is_admin(self):
        self.assertEqual(
            self.choir_service.get_user_role(self.choir.id, self.user.id), ROLE_ADMIN)

    def test_update_member_role_admin_only(self):
        member = self._other_user()
        self.choir_service.add_member(self.choir.id, member.id, ROLE_MEMBER, self.user.id)
        # A simple member cannot change roles
        with self.assertRaises(PermissionDeniedError):
            self.choir_service.update_member_role(
                self.choir.id, self.user.id, ROLE_CHOIR_MASTER, member.id)

    def test_last_admin_cannot_be_demoted(self):
        with self.assertRaises(PermissionDeniedError):
            self.choir_service.update_member_role(
                self.choir.id, self.user.id, ROLE_MEMBER, self.user.id)

    def test_add_and_remove_member(self):
        member = self._other_user()
        self.choir_service.add_member(self.choir.id, member.id, ROLE_MEMBER, self.user.id)
        members = self.choir_service.get_members(self.choir.id)
        self.assertTrue(any(u.id == member.id for u, _, _ in members))

        self.choir_service.remove_member(self.choir.id, member.id, self.user.id)
        members = self.choir_service.get_members(self.choir.id)
        self.assertFalse(any(u.id == member.id for u, _, _ in members))

    def test_cannot_remove_last_admin(self):
        with self.assertRaises(PermissionDeniedError):
            self.choir_service.remove_member(
                self.choir.id, self.user.id, self.user.id)

    def test_second_admin_can_self_leave(self):
        admin2 = self._other_user("Admin 2")
        self.choir_service.add_member(self.choir.id, admin2.id, ROLE_ADMIN, self.user.id)
        # admin2 is not the last admin, so self-removal is allowed
        self.choir_service.remove_member(self.choir.id, admin2.id, admin2.id)
        members = self.choir_service.get_members(self.choir.id)
        self.assertFalse(any(u.id == admin2.id for u, _, _ in members))

    def test_non_admin_cannot_add_member(self):
        member = self._other_user()
        self.choir_service.add_member(self.choir.id, member.id, ROLE_MEMBER, self.user.id)
        other = self._other_user("Autre 2")
        with self.assertRaises(PermissionDeniedError):
            self.choir_service.add_member(self.choir.id, other.id, ROLE_MEMBER, member.id)

    def test_delete_active_choir_clears_persisted_selection(self):
        AppConfig.set_active_choir_uuid(self.choir.uuid)

        self.choir_service.delete_choir(self.choir.id, self.user.id)

        self.assertIsNone(AppConfig.get_active_choir_uuid())
        self.assertIsNone(self.choir_service.get_choir_by_uuid(self.choir.uuid))


if __name__ == "__main__":
    unittest.main()
