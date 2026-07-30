import uuid
from app.repositories.choir_repository import ChoirRepository
from app.models.choir import Choir
from app.core.exceptions import ChoirNotFoundError, PermissionDeniedError, ChoralBookError
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER

class ChoirService:
    def __init__(self):
        self.choir_repo = ChoirRepository()

    def create_choir(self, name, description=None, logo=None, owner_id=None):
        if not name or not name.strip():
            raise ValueError("Choir name cannot be empty.")
            
        choir_uuid = str(uuid.uuid4())
        new_choir = Choir(uuid=choir_uuid, name=name, description=description, logo=logo, owner_id=owner_id)
        return self.choir_repo.create(new_choir)

    def join_choir(self, choir_uuid, user_id):
        choir = self.choir_repo.get_by_uuid(choir_uuid)
        if not choir:
            raise ChoirNotFoundError(f"Choir with UUID {choir_uuid} not found.")
            
        # Check if already a member
        existing_role = self.choir_repo.get_member_role(choir.id, user_id)
        if existing_role:
            return choir, existing_role
            
        # Add as member
        self.choir_repo.add_member(choir.id, user_id, ROLE_MEMBER)
        return choir, ROLE_MEMBER

    def list_user_choirs(self, user_id):
        return self.choir_repo.get_choirs_by_user(user_id)

    def get_choir(self, choir_id):
        choir = self.choir_repo.get_by_id(choir_id)
        if not choir:
            raise ChoirNotFoundError(f"Choir with ID {choir_id} not found.")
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
                raise PermissionDeniedError("Only Administrators can add members.")
        if role not in [ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER]:
            raise ValueError(f"Invalid role: {role}")
        if self.choir_repo.get_member_role(choir_id, user_id):
            raise ValueError("Cet utilisateur est déjà membre de la chorale.")
        self.choir_repo.add_member(choir_id, user_id, role)

    def update_member_role(self, choir_id, user_id, new_role, actor_user_id):
        # Verify actor role
        actor_role = self.choir_repo.get_member_role(choir_id, actor_user_id)
        if actor_role != ROLE_ADMIN:
            raise PermissionDeniedError("Only Administrators can modify member roles.")
            
        if new_role not in [ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER]:
            raise ValueError(f"Invalid role: {new_role}")
            
        # If target is the actor and they are trying to demote themselves:
        # Check if they are the last admin
        if user_id == actor_user_id and new_role != ROLE_ADMIN:
            admins_count = self.choir_repo.get_admins_count(choir_id)
            if admins_count <= 1:
                raise PermissionDeniedError("Cannot demote yourself. You are the last Administrator.")

        self.choir_repo.update_member_role(choir_id, user_id, new_role)

    def remove_member(self, choir_id, user_id, actor_user_id):
        # Actor role
        actor_role = self.choir_repo.get_member_role(choir_id, actor_user_id)
        
        # Self departure is allowed
        is_self = (user_id == actor_user_id)
        if not is_self and actor_role != ROLE_ADMIN:
            raise PermissionDeniedError("Only Administrators can remove other members.")
            
        # Check last admin constraint
        target_role = self.choir_repo.get_member_role(choir_id, user_id)
        if target_role == ROLE_ADMIN:
            admins_count = self.choir_repo.get_admins_count(choir_id)
            if admins_count <= 1:
                raise PermissionDeniedError("Cannot remove the last Administrator of the choir.")

        self.choir_repo.remove_member(choir_id, user_id)

    def get_user_role(self, choir_id, user_id):
        return self.choir_repo.get_member_role(choir_id, user_id)
        
    def delete_choir(self, choir_id, actor_user_id):
        actor_role = self.choir_repo.get_member_role(choir_id, actor_user_id)
        if actor_role != ROLE_ADMIN:
            raise PermissionDeniedError("Only Administrators can delete a choir.")
        self.choir_repo.delete(choir_id)
