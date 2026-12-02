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
    def generate_choir_invite(cls, choir_uuid, ttl_seconds=None):
        """
        Generates the JSON payload embedded in the choir invitation QR Code
        (Doc 2 F011 / F010). The QR contains only the choir identifier, never
        the songs themselves. An optional expiry may be attached.
        """
        payload = {
            "type": "CHOIR_INVITE",
            "choir_uuid": choir_uuid
        }
        return json.dumps(cls._with_expiry(payload, ttl_seconds))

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
            if isinstance(payload_dict, dict) and payload_dict.get("type") == "SYNC_SESSION":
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
        if not payload_str:
            return None
        payload_str = payload_str.strip()
        try:
            data = json.loads(payload_str)
        except Exception:
            # The user may have pasted only the raw UUID (legacy join flow).
            return {"type": "RAW_UUID", "choir_uuid": payload_str}
        if not isinstance(data, dict) or "choir_uuid" not in data:
            return None
        return data

    @classmethod
    def render_qr_tempfile(cls, payload_str, size=320, scope="default"):
        """
        Renders the payload to a PNG QR code, replacing the previous image
        generated for the same scope.
        Returns the file path, or None if the `qrcode` library is unavailable.
        """
        if not _HAS_QRCODE:
            return None
        if not scope or not all(char.isalnum() or char in "_-" for char in scope):
            raise ValueError("La portée du fichier QR est invalide.")

        qr = qrcode.QRCode(box_size=8, border=4)
        qr.add_data(payload_str)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        prefix = f"choralbook_qr_{scope}_"
        fd, path = tempfile.mkstemp(suffix=".png", prefix=prefix)
        os.close(fd)
        try:
            img.save(path)
        except Exception:
            os.remove(path)
            raise

        temp_dir = tempfile.gettempdir()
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
