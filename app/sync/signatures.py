import base64
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from app.database.connection import DatabaseConnection
from app.core.exceptions import PermissionDeniedError
from app.repositories.choir_repository import ChoirRepository
from app.repositories.user_repository import UserRepository


def canonical_json(data):
    return json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


class DeviceSigningKey:
    def __init__(self, user_uuid, device_uuid, private_key):
        self.user_uuid = user_uuid
        self.device_uuid = device_uuid
        self.private_key = private_key
        self.public_key = base64.b64encode(
            private_key.public_key().public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )
        ).decode("ascii")

    def sign(self, data):
        return base64.b64encode(self.private_key.sign(canonical_json(data))).decode("ascii")

    @staticmethod
    def verify(public_key, data, signature):
        try:
            decoded_key = base64.b64decode(public_key, validate=True)
            decoded_signature = base64.b64decode(signature, validate=True)
            Ed25519PublicKey.from_public_bytes(decoded_key).verify(
                decoded_signature, canonical_json(data)
            )
            return True
        except (InvalidSignature, TypeError, ValueError):
            return False

    @staticmethod
    def is_valid_public_key(public_key):
        try:
            Ed25519PublicKey.from_public_bytes(
                base64.b64decode(public_key, validate=True)
            )
            return True
        except (TypeError, ValueError):
            return False


class DeviceKeyStore:
    def __init__(self):
        self.db = DatabaseConnection()

    def get_or_create(self, user_id, device_uuid):
        if not device_uuid:
            raise ValueError("L'identifiant de cet appareil est requis pour signer.")
        row = self.db.fetch_one("""
            SELECT public_key, private_key
            FROM user_device_keys
            WHERE user_id = ? AND device_uuid = ?
        """, (user_id, device_uuid))
        if row:
            if not row["private_key"]:
                raise PermissionDeniedError("La clé privée de cet appareil est indisponible.")
            private_bytes = base64.b64decode(row["private_key"], validate=True)
            key = Ed25519PrivateKey.from_private_bytes(private_bytes)
            identity = DeviceSigningKey(
                UserRepository().get_by_id(user_id).uuid, device_uuid, key
            )
            if identity.public_key != row["public_key"]:
                raise PermissionDeniedError("La clé de signature locale est incohérente.")
            return identity

        private_key = Ed25519PrivateKey.generate()
        identity = DeviceSigningKey(
            UserRepository().get_by_id(user_id).uuid, device_uuid, private_key
        )
        private_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )
        self.db.execute_query("""
            INSERT INTO user_device_keys (user_id, device_uuid, public_key, private_key)
            VALUES (?, ?, ?, ?)
        """, (
            user_id,
            device_uuid,
            identity.public_key,
            base64.b64encode(private_bytes).decode("ascii"),
        ))
        return identity

    def trust_peer_key(self, user_id, device_uuid, public_key):
        if not DeviceSigningKey.is_valid_public_key(public_key):
            raise ValueError("La clé publique de l'appareil distant est invalide.")
        row = self.db.fetch_one("""
            SELECT public_key FROM user_device_keys
            WHERE user_id = ? AND device_uuid = ?
        """, (user_id, device_uuid))
        if row:
            if row["public_key"] != public_key:
                raise PermissionDeniedError("La clé de cet appareil a changé sans ré-enrôlement.")
            return
        self.db.execute_query("""
            INSERT INTO user_device_keys (user_id, device_uuid, public_key)
            VALUES (?, ?, ?)
        """, (user_id, device_uuid, public_key))

    def get_trusted_public_key(self, user_id, device_uuid):
        row = self.db.fetch_one("""
            SELECT public_key FROM user_device_keys
            WHERE user_id = ? AND device_uuid = ?
        """, (user_id, device_uuid))
        return row["public_key"] if row else None

    def get_local_public_key(self, user_id, device_uuid):
        row = self.db.fetch_one("""
            SELECT public_key FROM user_device_keys
            WHERE user_id = ? AND device_uuid = ? AND private_key IS NOT NULL
        """, (user_id, device_uuid))
        return row["public_key"] if row else None

    def get_user_public_key(self, user_id):
        identity = self.get_user_public_identity(user_id)
        return identity["public_key"] if identity else None

    def get_user_public_identity(self, user_id):
        row = self.db.fetch_one("""
            SELECT device_uuid, public_key FROM user_device_keys
            WHERE user_id = ? ORDER BY created_at, id LIMIT 1
        """, (user_id,))
        return dict(row) if row else None


class ProgramSignatureService:
    @staticmethod
    def payload(program):
        choir = ChoirRepository().get_by_id(program.choir_id)
        if choir is None:
            raise ValueError("La chorale du programme est introuvable.")
        return {
            "uuid": program.uuid,
            "choir_uuid": choir.uuid,
            "title": program.title,
            "description": program.description,
            "event_date": program.event_date,
            "expiration_date": program.expiration_date,
            "status": program.status,
            "version": program.version,
            "owner_uuid": program.owner_uuid,
            "owner_public_key": program.owner_public_key,
            "ownership_generation": program.ownership_generation,
            "is_deleted": program.is_deleted,
            "songs": [{
                "song_uuid": song.uuid,
                "position": position,
                "function": function,
                "function_uuid": program.function_uuids.get(position),
            } for song, position, function in program.songs],
        }

    @classmethod
    def sign_program(cls, program, identity):
        program.owner_public_key = program.owner_public_key or identity.public_key
        if program.owner_uuid != identity.user_uuid:
            raise PermissionDeniedError("Seul le propriétaire peut signer ce programme.")
        if program.owner_public_key != identity.public_key:
            raise PermissionDeniedError(
                "Cette clé n'est pas autorisée à signer le programme sur cet appareil."
            )
        program.signature_public_key = identity.public_key
        program.owner_signature = identity.sign(cls.payload(program))

    @classmethod
    def sign_program_transition(cls, program, identity):
        program.signature_public_key = identity.public_key
        program.owner_signature = identity.sign(cls.payload(program))

    @classmethod
    def verify_program(cls, program):
        if not program.signature_public_key or not program.owner_signature:
            return False
        return DeviceSigningKey.verify(
            program.signature_public_key,
            cls.payload(program),
            program.owner_signature,
        )

    @staticmethod
    def transfer_payload(
        program_uuid, previous_owner_uuid, new_owner_uuid,
        previous_public_key, new_public_key, new_owner_device_uuid,
        generation, version,
        actor_uuid, action, reason
    ):
        return {
            "program_uuid": program_uuid,
            "previous_owner_uuid": previous_owner_uuid,
            "new_owner_uuid": new_owner_uuid,
            "previous_public_key": previous_public_key,
            "new_public_key": new_public_key,
            "new_owner_device_uuid": new_owner_device_uuid,
            "ownership_generation": generation,
            "version": version,
            "actor_uuid": actor_uuid,
            "action": action,
            "reason": reason,
        }

    @staticmethod
    def verify_transfer(entry):
        data = entry.get("data", {})
        signature = data.get("transition_signature")
        public_key = data.get("transition_public_key")
        payload = data.get("transition_payload")
        return bool(
            signature and public_key and isinstance(payload, dict)
            and DeviceSigningKey.verify(public_key, payload, signature)
        )


def trusted_program_key(user_uuid, device_uuid):
    user = UserRepository().get_by_uuid(user_uuid)
    if user is None:
        return None
    return DeviceKeyStore().get_trusted_public_key(user.id, device_uuid)
