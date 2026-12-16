import os
import importlib.util
import sys
import unittest
import socket
import threading
import time
import tempfile
from types import ModuleType, SimpleNamespace
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

from app.sync.qr import QRManager
from app.sync.transport import (
    BluetoothTransport, HybridTransport, TcpTransport
)


class TestQRExpiry(unittest.TestCase):
    def test_wifi_direct_permissions_cover_android_8_and_android_13(self):
        from app.screens.sync.sync import (
            _permissions_for_api, _WIFI_DIRECT_PERMISSIONS
        )

        self.assertEqual(
            _permissions_for_api(_WIFI_DIRECT_PERMISSIONS, 26),
            ["android.permission.ACCESS_FINE_LOCATION"]
        )
        self.assertEqual(
            _permissions_for_api(_WIFI_DIRECT_PERMISSIONS, 33),
            ["android.permission.NEARBY_WIFI_DEVICES"]
        )

    def test_wifi_direct_requires_location_services_for_peer_discovery(self):
        from app.sync.wifi_direct import (
            WifiDirectLocationDisabledError, WifiDirectManager
        )

        api_classes = {
            "android.os.Build$VERSION": SimpleNamespace(SDK_INT=33),
            "android.content.Context": SimpleNamespace(LOCATION_SERVICE="location"),
            "android.location.LocationManager": SimpleNamespace(
                GPS_PROVIDER="gps",
                NETWORK_PROVIDER="network"
            )
        }
        location_manager = SimpleNamespace(isLocationEnabled=lambda: False)
        manager = WifiDirectManager.__new__(WifiDirectManager)
        manager._activity = SimpleNamespace(
            getSystemService=lambda _service: location_manager
        )

        with patch(
            "app.sync.wifi_direct._android_bridge",
            return_value=(None, api_classes.__getitem__, None)
        ):
            with self.assertRaises(WifiDirectLocationDisabledError):
                manager._ensure_location_services_enabled()

    def test_android_8_wifi_direct_uses_location_provider_state(self):
        from app.sync.wifi_direct import _location_services_enabled

        location_manager_class = SimpleNamespace(
            GPS_PROVIDER="gps",
            NETWORK_PROVIDER="network"
        )
        location_manager = SimpleNamespace(
            isProviderEnabled=lambda provider: provider == "network"
        )

        self.assertTrue(
            _location_services_enabled(
                location_manager, 26, location_manager_class
            )
        )
        self.assertFalse(
            _location_services_enabled(
                SimpleNamespace(isProviderEnabled=lambda _provider: False),
                26,
                location_manager_class
            )
        )

    def test_android_scanner_requests_camera_permission(self):
        from app.screens.qr_scanner import qr_scanner

        permissions_api = ModuleType("android.permissions")
        permissions_api.check_permission = Mock(return_value=False)
        permissions_api.request_permissions = Mock(side_effect=(
            lambda permissions, callback: callback(permissions, [True])
        ))
        android_module = ModuleType("android")
        android_module.permissions = permissions_api
        screen = SimpleNamespace(
            _scan_active=True,
            _start_camera=Mock(),
            _show_camera_fallback=Mock()
        )
        screen._on_camera_permission_result = (
            lambda granted: qr_scanner.QRScannerScreen
            ._on_camera_permission_result(screen, granted)
        )

        with patch.object(qr_scanner, "platform", "android"), \
                patch.dict(sys.modules, {
                    "android": android_module,
                    "android.permissions": permissions_api,
                }), \
                patch.object(
                    qr_scanner.Clock, "schedule_once",
                    side_effect=lambda callback, delay: callback(delay)
                ):
            qr_scanner.QRScannerScreen._request_camera_permission(screen)

        permissions_api.request_permissions.assert_called_once()
        self.assertEqual(
            permissions_api.request_permissions.call_args.args[0],
            [qr_scanner.CAMERA_PERMISSION]
        )
        screen._start_camera.assert_called_once_with()

    def test_scanner_starts_polling_after_camera_setup(self):
        from app.screens.qr_scanner import qr_scanner

        screen = SimpleNamespace(
            _scan_active=True,
            camera=None,
            _poll_ev=None,
            _poll_frame=Mock()
        )

        def setup_camera():
            screen.camera = SimpleNamespace(play=False)
            return True

        screen._setup_camera = setup_camera
        poll_event = Mock()

        with patch.object(
            qr_scanner.Clock, "schedule_interval", return_value=poll_event
        ) as schedule_interval:
            qr_scanner.QRScannerScreen._start_camera(screen)

        schedule_interval.assert_called_once_with(screen._poll_frame, 0.5)
        self.assertIs(screen._poll_ev, poll_event)

    def test_scanner_checks_camera_open_state_per_platform(self):
        from app.screens.qr_scanner import qr_scanner

        with patch.object(qr_scanner, "platform", "win"):
            self.assertFalse(
                qr_scanner.QRScannerScreen._camera_provider_available(
                    SimpleNamespace(_device=None)
                )
            )
            self.assertFalse(
                qr_scanner.QRScannerScreen._camera_provider_available(
                    SimpleNamespace(
                        _device=SimpleNamespace(
                            isOpened=lambda: False
                        )
                    )
                )
            )
            self.assertTrue(
                qr_scanner.QRScannerScreen._camera_provider_available(
                    SimpleNamespace(
                        _device=SimpleNamespace(
                            isOpened=lambda: True
                        )
                    )
                )
            )

        with patch.object(qr_scanner, "platform", "android"):
            self.assertTrue(
                qr_scanner.QRScannerScreen._camera_provider_available(
                    SimpleNamespace(_android_camera=object())
                )
            )
            self.assertFalse(
                qr_scanner.QRScannerScreen._camera_provider_available(
                    SimpleNamespace(_device=object())
                )
            )

    def test_scanner_does_not_start_overlapping_decoders(self):
        from app.screens.qr_scanner import qr_scanner

        screen = SimpleNamespace(
            _scan_active=True,
            _scan_completed=False,
            _decode_in_progress=False,
            _scan_generation=3,
            camera=SimpleNamespace(
                texture=SimpleNamespace(pixels=b"\0" * 4, width=1, height=1)
            ),
            _decode_frame=Mock()
        )

        with patch.object(qr_scanner, "Thread") as thread:
            qr_scanner.QRScannerScreen._poll_frame(screen, 0)
            qr_scanner.QRScannerScreen._poll_frame(screen, 0)

        thread.assert_called_once()
        thread.return_value.start.assert_called_once_with()
        self.assertTrue(screen._decode_in_progress)

    def test_scanner_delivers_a_decoded_qr_only_once(self):
        from app.screens.qr_scanner import qr_scanner

        app = SimpleNamespace(
            qr_scan_callback=Mock(),
            qr_scan_return="sync",
            goto_tab=Mock()
        )
        screen = SimpleNamespace(
            _scan_completed=False,
            _stop_camera=Mock()
        )

        with patch.object(qr_scanner.App, "get_running_app", return_value=app):
            qr_scanner.QRScannerScreen._deliver(screen, "qr-payload")
            qr_scanner.QRScannerScreen._deliver(screen, "qr-payload")

        app.qr_scan_callback.assert_called_once_with("qr-payload")
        app.goto_tab.assert_called_once_with("sync")

    @unittest.skipUnless(
        importlib.util.find_spec("cv2"),
        "OpenCV is not installed in this test environment"
    )
    def test_opencv_decodes_qr_from_camera_frame(self):
        import qrcode
        from app.screens.qr_scanner.qr_scanner import QRScannerScreen

        payload = '{"type":"CHOIR_INVITE","choir_uuid":"choir-x"}'
        image = qrcode.make(payload).convert("RGBA")

        class FakeTexture:
            width, height = image.size
            pixels = image.tobytes()

        result = QRScannerScreen._decode_texture(None, FakeTexture())

        self.assertEqual(result, payload)

    def test_rendering_new_qr_replaces_previous_image_in_same_scope(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("app.sync.qr.tempfile.gettempdir", return_value=temp_dir):
                first = QRManager.render_qr_tempfile(
                    QRManager.generate_sync_payload("choir-x", "device-a"),
                    scope="sync_session"
                )
                invite = QRManager.render_qr_tempfile(
                    QRManager.generate_choir_invite("choir-x"),
                    scope="choir_invite"
                )
                second = QRManager.render_qr_tempfile(
                    QRManager.generate_sync_payload("choir-x", "device-b"),
                    scope="sync_session"
                )

            self.assertFalse(os.path.exists(first))
            self.assertTrue(os.path.exists(second))
            self.assertTrue(os.path.exists(invite))

    def test_render_qr_texture_creates_memory_texture_without_temp_files(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("app.sync.qr.tempfile.gettempdir", return_value=temp_dir):
                texture = QRManager.render_qr_texture(
                    QRManager.generate_choir_invite("choir-x")
                )
            self.assertEqual(os.listdir(temp_dir), [])

        self.assertIsNotNone(texture)
        self.assertGreater(texture.width, 0)
        self.assertEqual(texture.width, texture.height)
        self.assertEqual(texture.colorfmt, "rgba")
        self.assertEqual(texture.mag_filter, "nearest")
        self.assertEqual(texture.min_filter, "nearest")
        self.assertIsNone(QRManager.render_qr_texture(""))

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
