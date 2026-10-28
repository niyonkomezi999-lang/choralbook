import json
import socket


class BaseTransport:
    """Abstract transport for exchanging framed JSON messages between peers."""

    HEADER_SIZE = 4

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
        sock.sendall(length.to_bytes(TcpTransport.HEADER_SIZE, byteorder="big") + payload)

    @staticmethod
    def recv_msg(sock):
        raw_length = sock.recv(TcpTransport.HEADER_SIZE)
        if not raw_length:
            return None
        length = int.from_bytes(raw_length, byteorder="big")
        buffer = bytearray()
        while len(buffer) < length:
            packet = sock.recv(length - len(buffer))
            if not packet:
                return None
            buffer.extend(packet)
        return json.loads(bytes(buffer).decode("utf-8"))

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

    Uses Android's RFCOMM Bluetooth sockets via Pyjnius (the JVM bridge bundled
    by Buildozer). The same 4-byte length-prefixed JSON framing as TcpTransport
    is reused, written over the Bluetooth socket's input/output streams.

    This requires an Android device with Bluetooth permissions and the `pyjnius`
    package (bundled by Buildozer). On desktop neither is available, so
    `available` is False and the TCP transport is used instead.
    """

    SPP_UUID = "00001101-0000-1000-8000-00805F9B34FB"

    def __init__(self, uuid_str=None):
        self.uuid = uuid_str or self.SPP_UUID
        self._provider = None
        try:
            # plyer is the lightweight availability proxy; the actual sockets
            # are opened through Pyjnius (android.bluetooth.*) at connect time.
            from plyer import bluetooth
            self._provider = bluetooth
        except Exception:
            self._provider = None

    @property
    def available(self):
        return self._provider is not None

    def _adapter(self):
        from jnius import autoclass, cast  # noqa: F401  (ensures pyjnius on Android)
        BluetoothAdapter = autoclass("android.bluetooth.BluetoothAdapter")
        UUID = autoclass("java.util.UUID")
        adapter = BluetoothAdapter.getDefaultAdapter()
        if adapter is None:
            raise RuntimeError("Bluetooth non disponible sur cet appareil.")
        return adapter, UUID

    def listen(self, port=1):
        adapter, UUID = self._adapter()
        java_uuid = UUID.fromString(self.uuid)
        listener = adapter.listenUsingRfcommWithServiceRecord(adapter.getName(), java_uuid)
        sock = listener.accept()
        sock.connect() if False else None  # server socket already connected on accept
        return None, sock

    def connect(self, ip, port=1):
        # `ip` is interpreted as the remote device Bluetooth MAC address.
        adapter, UUID = self._adapter()
        BluetoothDevice = autoclass("android.bluetooth.BluetoothDevice")
        device = adapter.getRemoteDevice(ip)
        java_uuid = UUID.fromString(self.uuid)
        sock = device.createRfcommSocketToServiceRecord(java_uuid)
        sock.connect()
        return sock

    def send_msg(self, sock, data):
        payload = json.dumps(data).encode("utf-8")
        out = sock.getOutputStream()
        out.write(len(payload).to_bytes(self.HEADER_SIZE, byteorder="big"))
        out.write(payload)
        out.flush()

    def recv_msg(self, sock):
        inp = sock.getInputStream()
        header = self._read_exact(inp, self.HEADER_SIZE)
        if not header:
            return None
        length = int.from_bytes(header, byteorder="big")
        body = self._read_exact(inp, length)
        if not body:
            return None
        return json.loads(bytes(body).decode("utf-8"))

    @staticmethod
    def _read_exact(stream, n):
        buf = bytearray()
        while len(buf) < n:
            b = stream.read()
            if b < 0:  # EOF
                return None if not buf else bytes(buf)
            buf.append(b)
        return bytes(buf)
