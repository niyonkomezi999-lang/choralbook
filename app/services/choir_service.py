import uuid
from app.database.connection import DatabaseConnection
from app.repositories.choir_repository import ChoirRepository
from app.repositories.user_repository import UserRepository
from app.models.choir import Choir
from app.models.user import User
from app.core.exceptions import ChoirNotFoundError, PermissionDeniedError
from app.core.constants import (
    ROLE_ADMIN,
    ROLE_CHOIR_MASTER,
    ROLE_MEMBER,
    can_invite_members,
)
from app.core.app_config import AppConfig
from app.sync.signatures import DeviceSigningKey

class ChoirService:
    def __init__(self):
        self.choir_repo = ChoirRepository()

    def create_choir(self, name, description=None, logo=None, owner_id=None):
        if not name or not name.strip():
            raise ValueError("Le nom de la chorale ne peut pas être vide.")
            
        choir_uuid = str(uuid.uuid4())
        new_choir = Choir(uuid=choir_uuid, name=name, description=description, logo=logo, owner_id=owner_id)
        return self.choir_repo.create(new_choir)

    def join_choir(self, choir_uuid, user_id):
        choir = self.choir_repo.get_by_uuid(choir_uuid)
        if not choir:
            raise ChoirNotFoundError(f"Chorale introuvable pour l'UUID {choir_uuid}.")
            
        # Check if already a member
        existing_role = self.choir_repo.get_member_role(choir.id, user_id)
        if existing_role:
            return choir, existing_role
            
        # Add as member
        self.choir_repo.add_member(choir.id, user_id, ROLE_MEMBER)
        return choir, ROLE_MEMBER

    def add_invited_member(
        self, choir_id, actor_user_id, user_uuid, user_name,
        device_uuid, public_key
    ):
        if not user_uuid or not device_uuid or not user_name or len(user_name) > 128:
            raise ValueError("L'identité du membre invité est invalide.")
        if not DeviceSigningKey.is_valid_public_key(public_key):
            raise ValueError("La clé publique de l'appareil est invalide.")

        def add_member(cursor):
            cursor.execute(
                "SELECT role FROM choir_members WHERE choir_id = ? AND user_id = ?",
                (choir_id, actor_user_id)
            )
            actor = cursor.fetchone()
            if not actor or not can_invite_members(actor["role"]):
                raise PermissionDeniedError(
                    "Seuls les administrateurs et chefs de chœur peuvent "
                    "approuver une adhésion."
                )

            cursor.execute("SELECT id FROM users WHERE uuid = ?", (user_uuid,))
            existing_user = cursor.fetchone()
            if existing_user:
                invited_user_id = existing_user["id"]
            else:
                cursor.execute(
                    "INSERT INTO users (uuid, name) VALUES (?, ?)",
                    (user_uuid, user_name)
                )
                invited_user_id = cursor.lastrowid

            cursor.execute(
                "SELECT role FROM choir_members WHERE choir_id = ? AND user_id = ?",
                (choir_id, invited_user_id)
            )
            if cursor.fetchone() is None:
                cursor.execute(
                    """
                    INSERT INTO choir_members (choir_id, user_id, role)
                    VALUES (?, ?, ?)
                    """,
                    (choir_id, invited_user_id, ROLE_MEMBER)
                )

            cursor.execute(
                """
                SELECT user_id, device_uuid, public_key FROM user_device_keys
                WHERE (user_id = ? AND device_uuid = ?) OR public_key = ?
                """,
                (invited_user_id, device_uuid, public_key)
            )
            existing_key = cursor.fetchone()
            if existing_key and (
                existing_key["user_id"] != invited_user_id
                or existing_key["device_uuid"] != device_uuid
                or existing_key["public_key"] != public_key
            ):
                raise PermissionDeniedError(
                    "La clé de signature de cet appareil a changé."
                )
            if not existing_key:
                cursor.execute(
                    """
                    INSERT INTO user_device_keys (
                        user_id, device_uuid, public_key
                    ) VALUES (?, ?, ?)
                    """,
                    (invited_user_id, device_uuid, public_key)
                )
            return invited_user_id

        invited_user_id = DatabaseConnection().execute_transaction(
            [add_member]
        )[0]
        return UserRepository().get_by_id(invited_user_id)

    def import_invited_choir(self, invitation, local_user_id):
        required = (
            "choir_uuid", "choir_name", "host_user_uuid", "host_user_name",
            "host_device_uuid", "host_public_key"
        )
        if not isinstance(invitation, dict) or any(
            not isinstance(invitation.get(field), str)
            or not invitation[field].strip()
            for field in required
        ):
            raise ValueError("Les informations de la chorale invitée sont invalides.")
        host_role = invitation.get("host_role", ROLE_ADMIN)
        if not can_invite_members(host_role):
            raise ValueError("Le rôle de l'hôte invité est invalide.")
        if not DeviceSigningKey.is_valid_public_key(invitation["host_public_key"]):
            raise ValueError("La clé de signature de l'hôte est invalide.")
        if not UserRepository().get_by_id(local_user_id):
            raise ValueError("L'utilisateur local est introuvable.")

        def import_choir(cursor):
            cursor.execute(
                "SELECT id FROM users WHERE uuid = ?",
                (invitation["host_user_uuid"],)
            )
            host = cursor.fetchone()
            if host:
                host_user_id = host["id"]
            else:
                cursor.execute(
                    "INSERT INTO users (uuid, name) VALUES (?, ?)",
                    (
                        invitation["host_user_uuid"],
                        invitation["host_user_name"]
                    )
                )
                host_user_id = cursor.lastrowid

            cursor.execute(
                "SELECT id FROM choirs WHERE uuid = ?",
                (invitation["choir_uuid"],)
            )
            existing_choir = cursor.fetchone()
            if existing_choir:
                choir_id = existing_choir["id"]
            else:
                cursor.execute(
                    """
                    INSERT INTO choirs (
                        uuid, name, description, owner_id,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, datetime('now'), datetime('now'))
                    """,
                    (
                        invitation["choir_uuid"],
                        invitation["choir_name"],
                        invitation.get("choir_description"),
                        host_user_id
                    )
                )
                choir_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT OR IGNORE INTO choir_members (choir_id, user_id, role)
                VALUES (?, ?, ?)
                """,
                (choir_id, host_user_id, host_role)
            )
            cursor.execute(
                """
                INSERT OR IGNORE INTO choir_members (choir_id, user_id, role)
                VALUES (?, ?, ?)
                """,
                (choir_id, local_user_id, ROLE_MEMBER)
            )

            cursor.execute(
                """
                SELECT user_id, device_uuid, public_key FROM user_device_keys
                WHERE device_uuid = ? OR public_key = ?
                """,
                (
                    invitation["host_device_uuid"],
                    invitation["host_public_key"]
                )
            )
            trusted_keys = cursor.fetchall()
            if any(
                row["user_id"] != host_user_id
                or row["device_uuid"] != invitation["host_device_uuid"]
                or row["public_key"] != invitation["host_public_key"]
                for row in trusted_keys
            ):
                raise PermissionDeniedError(
                    "La clé de signature de l'hôte est déjà associée à un autre appareil."
                )
            if not trusted_keys:
                cursor.execute(
                    """
                    INSERT INTO user_device_keys (
                        user_id, device_uuid, public_key
                    ) VALUES (?, ?, ?)
                    """,
                    (
                        host_user_id,
                        invitation["host_device_uuid"],
                        invitation["host_public_key"]
                    )
                )
            return choir_id

        choir_id = DatabaseConnection().execute_transaction([import_choir])[0]
        return self.choir_repo.get_by_id(choir_id)

    def list_user_choirs(self, user_id):
        return self.choir_repo.get_choirs_by_user(user_id)

    def get_choir(self, choir_id):
        choir = self.choir_repo.get_by_id(choir_id)
        if not choir:
            raise ChoirNotFoundError(f"Chorale introuvable pour l'identifiant {choir_id}.")
        return choir

    def get_choir_by_uuid(self, choir_uuid):
        choir = self.choir_repo.get_by_uuid(choir_uuid)
        if not choir:
            return None
        return choir

    def get_members(self, choir_id):
        return self.choir_repo.get_members(choir_id)

    def add_member(self, choir_id, user_id, role=ROLE_MEMBER, actor_user_id=None):
        """Ajoute un utilisateur (déjà existant) à la chorale (admin uniquement)."""
        if actor_user_id is not None:
            actor_role = self.choir_repo.get_member_role(choir_id, actor_user_id)
            if actor_role != ROLE_ADMIN:
                raise PermissionDeniedError("Seuls les administrateurs peuvent ajouter des membres.")
        if role not in [ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER]:
            raise ValueError(f"Rôle invalide : {role}")
        if self.choir_repo.get_member_role(choir_id, user_id):
            raise ValueError("Cet utilisateur est déjà membre de la chorale.")
        self.choir_repo.add_member(choir_id, user_id, role)

    def update_member_role(self, choir_id, user_id, new_role, actor_user_id):
        # Verify actor role
        actor_role = self.choir_repo.get_member_role(choir_id, actor_user_id)
        if actor_role != ROLE_ADMIN:
            raise PermissionDeniedError("Seuls les administrateurs peuvent modifier les rôles des membres.")
            
        if new_role not in [ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER]:
            raise ValueError(f"Nouveau rôle invalide : {new_role}")
            
        # If target is the actor and they are trying to demote themselves:
        # Check if they are the last admin
        if user_id == actor_user_id and new_role != ROLE_ADMIN:
            admins_count = self.choir_repo.get_admins_count(choir_id)
            if admins_count <= 1:
                raise PermissionDeniedError("Impossible de se rétrograder : vous êtes le dernier administrateur.")

        self.choir_repo.update_member_role(choir_id, user_id, new_role)

    def remove_member(self, choir_id, user_id, actor_user_id):
        # Actor role
        actor_role = self.choir_repo.get_member_role(choir_id, actor_user_id)
        
        # Self departure is allowed
        is_self = (user_id == actor_user_id)
        if not is_self and actor_role != ROLE_ADMIN:
            raise PermissionDeniedError("Seuls les administrateurs peuvent retirer d'autres membres.")
            
        # Check last admin constraint
        target_role = self.choir_repo.get_member_role(choir_id, user_id)
        if target_role == ROLE_ADMIN:
            admins_count = self.choir_repo.get_admins_count(choir_id)
            if admins_count <= 1:
                raise PermissionDeniedError("Impossible de retirer le dernier administrateur de la chorale.")

        self.choir_repo.remove_member(choir_id, user_id)

    def get_user_role(self, choir_id, user_id):
        return self.choir_repo.get_member_role(choir_id, user_id)
        
    def delete_choir(self, choir_id, actor_user_id):
        actor_role = self.choir_repo.get_member_role(choir_id, actor_user_id)
        if actor_role != ROLE_ADMIN:
            raise PermissionDeniedError("Seuls les administrateurs peuvent supprimer une chorale.")
        choir = self.choir_repo.get_by_id(choir_id)
        if not choir:
            raise ChoirNotFoundError(f"Chorale introuvable pour l'identifiant {choir_id}.")
        active_uuid = AppConfig.get_active_choir_uuid()
        self.choir_repo.delete(choir_id)
        if active_uuid == choir.uuid:
            AppConfig.set_active_choir_uuid("")
            try:
                from app.core.choir_manager import CurrentChoirManager
                manager = CurrentChoirManager()
                if manager.current_choir and manager.current_choir.uuid == choir.uuid:
                    manager.set_choir(None)
            except Exception:
                pass
