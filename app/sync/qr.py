import json
import logging
import socket
import uuid
import os
import tempfile
from datetime import datetime, timedelta

# Pure-python QR generation is provided by the optional `qrcode` package
# (added to requirements.txt). If it is not installed we fall back to
# displaying / exchanging the raw JSON payload (see sync screen).
try:
    import qrcode
    _HAS_QRCODE = True
except ImportError:  # pragma: no cover - optional dependency
    _HAS_QRCODE = False


logger = logging.getLogger(__name__)


class QRManager:
    # Default lifetime of a generated sync session token (Doc 6 §16 / Doc 11 §11)
    DEFAULT_SYNC_TTL_SECONDS = 600
    DEFAULT_CHOIR_INVITE_TTL_SECONDS = 600
    MAX_PAYLOAD_LENGTH = 4096

    @staticmethod
    def get_local_ip():
        """
        Attempts to get the active LAN IP address of the device.
        """
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # Doesn't need to be reachable, just triggers OS routing to determine local interface IP
            s.connect(('10.255.255.255', 1))
            ip = s.getsockname()[0]
        except Exception:
            ip = '127.0.0.1'
        finally:
            s.close()
        return ip

    @classmethod
    def _with_expiry(cls, payload, ttl_seconds):
        if ttl_seconds:
            payload["expires_at"] = (datetime.now() + timedelta(seconds=ttl_seconds)).isoformat()
        return payload

    @classmethod
    def generate_sync_payload(
        cls, choir_uuid, device_uuid, port=50001,
        ttl_seconds=DEFAULT_SYNC_TTL_SECONDS, transport="tcp", ip=None,
        device_name=None, fallbacks=None, signing_identity=None
    ):
        """
        Generates the JSON payload to be embedded in the QR Code used to start
        a P2P synchronisation session (Doc 6 §4.1 / F070 / F071). The payload
        carries a temporary session token and an expiry timestamp.
        """
        if ttl_seconds is None or ttl_seconds <= 0:
            raise ValueError("Une session de synchronisation doit expirer après un délai positif.")
        payload = {
            "type": "SYNC_SESSION",
            "choir_uuid": choir_uuid,
            "device_uuid": device_uuid,
            "session": str(uuid.uuid4()),
            "transport": transport,
            "port": port
        }
        if ip is not None:
            payload["ip"] = ip
        elif transport == "tcp":
            payload["ip"] = cls.get_local_ip()
        if device_name:
            payload["device_name"] = device_name
        if fallbacks:
            payload["fallbacks"] = list(fallbacks)
        cls._with_expiry(payload, ttl_seconds)
        if signing_identity is not None:
            payload["user_uuid"] = signing_identity.user_uuid
            payload["signing_public_key"] = signing_identity.public_key
            payload["signature"] = signing_identity.sign(payload)
        return json.dumps(payload)

    @classmethod
    def generate_choir_invite(
        cls, choir_uuid, ttl_seconds=None, ip=None, port=None,
        user_name=None, device_uuid=None, signing_identity=None
    ):
        """
        Generates a legacy local invite or a signed, temporary offline invite.
        """
        payload = {
            "type": "CHOIR_INVITE",
            "choir_uuid": choir_uuid
        }
        if signing_identity is not None:
            if (
                not ip or type(port) is not int or not 1 <= port <= 65535
                or not user_name or not device_uuid
            ):
                raise ValueError("Les informations de l'invitation sont invalides.")
            if ttl_seconds is None:
                ttl_seconds = cls.DEFAULT_CHOIR_INVITE_TTL_SECONDS
            if ttl_seconds <= 0:
                raise ValueError("Une invitation doit expirer après un délai positif.")
            payload.update({
                "version": 2,
                "session": str(uuid.uuid4()),
                "ip": ip,
                "port": port,
                "user_uuid": signing_identity.user_uuid,
                "user_name": user_name,
                "device_uuid": device_uuid,
                "signing_public_key": signing_identity.public_key,
            })
        cls._with_expiry(payload, ttl_seconds)
        if signing_identity is not None:
            payload["signature"] = signing_identity.sign(payload)
        return json.dumps(payload)

    @staticmethod
    def is_expired(payload_dict, now=None):
        """
        Returns True if the payload carries an `expires_at` timestamp that is
        in the past (Doc 6 §16 / Doc 11 §11). Payloads without an expiry never
        expire.
        """
        if not isinstance(payload_dict, dict):
            return False
        exp = payload_dict.get("expires_at")
        if not exp:
            if payload_dict.get("type") == "SYNC_SESSION":
                return True
            if (
                payload_dict.get("type") == "CHOIR_INVITE"
                and payload_dict.get("version") == 2
            ):
                return True
            return False
        try:
            exp_dt = datetime.fromisoformat(exp)
        except (TypeError, ValueError):
            return True
        now = now or datetime.now(exp_dt.tzinfo)
        return now >= exp_dt

    @staticmethod
    def parse_sync_payload(payload_str):
        """
        Parses a payload scanned / pasted from a QR Code (SYNC_SESSION or
        CHOIR_INVITE). Returns the parsed dict, or None on error.
        """
        if not isinstance(payload_str, str):
            return None
        payload_str = payload_str.strip()
        if not payload_str or len(payload_str) > QRManager.MAX_PAYLOAD_LENGTH:
            return None
        try:
            data = json.loads(payload_str)
        except json.JSONDecodeError:
            # The user may have pasted only the raw UUID (legacy join flow).
            if len(payload_str) > 128:
                return None
            return {"type": "RAW_UUID", "choir_uuid": payload_str}
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("choir_uuid"), str)
            or not data["choir_uuid"].strip()
            or len(data["choir_uuid"]) > 128
            or data.get("type") not in (
                None, "SYNC_SESSION", "CHOIR_INVITE", "RAW_UUID"
            )
        ):
            return None
        return data

    @classmethod
    def _build_qr_image(cls, payload_str, box_size=8, border=4):
        if not _HAS_QRCODE or not payload_str:
            return None
        qr = qrcode.QRCode(box_size=box_size, border=border)
        qr.add_data(payload_str)
        qr.make(fit=True)
        return qr.make_image(fill_color="black", back_color="white")

    @classmethod
    def render_qr_texture(cls, payload_str, box_size=4, border=4):
        """
        Renders the payload directly to an in-memory Kivy Texture without
        creating any temporary PNG file on disk.
        Returns the Texture, or None if `qrcode` is unavailable or payload is empty.
        """
        img = cls._build_qr_image(payload_str, box_size=box_size, border=border)
        if img is None:
            return None

        from kivy.graphics.texture import Texture

        rgba_img = img.convert("RGBA")
        width, height = rgba_img.size
        texture = Texture.create(size=(width, height), colorfmt="rgba")
        texture.blit_buffer(rgba_img.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
        texture.flip_vertical()
        texture.mag_filter = "nearest"
        texture.min_filter = "nearest"
        return texture

    @classmethod
    def render_qr_tempfile(cls, payload_str, size=320, scope="default"):
        """
        Renders the payload to a PNG QR code, replacing the previous image
        generated for the same scope.
        Returns the file path, or None if the `qrcode` library is unavailable.
        """
        img = cls._build_qr_image(payload_str, box_size=8, border=4)
        if img is None:
            return None
        if not scope or not all(char.isalnum() or char in "_-" for char in scope):
            raise ValueError("La portée du fichier QR est invalide.")

        prefix = f"choralbook_qr_{scope}_"
        temp_dir = tempfile.gettempdir()
        fd, path = tempfile.mkstemp(suffix=".png", prefix=prefix, dir=temp_dir)
        os.close(fd)
        try:
            img.save(path)
        except Exception:
            os.remove(path)
            raise

        for filename in os.listdir(temp_dir):
            if filename.startswith(prefix) and filename.endswith(".png"):
                old_path = os.path.join(temp_dir, filename)
                if os.path.abspath(old_path) == os.path.abspath(path):
                    continue
                try:
                    os.remove(old_path)
                except FileNotFoundError:
                    continue
                except OSError:
                    logger.warning(
                        "Impossible de supprimer l'ancien QR temporaire %s.",
                        old_path,
                        exc_info=True
                    )

        return path
