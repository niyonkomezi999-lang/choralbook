import json
import uuid
from datetime import datetime, timedelta
from app.repositories.song_repository import SongRepository
from app.repositories.choir_repository import ChoirRepository
from app.models.song import Song
from app.models.song_block import SongBlock
from app.core.exceptions import (
    PermissionDeniedError, EmptySongContentError, DuplicateSongNumberError,
    SongNotFoundError, CategoryInUseError, CategoryNotFoundError
)
from app.core.constants import ROLE_ADMIN, ROLE_CHOIR_MASTER, ALL_BLOCKS

class SongService:
    def __init__(self):
        self.song_repo = SongRepository()
        self.choir_repo = ChoirRepository()

    def _verify_write_permission(self, choir_id, user_id):
        role = self.choir_repo.get_member_role(choir_id, user_id)
        if role not in [ROLE_ADMIN, ROLE_CHOIR_MASTER]:
            raise PermissionDeniedError("You must be a Choir Master or Administrator to modify songs.")

    # --- CATEGORIES ---
    def create_category(self, choir_id, name, created_by):
        self._verify_write_permission(choir_id, created_by)
        if not name or not name.strip():
            raise ValueError("Category name cannot be empty.")
            
        existing = self.song_repo.get_category_by_name(choir_id, name)
        if existing:
            return existing['id']
            
        cat_uuid = str(uuid.uuid4())
        return self.song_repo.create_category(cat_uuid, choir_id, name.strip(), created_by)

    def delete_category(self, choir_id, category_id, actor_user_id):
        self._verify_write_permission(choir_id, actor_user_id)
        
        # Check if category is used
        song_count = self.song_repo.count_songs_in_category(category_id)
        if song_count > 0:
            raise CategoryInUseError("This category contains songs. Please move or delete the songs first.")
            
        self.song_repo.delete_category(category_id)

    def list_categories(self, choir_id):
        return self.song_repo.get_categories_by_choir(choir_id)

    def _cleanup_empty_category(self, category_id):
        """
        Supprime immédiatement une catégorie si elle ne contient plus aucun
        chant actif. Utilisée après une modification (changement de catégorie)
        ou une suppression de chant afin qu'aucune catégorie "vide" ne subsiste.
        """
        if not category_id:
            return
        try:
            count = self.song_repo.count_songs_in_category(category_id)
            if count == 0:
                self.song_repo.delete_category(category_id)
        except Exception:
            # Ne jamais bloquer l'opération principale si le nettoyage échoue.
            pass

    # --- SONGS ---
    def create_song(self, choir_id, title, blocks_data, category_id=None, created_by=None):
        """
        blocks_data is a list of dicts: [{'type': 'VERSE'/'CHORUS'..., 'content': '...'}]
        """
        self._verify_write_permission(choir_id, created_by)
        
        if not title or not title.strip():
            raise EmptySongContentError("Song title cannot be empty.")
        if not blocks_data:
            raise EmptySongContentError("Song must contain at least one lyrics block.")
            
        # Determine number
        max_num = self.song_repo.get_max_song_number(choir_id)
        next_num = max_num + 1
        
        # Verify duplicate just in case
        if self.song_repo.check_number_exists(choir_id, next_num):
            raise DuplicateSongNumberError(f"Song number {next_num} is already in use.")

        # Create blocks (strictement 'couplet' ou 'refrain')
        blocks = []
        for i, data in enumerate(blocks_data):
            raw_type = str(data.get('type', '')).strip().lower()
            if raw_type == 'couplet':
                b_type = 'couplet'
            elif raw_type == 'refrain':
                b_type = 'refrain'
            else:
                raise ValueError(f"Type de bloc non autorisé : '{data.get('type')}'. Seuls 'couplet' et 'refrain' sont acceptés.")
                
            block = SongBlock(
                uuid=str(uuid.uuid4()),
                song_id=None, # Filled by repo
                order_number=i + 1,
                type=b_type,
                content=data.get('content', '').strip(),
                version=1,
                updated_by=created_by
            )
            blocks.append(block)

        song_uuid = str(uuid.uuid4())
        song = Song(
            uuid=song_uuid,
            choir_id=choir_id,
            number=next_num,
            title=title.strip(),
            category_id=category_id,
            created_by=created_by,
            updated_by=created_by,
            version=1,
            is_deleted=0,
            blocks=blocks
        )
        
        return self.song_repo.create_song(song)

    def update_song(self, song_id, title, blocks_data, category_id=None, actor_user_id=None):
        """
        blocks_data is a list of dicts: [{'uuid': '...', 'type': '...', 'content': '...'}]
        If uuid is not present, it's considered a new block.
        """
        existing_song = self.song_repo.get_by_id(song_id)
        if not existing_song:
            raise SongNotFoundError(f"Song with ID {song_id} not found.")
            
        self._verify_write_permission(existing_song.choir_id, actor_user_id)
        
        if not title or not title.strip():
            raise EmptySongContentError("Song title cannot be empty.")
        if not blocks_data:
            raise EmptySongContentError("Song must contain at least one lyrics block.")

        # Create mapping of existing blocks for comparison
        existing_blocks_map = {b.uuid: b for b in existing_song.blocks}
        
        updated_blocks = []
        for i, data in enumerate(blocks_data):
            b_uuid = data.get('uuid')
            raw_type = str(data.get('type', '')).strip().lower()
            if raw_type == 'couplet':
                b_type = 'couplet'
            elif raw_type == 'refrain':
                b_type = 'refrain'
            else:
                raise ValueError(f"Type de bloc non autorisé : '{data.get('type')}'. Seuls 'couplet' et 'refrain' sont acceptés.")

            b_content = data.get('content', '').strip()

            if b_uuid and b_uuid in existing_blocks_map:
                existing_block = existing_blocks_map[b_uuid]
                # If content or type has changed, increment version
                if existing_block.content != b_content or existing_block.type != b_type:
                    block_version = existing_block.version + 1
                else:
                    block_version = existing_block.version
                
                block = SongBlock(
                    id=existing_block.id,
                    uuid=b_uuid,
                    song_id=song_id,
                    order_number=i + 1,
                    type=b_type,
                    content=b_content,
                    version=block_version,
                    updated_by=actor_user_id
                )
            else:
                # New block
                block = SongBlock(
                    uuid=str(uuid.uuid4()),
                    song_id=song_id,
                    order_number=i + 1,
                    type=b_type,
                    content=b_content,
                    version=1,
                    updated_by=actor_user_id
                )
            updated_blocks.append(block)

        # Si le chant change de catégorie, l'ancienne catégorie peut devenir
        # vide : on la supprime automatiquement.
        old_category_id = existing_song.category_id

        existing_song.title = title.strip()
        existing_song.category_id = category_id
        existing_song.blocks = updated_blocks
        
        result = self.song_repo.update_song(existing_song, actor_user_id)

        if old_category_id and old_category_id != category_id:
            self._cleanup_empty_category(old_category_id)
        return result

    def logical_delete_song(self, song_id, actor_user_id):
        existing_song = self.song_repo.get_by_id(song_id)
        if not existing_song:
            raise SongNotFoundError(f"Song with ID {song_id} not found.")
            
        self._verify_write_permission(existing_song.choir_id, actor_user_id)
        old_category_id = existing_song.category_id
        self.song_repo.logical_delete(song_id, actor_user_id)
        # Après la suppression du chant, sa catégorie peut devenir vide :
        # on la supprime automatiquement.
        self._cleanup_empty_category(old_category_id)

    def restore_song(self, song_uuid, actor_user_id):
        existing_song = self.song_repo.get_by_uuid(song_uuid)
        if not existing_song:
            raise SongNotFoundError(f"Song with UUID {song_uuid} not found.")
            
        self._verify_write_permission(existing_song.choir_id, actor_user_id)
        self.song_repo.restore_song(song_uuid, actor_user_id)

    def purge_recycle_bin(self, choir_id, actor_user_id, days_old=30):
        # Verify actor is ADMIN (since permanent purge is admin-only)
        role = self.choir_repo.get_member_role(choir_id, actor_user_id)
        if role != ROLE_ADMIN:
            raise PermissionDeniedError("Only Administrators can permanently empty the recycle bin.")
            
        recycle_songs = self.song_repo.get_recycle_bin(choir_id)
        cutoff_date = datetime.now() - timedelta(days=days_old)
        
        purged_count = 0
        for item in recycle_songs:
            deleted_at = datetime.strptime(item["deleted_at"], "%Y-%m-%d %H:%M:%S")
            if deleted_at < cutoff_date:
                self.song_repo.permanent_delete(item["song"].uuid)
                purged_count += 1
        return purged_count

    def empty_recycle_bin_completely(self, choir_id, actor_user_id):
        role = self.choir_repo.get_member_role(choir_id, actor_user_id)
        if role != ROLE_ADMIN:
            raise PermissionDeniedError("Only Administrators can permanently empty the recycle bin.")
            
        recycle_songs = self.song_repo.get_recycle_bin(choir_id)
        for item in recycle_songs:
            self.song_repo.permanent_delete(item["song"].uuid)
        return len(recycle_songs)

    def get_song(self, song_id):
        return self.song_repo.get_by_id(song_id)

    def get_song_by_uuid(self, uuid):
        return self.song_repo.get_by_uuid(uuid)

    def get_song_by_number(self, choir_id, number):
        return self.song_repo.get_by_number(choir_id, number)

    def get_songs_by_choir(self, choir_id):
        return self.song_repo.search_songs(choir_id)

    def search_songs(self, choir_id, query_str="", category_id=None):
        return self.song_repo.search_songs(choir_id, query_str, category_id)

    def get_recycle_bin_songs(self, choir_id):
        return self.song_repo.get_recycle_bin(choir_id)

    def permanently_delete_song(self, choir_id, song_uuid, actor_user_id):
        role = self.choir_repo.get_member_role(choir_id, actor_user_id)
        if role != ROLE_ADMIN:
            raise PermissionDeniedError("Only Administrators can permanently delete a song.")
        self.song_repo.permanent_delete(song_uuid)

    def get_activity_logs(self, choir_id, limit=50):
        return self.song_repo.get_activity_logs(choir_id, limit)

    def get_sync_history(self, choir_id, limit=50):
        return self.song_repo.get_sync_history(choir_id, limit)

    # --- FAVORITES ---
    def add_favorite(self, user_id, song_id):
        self.song_repo.add_favorite(user_id, song_id)

    def remove_favorite(self, user_id, song_id):
        self.song_repo.remove_favorite(user_id, song_id)

    def is_favorite(self, user_id, song_id):
        return self.song_repo.is_favorite(user_id, song_id)

    def get_favorites(self, user_id, choir_id):
        return self.song_repo.get_favorites(user_id, choir_id)

    # --- HISTORY ---
    def get_song_history(self, song_uuid):
        return self.song_repo.get_history(song_uuid)

    def restore_version(self, song_uuid, version, actor_user_id):
        song = self.song_repo.get_by_uuid(song_uuid)
        if not song:
            raise SongNotFoundError(f"Song with UUID {song_uuid} not found.")
        self._verify_write_permission(song.choir_id, actor_user_id)
        
        history_record = self.song_repo.get_history_version(song_uuid, version)
        if not history_record:
            raise ValueError(f"History version {version} not found for song {song_uuid}.")
            
        data = json.loads(history_record["data"])
        
        # Build updated blocks array
        blocks_data = []
        for b in data.get("blocks", []):
            blocks_data.append({
                "uuid": b["uuid"],
                "type": b["type"],
                "content": b["content"]
            })
            
        return self.update_song(song.id, data["title"], blocks_data, data["category_id"], actor_user_id)
