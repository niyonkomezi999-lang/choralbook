import hmac
import ipaddress
import json
import logging
import socket
import threading
import time
import uuid

from app.core.constants import can_invite_members
from app.repositories.choir_repository import ChoirRepository
from app.repositories.user_repository import UserRepository
from app.services.choir_service import ChoirService
from app.sync.qr import QRManager
from app.sync.signatures import DeviceKeyStore, DeviceSigningKey
from app.sync.transport import TcpTransport


logger = logging.getLogger(__name__)
APPROVAL_TIMEOUT_SECONDS = 25
MAX_INVITATION_TTL_SECONDS = 600


def _valid_uuid(value):
    if not isinstance(value, str):
        return False
    try:
        return str(uuid.UUID(value)) == value.lower()
    except (ValueError, AttributeError):
        return False


def _valid_name(value):
    return (
        isinstance(value, str)
        and value == value.strip()
        and 0 < len(value) <= 128
        and not any(ord(character) < 32 for character in value)
    )


def validate_choir_invite(payload):
    if not isinstance(payload, dict) or payload.get("type") != "CHOIR_INVITE":
        raise ValueError("Ce QR Code n'est pas une invitation de chorale.")
    if payload.get("version") != 2:
        raise ValueError("Cette ancienne invitation ne permet pas une adhésion hors ligne.")
    if (
        not _valid_uuid(payload.get("choir_uuid"))
        or not _valid_uuid(payload.get("session"))
        or not _valid_uuid(payload.get("user_uuid"))
        or not _valid_uuid(payload.get("device_uuid"))
    ):
        raise ValueError("Les identifiants de l'invitation sont invalides.")
    if not _valid_name(payload.get("user_name")):
        raise ValueError("Le nom de l'hôte dans l'invitation est invalide.")
    if (
        not isinstance(payload.get("ip"), str)
        or len(payload["ip"]) > 64
        or type(payload.get("port")) is not int
        or not 1 <= payload["port"] <= 65535
    ):
        raise ValueError("L'adresse de l'hôte dans l'invitation est invalide.")
    try:
        address = ipaddress.ip_address(payload["ip"])
    except ValueError as exc:
        raise ValueError("L'adresse IP de l'invitation est invalide.") from exc
    if not address.is_private and not address.is_loopback and not address.is_link_local:
        raise ValueError("L'invitation doit utiliser une adresse du réseau local.")
    if QRManager.is_expired(payload):
        raise ValueError("Cette invitation a expiré.")
    signing_key = payload.get("signing_public_key")
    signature = payload.get("signature")
    if not isinstance(signing_key, str) or not DeviceSigningKey.is_valid_public_key(
        signing_key
    ):
        raise ValueError("La clé de signature de l'hôte est invalide.")
    if not isinstance(signature, str):
        raise ValueError("La signature de l'invitation est manquante.")
    signed_payload = {
        key: value for key, value in payload.items() if key != "signature"
    }
    if not DeviceSigningKey.verify(signing_key, signed_payload, signature):
        raise ValueError("La signature de l'invitation est invalide.")
    return dict(payload)


