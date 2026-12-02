import uuid
from app.repositories.user_repository import UserRepository
from app.models.user import User
from app.core.exceptions import UserNotFoundError

class UserService:
    def __init__(self):
        self.user_repo = UserRepository()

    def get_or_create_local_user(self, name="Chanteur", photo=None):
        users = self.user_repo.get_all()
        if users:
            # If a local profile already exists, return it
            return users[0]
            
        # Create a new local user profile
        new_uuid = str(uuid.uuid4())
        new_user = User(uuid=new_uuid, name=name, photo=photo)
        return self.user_repo.create(new_user)

    def update_profile(self, user_id, name, photo=None):
        user = self.user_repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(f"Utilisateur introuvable pour l'identifiant {user_id}.")
            
        user.name = name
        if photo is not None:
            user.photo = photo
            
        return self.user_repo.update(user)

    def get_user(self, user_id):
        user = self.user_repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(f"Utilisateur introuvable pour l'identifiant {user_id}.")
        return user

    def get_user_by_uuid(self, user_uuid):
        user = self.user_repo.get_by_uuid(user_uuid)
        if not user:
            raise UserNotFoundError(f"Utilisateur introuvable pour l'UUID {user_uuid}.")
        return user
