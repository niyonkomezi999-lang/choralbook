import os
import threading
import unittest
import uuid

from app.core.app_config import AppConfig
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER
from app.database.connection import DatabaseConnection
from app.models.user import User
from app.repositories.choir_repository import ChoirRepository
from app.repositories.user_repository import UserRepository
from app.services.choir_service import ChoirService
from app.services.user_service import UserService
from app.sync.choir_invitation import (
    ChoirInviteClient,
    ChoirInviteServer,
    validate_choir_invite,
)
from app.sync.qr import QRManager


class TestOfflineChoirInvitation(unittest.TestCase):
    def setUp(self):
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test_offline_invite.db"
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

        self.user_service = UserService()
        self.choir_service = ChoirService()
        self.host = self.user_service.get_or_create_local_user("Host")
        self.guest = UserRepository().create(
            User(uuid=str(uuid.uuid4()), name="Guest")
        )
        self.choir = self.choir_service.create_choir(
            "Offline Choir", owner_id=self.host.id
        )
        self.host_device_uuid = str(uuid.uuid4())
        self.guest_device_uuid = str(uuid.uuid4())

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

    def _start_server(self, accepted):
        ready = threading.Event()
        joined = threading.Event()
        result = {}

        def on_ready(payload):
            result["payload"] = payload
            ready.set()

        def request_approval(name, user_uuid, respond):
            result["request"] = (name, user_uuid)
            respond(accepted)

        server = ChoirInviteServer(
            self.choir.id,
            self.host.id,
            self.host_device_uuid,
            on_ready=on_ready,
            on_peer_request=request_approval,
            on_error=lambda message: result.setdefault("error", message),
            on_joined=lambda user: joined.set(),
            host_ip="127.0.0.1",
            ttl_seconds=30
        )
        server.start()
        self.assertTrue(ready.wait(5), result.get("error", "Invite server did not start"))
        invitation = validate_choir_invite(
            QRManager.parse_sync_payload(result["payload"])
        )
        return server, joined, result, invitation

    def test_signed_invite_and_host_approval_join_over_local_tcp(self):
        server, joined, result, invitation = self._start_server(True)
        try:
            choir = ChoirInviteClient(
                invitation, self.guest, self.guest_device_uuid
            ).join()
            self.assertEqual(choir.uuid, self.choir.uuid)
            self.assertEqual(result["request"], ("Guest", self.guest.uuid))
            self.assertTrue(joined.wait(3))
            self.assertEqual(
                self.choir_service.get_user_role(self.choir.id, self.guest.id),
                ROLE_MEMBER
            )
            self.assertEqual(
                self.choir_service.get_user_role(self.choir.id, self.host.id),
                ROLE_ADMIN
            )
        finally:
            server.stop()
            server.join(timeout=3)

    def test_host_refusal_does_not_add_member(self):
        server, _joined, _result, invitation = self._start_server(False)
        try:
            with self.assertRaisesRegex(PermissionError, "refusée"):
                ChoirInviteClient(
                    invitation, self.guest, self.guest_device_uuid
                ).join()
            self.assertIsNone(
                self.choir_service.get_user_role(self.choir.id, self.guest.id)
            )
        finally:
            server.stop()
            server.join(timeout=3)

    def test_tampered_invitation_is_rejected(self):
        server, _joined, _result, invitation = self._start_server(True)
        try:
            tampered = dict(invitation)
            tampered["port"] = tampered["port"] + 1

            with self.assertRaisesRegex(ValueError, "signature"):
                validate_choir_invite(tampered)
        finally:
            server.stop()
            server.join(timeout=3)

    def test_choir_master_can_invite_member(self):
        ChoirRepository().update_member_role(
            self.choir.id, self.host.id, ROLE_CHOIR_MASTER
        )
        server, joined, _result, invitation = self._start_server(True)
        try:
            choir = ChoirInviteClient(
                invitation, self.guest, self.guest_device_uuid
            ).join()
            self.assertEqual(choir.uuid, self.choir.uuid)
            self.assertTrue(joined.wait(3))
            self.assertEqual(
                self.choir_service.get_user_role(
                    self.choir.id, self.guest.id
                ),
                ROLE_MEMBER,
            )
            self.assertEqual(
                self.choir_service.get_user_role(
                    self.choir.id, self.host.id
                ),
                ROLE_CHOIR_MASTER,
            )
        finally:
            server.stop()
            server.join(timeout=3)

    def test_member_cannot_start_invite_server(self):
        ChoirRepository().update_member_role(
            self.choir.id, self.host.id, ROLE_MEMBER
        )
        error = threading.Event()
        result = {}

        def on_error(message):
            result["error"] = message
            error.set()

        server = ChoirInviteServer(
            self.choir.id,
            self.host.id,
            self.host_device_uuid,
            on_ready=lambda _payload: result.setdefault("ready", True),
            on_peer_request=lambda *_args: None,
            on_error=on_error,
            host_ip="127.0.0.1",
            ttl_seconds=30,
        )
        server.start()
        try:
            self.assertTrue(error.wait(5))
            self.assertNotIn("ready", result)
            self.assertIn("administrateurs", result["error"])
        finally:
            server.stop()
            server.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
