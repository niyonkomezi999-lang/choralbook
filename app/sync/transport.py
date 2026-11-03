import json
import logging
import socket
import threading
import time
from kivy.utils import platform


logger = logging.getLogger(__name__)


class BaseTransport:
    """Abstract transport for exchanging framed JSON messages between peers."""

    HEADER_SIZE = 4
    MAX_MESSAGE_SIZE = 64 * 1024 * 1024

    def send_msg(self, sock, data):
        raise NotImplementedError

    def recv_msg(self, sock):
        raise NotImplementedError

    def listen(self, port):
        raise NotImplementedError

    def connect(self, ip, port):
        raise NotImplementedError

    def close(self, sock):
        try:
            sock.close()
        except Exception:
            pass


class TcpTransport(BaseTransport):
    """
    Default transport: framed JSON over a TCP socket (Wi-Fi LAN / Wi-Fi Direct).

    This is the primary transport (Doc 6 §4.2 priority: Wi-Fi). Each message is
    prefixed by a 4-byte big-endian length header followed by the UTF-8 JSON
    payload, which makes streaming robust against partial reads.
    """

    @staticmethod
    def send_msg(sock, data):
        payload = json.dumps(data).encode("utf-8")
        length = len(payload)
        if length > TcpTransport.MAX_MESSAGE_SIZE:
            raise ValueError("Le message de synchronisation dépasse la taille autorisée.")
        sock.sendall(length.to_bytes(TcpTransport.HEADER_SIZE, byteorder="big") + payload)

    @staticmethod
    def recv_msg(sock):
        raw_length = TcpTransport._recv_exact(sock, TcpTransport.HEADER_SIZE)
        if not raw_length:
            return None
        length = int.from_bytes(raw_length, byteorder="big")
        if length > TcpTransport.MAX_MESSAGE_SIZE:
            raise ValueError("Le message reçu dépasse la taille autorisée.")
        payload = TcpTransport._recv_exact(sock, length)
        if payload is None:
            raise ConnectionError("Connexion interrompue pendant la réception du message.")
        return json.loads(payload.decode("utf-8"))

    @staticmethod
    def _recv_exact(sock, length):
        buffer = bytearray()
        while len(buffer) < length:
            packet = sock.recv(length - len(buffer))
            if not packet:
                if buffer:
                    raise ConnectionError("Connexion interrompue au milieu d'une trame.")
                return None
            buffer.extend(packet)
        return bytes(buffer)

    @staticmethod
    def listen(port, on_listening=None):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("0.0.0.0", port))
        server.listen(1)
        server.settimeout(60.0)
        if on_listening:
            on_listening(server)
        client, _addr = server.accept()
        client.settimeout(30.0)
        return server, client

    @staticmethod
    def connect(ip, port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(15.0)
        sock.connect((ip, port))
        sock.settimeout(30.0)
        return sock

    @staticmethod
    def close(sock):
        try:
            sock.close()
        except Exception:
            pass


class BluetoothTransport(BaseTransport):
    """
    Secondary transport (Doc 6 §4.2 alternative: Bluetooth).

    Uses Android RFCOMM sockets via Pyjnius. Devices must be paired in Android
    settings before they can be selected by the synchronization screen.
    """

    SPP_UUID = "00001101-0000-1000-8000-00805F9B34FB"

    def __init__(self, uuid_str=None):
        self.uuid = uuid_str or self.SPP_UUID

    @property
    def available(self):
        if platform != "android":
            return False
        try:
            import jnius  # noqa: F401
        except ImportError:
            return False
        return True

    def _adapter(self):
        from jnius import autoclass
        BluetoothAdapter = autoclass("android.bluetooth.BluetoothAdapter")
        UUID = autoclass("java.util.UUID")
        adapter = BluetoothAdapter.getDefaultAdapter()
        if adapter is None:
            raise RuntimeError("Bluetooth non disponible sur cet appareil.")
        return adapter, UUID

    def listen(self, port=1, on_listening=None):
        adapter, UUID = self._adapter()
        if not adapter.isEnabled():
            raise RuntimeError("Activez Bluetooth sur ce téléphone puis réessayez.")
        java_uuid = UUID.fromString(self.uuid)
        listener = adapter.listenUsingRfcommWithServiceRecord(adapter.getName(), java_uuid)
        if on_listening:
            on_listening(listener)
        sock = listener.accept()
        return listener, sock

    def connect(self, ip, port=1):
        from jnius import autoclass
        adapter, UUID = self._adapter()
        if not adapter.isEnabled():
            raise RuntimeError("Activez Bluetooth sur ce téléphone puis réessayez.")
        BluetoothDevice = autoclass("android.bluetooth.BluetoothDevice")
        device = adapter.getRemoteDevice(ip)
        java_uuid = UUID.fromString(self.uuid)
        sock = device.createRfcommSocketToServiceRecord(java_uuid)
        sock.connect()
        return sock

    def send_msg(self, sock, data):
        payload = json.dumps(data).encode("utf-8")
        if len(payload) > self.MAX_MESSAGE_SIZE:
            raise ValueError("Le message de synchronisation dépasse la taille autorisée.")
        out = sock.getOutputStream()
        from jnius import jarray
        header = len(payload).to_bytes(self.HEADER_SIZE, byteorder="big")
        out.write(self._to_java_bytes(jarray, header))
        out.write(self._to_java_bytes(jarray, payload))
        out.flush()

    def recv_msg(self, sock):
        inp = sock.getInputStream()
        from jnius import jarray
        header = self._read_exact(inp, self.HEADER_SIZE, jarray)
        if not header:
            return None
        length = int.from_bytes(header, byteorder="big")
        if length > self.MAX_MESSAGE_SIZE:
            raise ValueError("Le message reçu dépasse la taille autorisée.")
        body = self._read_exact(inp, length, jarray)
        if body is None:
            raise ConnectionError("Connexion interrompue pendant la réception du message.")
        return json.loads(body.decode("utf-8"))

    @staticmethod
    def _to_java_bytes(jarray, data):
        return jarray("b")([
            value if value < 128 else value - 256 for value in data
        ])

    @classmethod
    def _read_exact(cls, stream, length, jarray):
        buf = bytearray()
        java_buf = jarray("b")([0] * min(length, 8192))
        while len(buf) < length:
            remaining = min(length - len(buf), 8192)
            count = stream.read(java_buf, 0, remaining)
            if count < 0:
                if buf:
                    raise ConnectionError("Connexion interrompue au milieu d'une trame.")
                return None
            if count == 0:
                continue
            buf.extend((java_buf[index] & 0xFF) for index in range(count))
        return bytes(buf)

    @staticmethod
    def get_paired_devices():
        adapter, _uuid = BluetoothTransport()._adapter()
        if not adapter.isEnabled():
            raise RuntimeError("Activez Bluetooth sur ce téléphone puis réessayez.")
        devices = []
        iterator = adapter.getBondedDevices().iterator()
        while iterator.hasNext():
            device = iterator.next()
            devices.append({
                "name": str(device.getName() or "Téléphone Android"),
                "address": str(device.getAddress())
            })
        return sorted(devices, key=lambda device: device["name"].casefold())

    @staticmethod
    def get_local_name():
        adapter, _uuid = BluetoothTransport()._adapter()
        return str(adapter.getName() or "ChoralBook")

    @staticmethod
    def is_enabled():
        adapter, _uuid = BluetoothTransport()._adapter()
        return bool(adapter.isEnabled())


class _HybridListener:
    def __init__(self):
        self.stop_event = threading.Event()
        self.listeners = {}
        self.lock = threading.Lock()

    def add_listener(self, name, listener):
        with self.lock:
            self.listeners[name] = listener
            should_close = self.stop_event.is_set()
        if should_close:
            listener.close()

    def close(self):
        self.stop_event.set()
        with self.lock:
            listeners = list(self.listeners.values())
        for listener in listeners:
            try:
                listener.close()
            except Exception:
                logger.debug("Unable to close a synchronization listener.", exc_info=True)


class HybridTransport(BaseTransport):
    """Accept the first TCP or Bluetooth peer while preferring Wi-Fi Direct."""

    def __init__(self):
        self.tcp = TcpTransport()
        self.bluetooth = BluetoothTransport()
        self._selection = {}

    def listen(self, port, on_listening=None):
        listener = _HybridListener()
        accepted = threading.Event()
        result = {}
        errors = []
        errors_lock = threading.Lock()
        accept_lock = threading.Lock()
        if on_listening:
            on_listening(listener)

        def accept_with(name, transport):
            try:
                server_sock, client_sock = transport.listen(
                    port,
                    on_listening=lambda sock: listener.add_listener(name, sock)
                )
                with accept_lock:
                    if accepted.is_set():
                        transport.close(client_sock)
                        return
                    result.update({
                        "name": name,
                        "client_sock": client_sock,
                        "server_sock": server_sock
                    })
                    accepted.set()
            except Exception as exc:
                with errors_lock:
                    errors.append(exc)
                    all_failed = len(errors) == 2
                if all_failed:
                    accepted.set()

        threading.Thread(
            target=accept_with, args=("tcp", self.tcp), daemon=True
        ).start()
        threading.Thread(
            target=accept_with, args=("bluetooth", self.bluetooth), daemon=True
        ).start()

        deadline = time.monotonic() + 60
        while not accepted.wait(0.25):
            if listener.stop_event.is_set():
                raise RuntimeError("La session de synchronisation a été arrêtée.")
            if time.monotonic() >= deadline:
                listener.close()
                raise TimeoutError("Aucun téléphone ne s'est connecté à la session.")
        if "client_sock" not in result:
            listener.close()
            if errors:
                raise RuntimeError(f"Aucun transport P2P n'a pu démarrer : {errors[-1]}")
            raise RuntimeError("Aucun téléphone ne s'est connecté à la session.")

        self._selection[id(result["client_sock"])] = result["name"]
        listener.close()
        if result["server_sock"] is not None:
            result["server_sock"].close()
        return listener, result["client_sock"]

    def _transport_for(self, sock):
        name = self._selection.get(id(sock))
        if name == "bluetooth" or hasattr(sock, "getInputStream"):
            return self.bluetooth
        return self.tcp

    def send_msg(self, sock, data):
        self._transport_for(sock).send_msg(sock, data)

    def recv_msg(self, sock):
        return self._transport_for(sock).recv_msg(sock)

    def close(self, sock):
        if isinstance(sock, _HybridListener):
            sock.close()
        else:
            transport = self._transport_for(sock)
            transport.close(sock)
            self._selection.pop(id(sock), None)