class ChoirInviteServer(threading.Thread):
    def __init__(
        self, choir_id, user_id, device_uuid, on_ready,
        on_peer_request, on_error, on_joined=None, host_ip=None,
        ttl_seconds=MAX_INVITATION_TTL_SECONDS
    ):
        super().__init__(daemon=True)
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= MAX_INVITATION_TTL_SECONDS:
            raise ValueError("La durée de l'invitation est hors limites.")
        self.choir_id = choir_id
        self.user_id = user_id
        self.device_uuid = device_uuid
        self.on_ready = on_ready
        self.on_peer_request = on_peer_request
        self.on_error = on_error
        self.on_joined = on_joined
        self.host_ip = host_ip
        self.ttl_seconds = ttl_seconds
        self.running = True
        self._stop_event = threading.Event()
        self.server_socket = None
        self.client_socket = None
        self.invitation_payload = None

    def stop(self):
        self.running = False
        self._stop_event.set()
        for sock in (self.client_socket, self.server_socket):
            if sock is not None:
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    sock.close()
                except OSError:
                    logger.debug("Unable to close a choir invitation socket.", exc_info=True)

    def _emit_error(self, message):
        if self.on_error:
            self.on_error(message)

    def run(self):
        try:
            choir = ChoirRepository().get_by_id(self.choir_id)
            host_user = UserRepository().get_by_id(self.user_id)
            if choir is None or host_user is None:
                raise ValueError("La chorale ou l'utilisateur hôte est introuvable.")
            host_role = ChoirRepository().get_member_role(
                choir.id, host_user.id
            )
            if not can_invite_members(host_role):
                raise ValueError(
                    "Seuls les administrateurs et chefs de chœur peuvent "
                    "inviter un membre."
                )

            identity = DeviceKeyStore().get_or_create(
                self.user_id, self.device_uuid
            )
            server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket = server
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("0.0.0.0", 0))
            server.listen(1)
            server.settimeout(0.5)

            host_ip = self.host_ip or QRManager.get_local_ip()
            if self.host_ip is None and ipaddress.ip_address(host_ip).is_loopback:
                raise RuntimeError(
                    "Aucune adresse réseau locale n'est disponible pour l'invitation."
                )
            payload = QRManager.generate_choir_invite(
                choir.uuid,
                ttl_seconds=self.ttl_seconds,
                ip=host_ip,
                port=server.getsockname()[1],
                user_name=host_user.name,
                device_uuid=self.device_uuid,
                signing_identity=identity
            )
            self.invitation_payload = validate_choir_invite(
                QRManager.parse_sync_payload(payload)
            )
            if self.on_ready:
                self.on_ready(payload)

            deadline = time.monotonic() + self.ttl_seconds
            while self.running and time.monotonic() < deadline:
                try:
                    client, _address = server.accept()
                except socket.timeout:
                    continue
                self.client_socket = client
                client.settimeout(APPROVAL_TIMEOUT_SECONDS + 10)
                self._handle_client(
                    client, choir, host_user, host_role, identity
                )
                break
            if self.running and time.monotonic() >= deadline:
                self._emit_error("L'invitation de chorale a expiré.")
        except Exception as exc:
            if self.running:
                logger.error("La session d'invitation a échoué : %s", exc)
                self._emit_error(str(exc))
        finally:
            self.stop()

    def _handle_client(
        self, client, choir, host_user, host_role, identity
    ):
        request = TcpTransport.recv_msg(client)
        if not isinstance(request, dict):
            raise ValueError("La demande d'adhésion est invalide.")
        required = {
            "type", "version", "session", "choir_uuid", "user_uuid",
            "user_name", "device_uuid", "signing_public_key", "nonce",
            "signature"
        }
        if set(request) != required:
            raise ValueError("La demande d'adhésion contient des champs inattendus.")
        if (
            request.get("type") != "CHOIR_JOIN_REQUEST"
            or type(request.get("version")) is not int
            or request.get("version") != 1
            or request.get("choir_uuid") != choir.uuid
            or not hmac.compare_digest(
                str(request.get("session", "")),
                str(self.invitation_payload["session"])
            )
        ):
            raise ValueError("La demande ne correspond pas à cette invitation.")
        if (
            not _valid_uuid(request.get("user_uuid"))
            or not _valid_uuid(request.get("device_uuid"))
            or not _valid_uuid(request.get("nonce"))
            or request.get("user_uuid") == host_user.uuid
            or request.get("device_uuid") == self.device_uuid
            or not _valid_name(request.get("user_name"))
        ):
            raise ValueError("L'identité du membre demandeur est invalide.")
        peer_key = request["signing_public_key"]
        signed_request = {
            key: value for key, value in request.items() if key != "signature"
        }
        if not DeviceSigningKey.verify(
            peer_key, signed_request, request["signature"]
        ):
            raise ValueError("La signature de la demande d'adhésion est invalide.")

        peer_user = UserRepository().get_by_uuid(request["user_uuid"])
        if peer_user:
            trusted_key = DeviceKeyStore().get_trusted_public_key(
                peer_user.id, request["device_uuid"]
            )
            if trusted_key and trusted_key != peer_key:
                raise ValueError("La clé de cet appareil ne correspond pas au profil.")

        if not self.on_peer_request:
            raise RuntimeError("La confirmation de l'hôte n'est pas disponible.")
        decision = threading.Event()
        accepted = []
        decision_lock = threading.Lock()

        def respond(is_accepted):
            with decision_lock:
                if not decision.is_set():
                    accepted.append(bool(is_accepted))
                    decision.set()

        self.on_peer_request(
            request["user_name"], request["user_uuid"], respond
        )
        approval_deadline = time.monotonic() + APPROVAL_TIMEOUT_SECONDS
        while not decision.wait(0.25):
            if not self.running:
                raise ConnectionError("La demande d'adhésion a été annulée.")
            if time.monotonic() >= approval_deadline:
                self._send_response(
                    client, identity, choir, host_user, host_role, request,
                    accepted=False,
                    error="L'hôte n'a pas répondu à temps."
                )
                raise TimeoutError("La demande d'adhésion n'a pas été confirmée.")

        if not accepted[0]:
            self._send_response(
                client, identity, choir, host_user, host_role, request,
                accepted=False,
                error="La demande d'adhésion a été refusée."
            )
            self._emit_error("La demande d'adhésion a été refusée.")
            return

        invited_user = ChoirService().add_invited_member(
            choir.id,
            host_user.id,
            request["user_uuid"],
            request["user_name"],
            request["device_uuid"],
            peer_key
        )
        self._send_response(
            client,
            identity,
            choir,
            host_user,
            host_role,
            request,
            accepted=True,
        )
        if self.on_joined:
            self.on_joined(invited_user)

    def _send_response(
        self, client, identity, choir, host_user, host_role, request,
        accepted, error=None
    ):
        response = {
            "type": "CHOIR_JOIN_RESPONSE",
            "version": 1,
            "ok": accepted,
            "session": self.invitation_payload["session"],
            "choir_uuid": choir.uuid,
            "nonce": request["nonce"],
            "host_user_uuid": host_user.uuid,
            "host_user_name": host_user.name,
            "host_device_uuid": self.device_uuid,
            "host_public_key": identity.public_key,
        }
        if accepted:
            response.update({
                "choir_name": choir.name,
                "choir_description": choir.description,
                "host_role": host_role,
            })
        else:
            response["error"] = error or "L'hôte a refusé la demande."
        response["signature"] = identity.sign(response)
        TcpTransport.send_msg(client, response)


