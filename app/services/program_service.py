import uuid
from datetime import datetime
from app.repositories.program_repository import ProgramRepository
from app.repositories.choir_repository import ChoirRepository
from app.repositories.song_repository import SongRepository
from app.models.program import Program
from app.core.exceptions import PermissionDeniedError, ProgramNotFoundError, SongNotFoundError
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER, STATUS_PRIVATE, STATUS_ARCHIVED

class ProgramService:
    def __init__(self):
        self.program_repo = ProgramRepository()
        self.choir_repo = ChoirRepository()
        self.song_repo = SongRepository()

    def _verify_write_permission(self, choir_id, user_id):
        role = self.choir_repo.get_member_role(choir_id, user_id)
        if role not in [ROLE_ADMIN, ROLE_CHOIR_MASTER]:
            raise PermissionDeniedError("You must be a Choir Master or Administrator to manage programs.")

    def create_program(self, choir_id, title, event_date, songs_data, description=None, created_by=None, status=STATUS_PRIVATE):
        """
        songs_data is a list of dicts/tuples: [{'song_id': 12, 'position': 1, 'function': 'Entrée'}]
        """
        self._verify_write_permission(choir_id, created_by)
        
        if not title or not title.strip():
            raise ValueError("Program title cannot be empty.")
        if not event_date:
            raise ValueError("Program event date is required.")
        if not songs_data:
            raise ValueError("Program must contain at least one song.")

        # Event date format validation (expects YYYY-MM-DD)
        try:
            datetime.strptime(event_date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Event date must be in YYYY-MM-DD format.")

        # Build list of songs with their mapping details
        mapped_songs = []
        for item in songs_data:
            song_id = item.get('song_id')
            pos = item.get('position')
            func = item.get('function', '')
            
            song = self.song_repo.get_by_id(song_id)
            if not song or song.is_deleted:
                raise SongNotFoundError(f"Song with ID {song_id} not found or is deleted.")
                
            mapped_songs.append((song, pos, func))

        # Set automatic expiration date (e.g. 1 day after event date)
        event_dt = datetime.strptime(event_date, "%Y-%m-%d")
        exp_date = (event_dt + timedelta_dummy(days=1)).strftime("%Y-%m-%d")

        prog_uuid = str(uuid.uuid4())
        program = Program(
            uuid=prog_uuid,
            choir_id=choir_id,
            title=title.strip(),
            description=description,
            event_date=event_date,
            expiration_date=exp_date,
            status=status,
            created_by=created_by,
            songs=mapped_songs
        )
        
        return self.program_repo.create(program)

    def update_program(self, program_id, title, event_date, songs_data, status, description=None, actor_user_id=None):
        existing = self.program_repo.get_by_id(program_id)
        if not existing:
            raise ProgramNotFoundError(f"Program with ID {program_id} not found.")
            
        self._verify_write_permission(existing.choir_id, actor_user_id)
        
        if not title or not title.strip():
            raise ValueError("Program title cannot be empty.")
        if not event_date:
            raise ValueError("Program event date is required.")
        if not songs_data:
            raise ValueError("Program must contain at least one song.")

        try:
            datetime.strptime(event_date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Event date must be in YYYY-MM-DD format.")

        mapped_songs = []
        for item in songs_data:
            song_id = item.get('song_id')
            pos = item.get('position')
            func = item.get('function', '')
            
            song = self.song_repo.get_by_id(song_id)
            if not song or song.is_deleted:
                raise SongNotFoundError(f"Song with ID {song_id} not found.")
            mapped_songs.append((song, pos, func))

        event_dt = datetime.strptime(event_date, "%Y-%m-%d")
        exp_date = (event_dt + timedelta_dummy(days=1)).strftime("%Y-%m-%d")

        existing.title = title.strip()
        existing.description = description
        existing.event_date = event_date
        existing.expiration_date = exp_date
        existing.status = status
        existing.songs = mapped_songs
        
        return self.program_repo.update(existing)

    def delete_program(self, program_id, actor_user_id):
        existing = self.program_repo.get_by_id(program_id)
        if not existing:
            raise ProgramNotFoundError(f"Program with ID {program_id} not found.")
            
        self._verify_write_permission(existing.choir_id, actor_user_id)
        self.program_repo.delete(program_id)

    def get_upcoming_programs(self, choir_id):
        # Auto-archive expired programs first
        self.auto_archive_expired_programs(choir_id)
        return self.program_repo.get_upcoming(choir_id)

    def get_archived_programs(self, choir_id):
        return self.program_repo.get_archived(choir_id)

    def auto_archive_expired_programs(self, choir_id):
        """
        Scans programs and changes their status to ARCHIVED if their event date is in the past.
        """
        all_programs = self.program_repo.get_by_choir(choir_id)
        today_str = datetime.now().strftime("%Y-%m-%d")
        
        for prog in all_programs:
            if prog.status != STATUS_ARCHIVED and prog.event_date < today_str:
                self.program_repo.archive_program(prog.id)

    def get_program(self, program_id):
        return self.program_repo.get_by_id(program_id)


def timedelta_dummy(days):
    # Standard timedelta wrapper
    from datetime import timedelta
    return timedelta(days=days)
