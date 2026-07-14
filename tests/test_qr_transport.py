import os
import unittest
import socket
from datetime import datetime, timedelta

from app.sync.qr import QRManager
from app.sync.transport import TcpTransport, BluetoothTransport


class TestQRExpiry(unittest.TestCase):
    def test_sync_payload_has_expiry(self):
        payload = QRManager.generate_sync_payload("choir-x", "dev-y")
        data = QRManager.parse_sync_payload(payload)
        self.assertEqual(data["type"], "SYNC_SESSION")
        self.assertIn("expires_at", data)
        self.assertFalse(QRManager.is_expired(data))

    def test_choir_invite_expiry(self):
        payload = QRManager.generate_choir_invite("choir-x", ttl_seconds=60)
        data = QRManager.parse_sync_payload(payload)
        self.assertIn("expires_at", data)
        self.assertFalse(QRManager.is_expired(data))

    def test_expired_payload_detected(self):
        expired = {
            "type": "SYNC_SESSION",
            "choir_uuid": "choir-x",
            "expires_at": (datetime.now() - timedelta(hours=1)).isoformat(),
        }
        self.assertTrue(QRManager.is_expired(expired))

    def test_no_expiry_never_expires(self):
        self.assertFalse(QRManager.is_expired({"type": "RAW_UUID", "choir_uuid": "x"}))
        self.assertFalse(QRManager.is_expired({"choir_uuid": "x"}))


class TestTcpTransport(unittest.TestCase):
    def test_framed_roundtrip(self):
        server, client = socket.socketpair()
        try:
            message = {"songs": [1, 2, 3], "label": "café ☔"}
            TcpTransport.send_msg(client, message)
            received = TcpTransport.recv_msg(server)
            self.assertEqual(received, message)
        finally:
            server.close()
            client.close()

    def test_recv_msg_closed_returns_none(self):
        server, client = socket.socketpair()
        try:
            client.close()
            self.assertIsNone(TcpTransport.recv_msg(server))
        finally:
            server.close()

    def test_bluetooth_transport_unavailable_on_desktop(self):
        bt = BluetoothTransport()
        # plyer is not installed in this environment
        self.assertFalse(bt.available)


if __name__ == "__main__":
    unittest.main()