class ChoirInviteClient:
    def __init__(self, invitation, local_user, device_uuid):
        self.invitation = validate_choir_invite(invitation)
        if local_user is None or not _valid_uuid(device_uuid):
            raise ValueError("L'identité locale est invalide.")
        self.local_user = local_user
        self.device_uuid = device_uuid

    def join(self):
        identity = DeviceKeyStore().get_or_create(
            self.local_user.id, self.device_uuid
        )
        nonce = str(uuid.uuid4())
        request = {
            "type": "CHOIR_JOIN_REQUEST",
            "version": 1,
            "session": self.invitation["session"],
            "choir_uuid": self.invitation["choir_uuid"],
            "user_uuid": self.local_user.uuid,
            "user_name": self.local_user.name,
            "device_uuid": self.device_uuid,
            "signing_public_key": identity.public_key,
            "nonce": nonce,
        }
        request["signature"] = identity.sign(request)

        sock = TcpTransport.connect(
            self.invitation["ip"], self.invitation["port"]
        )
        try:
            TcpTransport.send_msg(sock, request)
            response = TcpTransport.recv_msg(sock)
        finally:
            TcpTransport.close(sock)

        if not isinstance(response, dict):
            raise ValueError("La réponse de l'hôte est invalide.")
        signature = response.get("signature")
        signed_response = {
            key: value for key, value in response.items() if key != "signature"
        }
        if not DeviceSigningKey.verify(
            self.invitation["signing_public_key"],
            signed_response,
            signature or ""
        ):
            raise ValueError("La signature de la réponse de l'hôte est invalide.")
        if (
            response.get("type") != "CHOIR_JOIN_RESPONSE"
            or type(response.get("version")) is not int
            or response.get("version") != 1
            or response.get("session") != self.invitation["session"]
            or response.get("choir_uuid") != self.invitation["choir_uuid"]
            or response.get("nonce") != nonce
            or response.get("host_user_uuid") != self.invitation["user_uuid"]
            or response.get("host_device_uuid") != self.invitation["device_uuid"]
            or response.get("host_public_key")
            != self.invitation["signing_public_key"]
        ):
            raise ValueError("La réponse ne correspond pas à cette invitation.")
        if not response.get("ok"):
            message = response.get("error")
            raise PermissionError(
                message if isinstance(message, str) and message else
                "L'hôte a refusé la demande d'adhésion."
            )
        if (
            not _valid_name(response.get("choir_name"))
            or not _valid_name(response.get("host_user_name"))
            or not can_invite_members(response.get("host_role"))
        ):
            raise ValueError("Les informations de la chorale reçues sont invalides.")
        return ChoirService().import_invited_choir({
            "choir_uuid": response["choir_uuid"],
            "choir_name": response["choir_name"],
            "choir_description": response.get("choir_description"),
            "host_user_uuid": response["host_user_uuid"],
            "host_user_name": response["host_user_name"],
            "host_device_uuid": response["host_device_uuid"],
            "host_public_key": response["host_public_key"],
            "host_role": response["host_role"],
        }, self.local_user.id)
