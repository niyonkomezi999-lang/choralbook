import os
import unittest
import socket
import threading
import time
from datetime import datetime, timedelta

from app.sync.qr import QRManager
from app.sync.transport import (
    BluetoothTransport, HybridTransport, TcpTransport
)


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

    def test_sync_session_without_valid_expiry_is_rejected(self):
        self.assertTrue(QRManager.is_expired({"type": "SYNC_SESSION", "session": "x"}))
        self.assertTrue(QRManager.is_expired({
            "type": "SYNC_SESSION",
            "expires_at": "not-a-date"
        }))

    def test_sync_session_requires_positive_lifetime(self):
        with self.assertRaises(ValueError):
            QRManager.generate_sync_payload("choir-x", "device-y", ttl_seconds=0)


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
        self.assertFalse(bt.available)

    def test_bluetooth_java_byte_conversion_preserves_signed_bytes(self):
        convert_array = lambda _typecode: lambda values: list(values)

        encoded = BluetoothTransport._to_java_bytes(
            convert_array, bytes([0, 127, 128, 255])
        )

        self.assertEqual(encoded, [0, 127, -128, -1])

    def test_bluetooth_reads_exact_data_across_short_reads(self):
        class FakeInputStream:
            def __init__(self, data):
                self.data = data
                self.offset = 0

            def read(self, buffer, start, length):
                if self.offset >= len(self.data):
                    return -1
                count = min(length, 2, len(self.data) - self.offset)
                for index in range(count):
                    value = self.data[self.offset + index]
                    buffer[start + index] = value if value < 128 else value - 256
                self.offset += count
                return count

        convert_array = lambda _typecode: lambda values: list(values)
        expected = bytes([0, 127, 128, 255, 65])

        actual = BluetoothTransport._read_exact(
            FakeInputStream(expected), len(expected), convert_array
        )

        self.assertEqual(actual, expected)

    def test_bluetooth_rejects_truncated_frame(self):
        class FakeInputStream:
            def __init__(self):
                self.read_once = False

            def read(self, buffer, start, length):
                if self.read_once:
                    return -1
                self.read_once = True
                buffer[start] = 65
                return 1

        convert_array = lambda _typecode: lambda values: list(values)

        with self.assertRaises(ConnectionError):
            BluetoothTransport._read_exact(
                FakeInputStream(), 2, convert_array
            )

    def test_hybrid_transport_routes_java_sockets_to_bluetooth(self):
        hybrid = HybridTransport()

        class FakeBluetoothSocket:
            def getInputStream(self):
                return None

        self.assertIs(
            hybrid._transport_for(FakeBluetoothSocket()), hybrid.bluetooth
        )

    def test_hybrid_transport_accepts_and_frames_tcp_peer(self):
        hybrid = HybridTransport()
        state = {}
        failures = []

        def listen():
            try:
                state["result"] = hybrid.listen(
                    0, on_listening=lambda server: state.update(listener=server)
                )
            except Exception as exc:
                failures.append(exc)

        listener_thread = threading.Thread(target=listen, daemon=True)
        listener_thread.start()
        deadline = time.monotonic() + 5
        tcp_server = None
        while time.monotonic() < deadline:
            listener = state.get("listener")
            if listener:
                tcp_server = listener.listeners.get("tcp")
                if tcp_server:
                    break
            time.sleep(0.01)
        self.assertIsNotNone(tcp_server)

        client = TcpTransport.connect("127.0.0.1", tcp_server.getsockname()[1])
        try:
            message = {"mode": "wifi_direct", "payload": "test"}
            TcpTransport.send_msg(client, message)
            listener_thread.join(timeout=5)
            self.assertFalse(listener_thread.is_alive())
            self.assertEqual(failures, [])
            server, accepted = state["result"]
            self.assertEqual(hybrid.recv_msg(accepted), message)
            hybrid.close(accepted)
            hybrid.close(server)
        finally:
            client.close()

    def test_wifi_direct_qr_payload_carries_fallback_transport(self):
        payload = QRManager.generate_sync_payload(
            "choir-x",
            "device-y",
            transport="wifi_direct",
            ip="192.168.49.1",
            device_name="ChoralBook",
            fallbacks=["bluetooth"]
        )

        data = QRManager.parse_sync_payload(payload)

        self.assertEqual(data["transport"], "wifi_direct")
        self.assertEqual(data["ip"], "192.168.49.1")
        self.assertEqual(data["device_name"], "ChoralBook")
        self.assertEqual(data["fallbacks"], ["bluetooth"])


if __name__ == "__main__":
    unittest.main()
