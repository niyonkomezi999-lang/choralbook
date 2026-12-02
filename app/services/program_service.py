import uuid
from datetime import datetime, timedelta
from app.repositories.program_repository import ProgramRepository
from app.repositories.choir_repository import ChoirRepository
from app.repositories.song_repository import SongRepository
from app.repositories.user_repository import UserRepository
from app.models.program import Program
from app.core.exceptions import PermissionDeniedError, ProgramNotFoundError, SongNotFoundError
from app.core.constants import ROLE_ADMIN, STATUS_PRIVATE
from app.sync.signatures import DeviceKeyStore, ProgramSignatureService

class ProgramService:
    def __init__(self):
        self.program_repo = ProgramRepository()
        self.choir_repo = ChoirRepository()
        self.song_repo = SongRepository()

    def _verify_member(self, choir_id, user_id):
        role = self.choir_repo.get_member_role(choir_id, user_id)
        if role is None:
            raise PermissionDeniedError("L'utilisateur doit être membre de cette chorale.")
        return role

    def _verify_owner_permission(self, program, user_id):
        if self.choir_repo.get_member_role(program.choir_id, user_id) is None:
            raise PermissionDeniedError("L'utilisateur n'est pas membre de cette chorale.")
        if program.owner_id != user_id:
            raise PermissionDeniedError("Seul le propriétaire peut modifier ce programme.")

    def can_edit_program(self, program_id, user_id, device_uuid=None):
        program = self.program_repo.get_by_id(program_id)
        if (
            program and program.owner_id == user_id
            and not program.owner_public_key
            and self.choir_repo.get_member_role(program.choir_id, user_id) is not None
        ):
            program = self.program_repo.sign_legacy_program(
                program_id, user_id, device_uuid or "local-default"
            )
        return bool(
            program
            and program.owner_id == user_id
            and self.choir_repo.get_member_role(program.choir_id, user_id) is not None
            and program.owner_public_key == DeviceKeyStore().get_local_public_key(
                user_id, device_uuid or "local-default"
            )
        )

    def get_program_functions(self, choir_id, include_archived=False):
        self.program_repo.ensure_default_functions(choir_id)
        return self.program_repo.get_functions(choir_id, include_archived)

    def create_program_function(self, choir_id, name, actor_user_id):
        self._verify_member(choir_id, actor_user_id)
        if not name or not name.strip():
            raise ValueError("Le nom de la fonction ne peut pas être vide.")
        if any(
            row["name"].casefold() == name.strip().casefold()
            for row in self.get_program_functions(choir_id, include_archived=True)
        ):
            raise ValueError("Cette fonction existe déjà dans la bibliothèque de la chorale.")
        return self.program_repo.create_function(choir_id, name, actor_user_id)

    def rename_program_function(self, choir_id, function_uuid, name, actor_user_id):
        self._verify_member(choir_id, actor_user_id)
        if not name or not name.strip():
            raise ValueError("Le nom de la fonction ne peut pas être vide.")
        functions = self.get_program_functions(choir_id, include_archived=True)
        function = next(
            (row for row in functions if row["uuid"] == function_uuid), None
        )
        if function is None:
            raise ValueError("Cette fonction n'existe pas dans la bibliothèque de la chorale.")
        if any(
            row["uuid"] != function_uuid
            and row["name"].casefold() == name.strip().casefold()
            for row in functions
        ):
            raise ValueError("Cette fonction existe déjà dans la bibliothèque de la chorale.")
        self.program_repo.rename_function(function_uuid, choir_id, name)
        return next(
            row for row in self.get_program_functions(
                choir_id, include_archived=True
            ) if row["uuid"] == function_uuid
        )

    def archive_program_function(self, choir_id, function_uuid, actor_user_id):
        self._verify_member(choir_id, actor_user_id)
        if not any(
            row["uuid"] == function_uuid
            for row in self.get_program_functions(choir_id, include_archived=True)
        ):
            raise ValueError("Cette fonction n'existe pas dans la bibliothèque de la chorale.")
        self.program_repo.archive_function(function_uuid, choir_id)

    def create_program(
        self, choir_id, title, event_date, songs_data, description=None,
        created_by=None, status=STATUS_PRIVATE, device_uuid=None
    ):
        """
        songs_data is a list of dicts/tuples: [{'song_id': 12, 'position': 1, 'function': 'Entrée'}]
        """
        self._verify_member(choir_id, created_by)
        self.get_program_functions(choir_id)
        
        if not title or not title.strip():
            raise ValueError("Le titre du programme ne peut pas être vide.")
        if not event_date:
            raise ValueError("La date de l'événement est obligatoire.")
        if not songs_data:
            raise ValueError("Le programme doit contenir au moins un chant.")

        # Event date format validation (expects YYYY-MM-DD)
        try:
            datetime.strptime(event_date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("La date doit être au format YYYY-MM-DD.")

        # Build list of songs with their mapping details
        mapped_songs = []
        function_uuids = {}
        for item in songs_data:
            song_id = item.get('song_id')
            pos = item.get('position')
            func = item.get('function', '').strip()
            if not func:
                raise ValueError("La fonction de chaque chant ne peut pas être vide.")
            
            song = self.song_repo.get_by_id(song_id)
            if not song or song.is_deleted:
                raise SongNotFoundError(f"Le chant avec l'identifiant {song_id} est introuvable ou supprimé.")
            if song.choir_id != choir_id:
                raise PermissionDeniedError(
                    "Un programme ne peut contenir que des chants de sa chorale."
                )
                
            mapped_songs.append((song, pos, func))
            if item.get("function_uuid"):
                function_uuids[pos] = item["function_uuid"]

        # Set automatic expiration date (e.g. 1 day after event date)
        event_dt = datetime.strptime(event_date, "%Y-%m-%d")
        exp_date = (event_dt + timedelta(days=1)).strftime("%Y-%m-%d")

        prog_uuid = str(uuid.uuid4())
        identity = DeviceKeyStore().get_or_create(
            created_by, device_uuid or "local-default"
        )
        program = Program(
            uuid=prog_uuid,
            choir_id=choir_id,
            title=title.strip(),
            description=description,
            event_date=event_date,
            expiration_date=exp_date,
            status=status,
            created_by=created_by,
            owner_id=created_by,
            owner_uuid=identity.user_uuid,
            owner_public_key=identity.public_key,
            songs=mapped_songs,
            function_uuids=function_uuids
        )
        ProgramSignatureService.sign_program(program, identity)
        
        return self.program_repo.create(program)

    def update_program(
        self, program_id, title, event_date, songs_data, status,
        description=None, actor_user_id=None, device_uuid=None
    ):
        existing = self.program_repo.get_by_id(program_id)
        if not existing:
            raise ProgramNotFoundError(f"Programme introuvable pour l'identifiant {program_id}.")
            
        self._verify_owner_permission(existing, actor_user_id)
        self.get_program_functions(existing.choir_id, include_archived=True)
        
        if not title or not title.strip():
            raise ValueError("Le titre du programme ne peut pas être vide.")
        if not event_date:
            raise ValueError("La date de l'événement est obligatoire.")
        if not songs_data:
            raise ValueError("Le programme doit contenir au moins un chant.")

        try:
            datetime.strptime(event_date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("La date doit être au format YYYY-MM-DD.")

        mapped_songs = []
        function_uuids = {}
        for item in songs_data:
            song_id = item.get('song_id')
            pos = item.get('position')
            func = item.get('function', '').strip()
            if not func:
                raise ValueError("La fonction de chaque chant ne peut pas être vide.")
            
            song = self.song_repo.get_by_id(song_id)
            if not song or song.is_deleted:
                raise SongNotFoundError(f"Chant introuvable pour l'identifiant {song_id}.")
            if song.choir_id != existing.choir_id:
                raise PermissionDeniedError(
                    "Un programme ne peut contenir que des chants de sa chorale."
                )
            mapped_songs.append((song, pos, func))
            if item.get("function_uuid"):
                function_uuids[pos] = item["function_uuid"]

        event_dt = datetime.strptime(event_date, "%Y-%m-%d")
        exp_date = (event_dt + timedelta(days=1)).strftime("%Y-%m-%d")

        existing.title = title.strip()
        existing.description = description
        existing.event_date = event_date
        existing.expiration_date = exp_date
        existing.status = status
        existing.songs = mapped_songs
        existing.function_uuids = function_uuids
        existing.version += 1
        identity = DeviceKeyStore().get_or_create(
            actor_user_id, device_uuid or "local-default"
        )
        ProgramSignatureService.sign_program(existing, identity)
        
        return self.program_repo.update(existing, actor_user_id)

    def delete_program(self, program_id, actor_user_id, device_uuid=None):
        existing = self.program_repo.get_by_id(program_id)
        if not existing:
            raise ProgramNotFoundError(f"Programme introuvable pour l'identifiant {program_id}.")
            
        self._verify_owner_permission(existing, actor_user_id)
        if existing.is_deleted:
            return
        existing.is_deleted = True
        existing.version += 1
        identity = DeviceKeyStore().get_or_create(
            actor_user_id, device_uuid or "local-default"
        )
        ProgramSignatureService.sign_program(existing, identity)
        self.program_repo.delete(existing, actor_user_id)

    def transfer_ownership(
        self, program_id, new_owner_id, actor_user_id, device_uuid=None
    ):
        program = self.program_repo.get_by_id(program_id)
        if not program:
            raise ProgramNotFoundError(f"Programme introuvable pour l'identifiant {program_id}.")
        self._verify_owner_permission(program, actor_user_id)
        if new_owner_id == actor_user_id:
            raise ValueError("Le nouveau propriétaire est déjà propriétaire.")
        if self.choir_repo.get_member_role(program.choir_id, new_owner_id) is None:
            raise PermissionDeniedError("Le nouveau propriétaire doit être membre de la chorale.")
        return self._transfer_to_member(
            program, new_owner_id, actor_user_id, "TRANSFERRED", None, device_uuid
        )

    def recover_ownership(
        self, program_id, new_owner_id, actor_user_id, reason, device_uuid=None
    ):
        program = self.program_repo.get_by_id(program_id)
        if not program:
            raise ProgramNotFoundError(f"Programme introuvable pour l'identifiant {program_id}.")
        self._verify_member(program.choir_id, actor_user_id)
        if self.choir_repo.get_member_role(program.choir_id, actor_user_id) != ROLE_ADMIN:
            raise PermissionDeniedError("Seul un administrateur peut récupérer la propriété.")
        if self.choir_repo.get_member_role(program.choir_id, new_owner_id) is None:
            raise PermissionDeniedError("Le nouveau propriétaire doit être membre de la chorale.")
        return self._transfer_to_member(
            program, new_owner_id, actor_user_id, "RECOVERED", reason, device_uuid
        )

    def _transfer_to_member(
        self, program, new_owner_id, actor_user_id, action, reason, device_uuid
    ):
        target_key = DeviceKeyStore().get_user_public_identity(new_owner_id)
        if not target_key:
            raise PermissionDeniedError(
                "Le nouveau propriétaire doit d'abord synchroniser un appareil afin d'enrôler sa clé."
            )
        target_public_key = target_key["public_key"]
        actor_device_uuid = device_uuid or "local-default"
        identity = DeviceKeyStore().get_or_create(actor_user_id, actor_device_uuid)
        if action == "TRANSFERRED" and program.owner_public_key != identity.public_key:
            raise PermissionDeniedError("La clé de cet appareil n'est pas la clé propriétaire du programme.")

        actor = UserRepository().get_by_id(actor_user_id)
        target = UserRepository().get_by_id(new_owner_id)
        previous_owner_uuid = program.owner_uuid
        previous_public_key = program.owner_public_key
        program.owner_id = new_owner_id
        program.owner_uuid = target.uuid
        program.owner_public_key = target_public_key
        program.ownership_generation += 1
        program.version += 1
        ProgramSignatureService.sign_program_transition(program, identity)
        transition_payload = ProgramSignatureService.transfer_payload(
            program.uuid,
            previous_owner_uuid,
            target.uuid,
            previous_public_key,
            target_public_key,
            target_key["device_uuid"],
            program.ownership_generation,
            program.version,
            actor.uuid,
            action,
            reason,
        )
        transition_record = {
            "previous_owner_uuid": previous_owner_uuid,
            "new_owner_uuid": target.uuid,
            "previous_public_key": previous_public_key,
            "new_public_key": target_public_key,
            "new_owner_device_uuid": target_key["device_uuid"],
            "transition_payload": transition_payload,
            "transition_signature": identity.sign(transition_payload),
            "transition_public_key": identity.public_key,
            "reason": reason,
        }
        if action == "RECOVERED":
            return self.program_repo.recover_ownership(
                program, actor_user_id, transition_record
            )
        return self.program_repo.transfer_ownership(
            program, actor_user_id, transition_record
        )

    def get_upcoming_programs(self, choir_id):
        return self.program_repo.get_upcoming(choir_id)

    def get_archived_programs(self, choir_id):
        return self.program_repo.get_archived(choir_id)

    def auto_archive_expired_programs(self, choir_id):
        return self.program_repo.get_archived(choir_id)

    def get_program(self, program_id):
        program = self.program_repo.get_by_id(program_id)
        return None if program and program.is_deleted else program
