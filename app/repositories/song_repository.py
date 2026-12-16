import json
from app.database.connection import DatabaseConnection
from app.models.song import Song
from app.models.song_block import SongBlock

class SongRepository:
    def __init__(self):
        self.db = DatabaseConnection()

    # --- CATEGORIES ---
    def create_category(self, uuid, choir_id, name, created_by=None):
        query = """
        INSERT INTO categories (uuid, choir_id, name, created_by, created_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        """
        cursor = self.db.execute_query(query, (uuid, choir_id, name, created_by))
        return cursor.lastrowid

    def get_category_by_id(self, cat_id):
        query = "SELECT * FROM categories WHERE id = ?"
        return self.db.fetch_one(query, (cat_id,))

    def get_category_by_uuid(self, category_uuid):
        query = "SELECT * FROM categories WHERE uuid = ?"
        row = self.db.fetch_one(query, (category_uuid,))
        if row:
            return dict(row)
        return None

    def apply_synced_category(self, category_uuid, choir_id, name, created_by=None):
        existing = self.get_category_by_uuid(category_uuid)
        if existing and existing["choir_id"] != choir_id:
            raise ValueError("La catégorie reçue n'appartient pas à cette chorale.")
        same_name = self.get_category_by_name(choir_id, name)
        if existing and same_name and existing["id"] != same_name["id"]:
            def merge_category(cursor):
                cursor.execute(
                    "UPDATE songs SET category_id = ? WHERE category_id = ?",
                    (same_name["id"], existing["id"])
                )
                cursor.execute("DELETE FROM categories WHERE id = ?", (existing["id"],))

            self.db.execute_transaction([merge_category])
            return same_name["id"], True
        if existing:
            if existing["name"] != name:
                self.db.execute_query(
                    "UPDATE categories SET name = ? WHERE id = ?",
                    (name, existing["id"])
                )
                return existing["id"], True
            return existing["id"], False
        if same_name:
            return same_name["id"], False
        category_id = self.create_category(category_uuid, choir_id, name, created_by)
        return category_id, True

    def get_category_by_name(self, choir_id, name):
        query = "SELECT * FROM categories WHERE choir_id = ? AND name = ?"
        row = self.db.fetch_one(query, (choir_id, name))
        if row:
            return dict(row)
        return None

    def get_categories_by_choir(self, choir_id):
        query = "SELECT * FROM categories WHERE choir_id = ? ORDER BY name"
        return self.db.fetch_all(query, (choir_id,))

    def get_visible_categories_by_choir(self, choir_id):
        query = """
        SELECT c.*
        FROM categories c
        WHERE c.choir_id = ?
          AND (
              NOT EXISTS (
                  SELECT 1 FROM songs s
                  WHERE s.category_id = c.id AND s.is_deleted = 1
              )
              OR EXISTS (
                  SELECT 1 FROM songs s
                  WHERE s.category_id = c.id AND s.is_deleted = 0
              )
          )
        ORDER BY c.name
        """
        return self.db.fetch_all(query, (choir_id,))

    def delete_category(self, cat_id):
        query = "DELETE FROM categories WHERE id = ?"
        self.db.execute_query(query, (cat_id,))

    def count_songs_in_category(self, cat_id):
        query = "SELECT COUNT(*) as count FROM songs WHERE category_id = ?"
        row = self.db.fetch_one(query, (cat_id,))
        return row['count'] if row else 0

    def count_active_songs_in_category(self, cat_id):
        query = """
        SELECT COUNT(*) as count
        FROM songs
        WHERE category_id = ? AND is_deleted = 0
        """
        row = self.db.fetch_one(query, (cat_id,))
        return row['count'] if row else 0

    # --- SONGS & BLOCKS ---
    def get_max_song_number(self, choir_id):
        # Finds max song number. 
        # Note: we need to also check recycle bin to never reuse deleted numbers,
        # but check_number_exists is the actual business constraint.
        query = "SELECT MAX(number) as max_num FROM songs WHERE choir_id = ?"
        row = self.db.fetch_one(query, (choir_id,))
        return row['max_num'] if row and row['max_num'] is not None else 0

    def check_number_exists(self, choir_id, number):
        # Checks if number is already in use (active or deleted).
        query = "SELECT id FROM songs WHERE choir_id = ? AND number = ?"
        return self.db.fetch_one(query, (choir_id, number)) is not None

    def create_song(self, song):
        def transaction(cursor):
            # 1. Insert song record
            query_song = """
            INSERT INTO songs (uuid, choir_id, number, title, category_id, created_by, updated_by, version, is_deleted, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, datetime('now'), datetime('now'))
            """
            cursor.execute(query_song, (song.uuid, song.choir_id, song.number, song.title, song.category_id, song.created_by, song.created_by))
            song.id = cursor.lastrowid
            
            # 2. Insert blocks
            query_block = """
            INSERT INTO song_blocks (uuid, song_id, order_number, type, content, version, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, 1, ?, datetime('now'))
            """
            for block in song.blocks:
                block.song_id = song.id
                cursor.execute(query_block, (block.uuid, block.song_id, block.order_number, block.type, block.content, song.created_by))
                block.id = cursor.lastrowid
                
            # 3. Create initial history record
            self._save_to_history(cursor, song)
            return song

        return self.db.execute_transaction([transaction])[0]

    def get_by_id(self, song_id):
        query = "SELECT * FROM songs WHERE id = ?"
        song_row = self.db.fetch_one(query, (song_id,))
        if not song_row:
            return None
        return self._build_song_object(song_row)

    def get_by_uuid(self, uuid):
        query = "SELECT * FROM songs WHERE uuid = ?"
        song_row = self.db.fetch_one(query, (uuid,))
        if not song_row:
            return None
        return self._build_song_object(song_row)

    def get_by_number(self, choir_id, number):
        query = "SELECT * FROM songs WHERE choir_id = ? AND number = ? AND is_deleted = 0"
        song_row = self.db.fetch_one(query, (choir_id, number))
        if not song_row:
            return None
        return self._build_song_object(song_row)

    def search_songs(self, choir_id, query_str="", category_id=None, include_deleted=False):
        """
        Returns songs for a choir, optionally filtered by a search term
        (title contains, or exact number match) and/or category.
        Used by the home screen search and by the sync manifest builder.
        """
        query = "SELECT * FROM songs WHERE choir_id = ?"
        params = [choir_id]

        if not include_deleted:
            query += " AND is_deleted = 0"

        if query_str:
            query_str = query_str.strip()
            # Number search is exact; title search is a substring match.
            query += " AND (title LIKE ? OR number = ?)"
            params.extend(["%" + query_str + "%", query_str])

        if category_id is not None:
            query += " AND category_id = ?"
            params.append(category_id)

        query += " ORDER BY number ASC"
        rows = self.db.fetch_all(query, tuple(params))
        return [self._build_song_object(row) for row in rows]

    def get_all_by_choir(self, choir_id, include_deleted=False):
        """Returns every song of a choir (active by default)."""
        return self.search_songs(choir_id, include_deleted=include_deleted)

    def list_song_summaries(self, choir_id, user_id=None):
        """
        Loads active songs for a choir in one SQL query without loading
        song_blocks, joining category name and per-user favorite status.
        """
        query = """
        SELECT
            s.id, s.uuid, s.choir_id, s.number, s.title, s.category_id,
            s.created_by, s.updated_by, s.version, s.is_deleted,
            s.created_at, s.updated_at,
            COALESCE(c.name, '') AS category_name,
            CASE WHEN f.id IS NOT NULL THEN 1 ELSE 0 END AS is_favorite
        FROM songs s
        LEFT JOIN categories c ON c.id = s.category_id
        LEFT JOIN favorites f ON f.song_id = s.id AND f.user_id = ?
        WHERE s.choir_id = ? AND s.is_deleted = 0
        ORDER BY s.number ASC
        """
        rows = self.db.fetch_all(query, (user_id, choir_id))
        summaries = []
        for row in rows:
            song = Song(
                id=row["id"],
                uuid=row["uuid"],
                choir_id=row["choir_id"],
                number=row["number"],
                title=row["title"],
                category_id=row["category_id"],
                created_by=row["created_by"],
                updated_by=row["updated_by"],
                version=row["version"],
                is_deleted=row["is_deleted"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                blocks=[],
            )
            song.category_name = row["category_name"]
            song.is_favorite = bool(row["is_favorite"])
            summaries.append(song)
        return summaries

    def update_song(self, song, modifier_user_id):
        def transaction(cursor):
            # 1. Update song details & increment version
            new_version = song.version + 1
            query_song = """
            UPDATE songs
            SET title = ?, category_id = ?, updated_by = ?, version = ?, updated_at = datetime('now')
            WHERE id = ?
            """
            cursor.execute(query_song, (song.title, song.category_id, modifier_user_id, new_version, song.id))
            song.version = new_version
            song.updated_by = modifier_user_id
            
            # 2. Re-arrange/update blocks: 
            # The easiest P2P friendly way is to delete old blocks and insert new ones
            # while respecting versioning for changed blocks. Let's delete existing blocks first.
            cursor.execute("DELETE FROM song_blocks WHERE song_id = ?", (song.id,))
            
            query_block = """
            INSERT INTO song_blocks (uuid, song_id, order_number, type, content, version, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """
            for block in song.blocks:
                block.song_id = song.id
                cursor.execute(query_block, (block.uuid, block.song_id, block.order_number, block.type, block.content, block.version, modifier_user_id))
                block.id = cursor.lastrowid

            # 3. Save to history
            self._save_to_history(cursor, song)
            return song

        return self.db.execute_transaction([transaction])[0]

    def apply_synced_song(self, song, modifier_user_id):
        """Persist a merged peer copy without inventing a new content version."""
        existing = self.get_by_uuid(song.uuid)
        if existing is None:
            def insert(cursor):
                cursor.execute("""
                    INSERT INTO songs (
                        uuid, choir_id, number, title, category_id, created_by,
                        updated_by, version, is_deleted, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'))
                """, (
                    song.uuid, song.choir_id, song.number, song.title,
                    song.category_id, song.created_by, modifier_user_id,
                    song.version, int(bool(song.is_deleted))
                ))
                song.id = cursor.lastrowid
                self._replace_synced_blocks(cursor, song, modifier_user_id)
                song.updated_by = modifier_user_id
                self._save_to_history(cursor, song)
                self._sync_recycle_bin(cursor, song, modifier_user_id)
                return song

            return self.db.execute_transaction([insert])[0], True

        old_blocks = {
            block.uuid: (block.order_number, block.type, block.content, block.version)
            for block in existing.blocks
        }
        new_blocks = {
            block.uuid: (block.order_number, block.type, block.content, block.version)
            for block in song.blocks
        }
        changed = (
            existing.title != song.title
            or existing.category_id != song.category_id
            or existing.is_deleted != int(bool(song.is_deleted))
            or existing.version != song.version
            or old_blocks != new_blocks
        )
        if not changed:
            song.id = existing.id
            return existing, False

        def update(cursor):
            cursor.execute("""
                UPDATE songs
                SET title = ?, category_id = ?, updated_by = ?, version = ?,
                    is_deleted = ?, updated_at = datetime('now')
                WHERE id = ?
            """, (
                song.title, song.category_id, modifier_user_id, song.version,
                int(bool(song.is_deleted)), existing.id
            ))
            song.id = existing.id
            song.created_by = existing.created_by
            song.updated_by = modifier_user_id
            self._replace_synced_blocks(cursor, song, modifier_user_id)
            self._save_to_history(cursor, song)
            self._sync_recycle_bin(cursor, song, modifier_user_id)
            return song

        return self.db.execute_transaction([update])[0], True

    @staticmethod
    def _replace_synced_blocks(cursor, song, modifier_user_id):
        cursor.execute("DELETE FROM song_blocks WHERE song_id = ?", (song.id,))
        for block in song.blocks:
            cursor.execute("""
                INSERT INTO song_blocks (
                    uuid, song_id, order_number, type, content, version, updated_by, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """, (
                block.uuid, song.id, block.order_number, block.type,
                block.content, block.version, modifier_user_id
            ))
            block.id = cursor.lastrowid
            block.song_id = song.id
            block.updated_by = modifier_user_id

    @staticmethod
    def _sync_recycle_bin(cursor, song, modifier_user_id):
        if song.is_deleted:
            cursor.execute("""
                INSERT INTO recycle_bin (object_type, object_uuid, deleted_by, deleted_at)
                SELECT 'SONG', ?, ?, datetime('now')
                WHERE NOT EXISTS (
                    SELECT 1 FROM recycle_bin WHERE object_type = 'SONG' AND object_uuid = ?
                )
            """, (song.uuid, modifier_user_id, song.uuid))
        else:
            cursor.execute(
                "DELETE FROM recycle_bin WHERE object_type = 'SONG' AND object_uuid = ?",
                (song.uuid,)
            )

    def logical_delete(self, song_id, deleted_by_user_id):
        song = self.get_by_id(song_id)
        if not song or song.is_deleted:
            return
            
        def transaction(cursor):
            cursor.execute("""
                UPDATE songs
                SET is_deleted = 1, version = version + 1, updated_by = ?,
                    updated_at = datetime('now')
                WHERE id = ?
            """, (deleted_by_user_id, song_id))
            song.is_deleted = 1
            song.version += 1
            song.updated_by = deleted_by_user_id
            self._save_to_history(cursor, song)
            
            # 2. Add to recycle bin
            query_recycle = """
            INSERT INTO recycle_bin (object_type, object_uuid, deleted_by, deleted_at)
            VALUES ('SONG', ?, ?, datetime('now'))
            """
            cursor.execute(query_recycle, (song.uuid, deleted_by_user_id))
            
            # 3. Add to activity log
            query_log = """
            INSERT INTO activity_logs (choir_id, user_id, action, object_type, object_uuid, created_at)
            VALUES (?, ?, 'DELETE', 'SONG', ?, datetime('now'))
            """
            cursor.execute(query_log, (song.choir_id, deleted_by_user_id, song.uuid))
            
        self.db.execute_transaction([transaction])

    def restore_song(self, song_uuid, restored_by_user_id=None):
        song = self.get_by_uuid(song_uuid)
        if not song or not song.is_deleted:
            return
            
        def transaction(cursor):
            cursor.execute("""
                UPDATE songs
                SET is_deleted = 0, version = version + 1, updated_by = ?,
                    updated_at = datetime('now')
                WHERE uuid = ?
            """, (restored_by_user_id, song_uuid))
            cursor.execute("DELETE FROM recycle_bin WHERE object_type = 'SONG' AND object_uuid = ?", (song_uuid,))
            song.is_deleted = 0
            song.version += 1
            song.updated_by = restored_by_user_id
            self._save_to_history(cursor, song)
            
        self.db.execute_transaction([transaction])

    def permanent_delete(self, song_uuid):
        song = self.get_by_uuid(song_uuid)
        if not song:
            return
            
        def transaction(cursor):
            # SQLite ON DELETE CASCADE handles song_blocks deletion
            cursor.execute("DELETE FROM songs WHERE uuid = ?", (song_uuid,))
            cursor.execute("DELETE FROM recycle_bin WHERE object_type = 'SONG' AND object_uuid = ?", (song_uuid,))
            cursor.execute("DELETE FROM song_history WHERE song_uuid = ?", (song_uuid,))
            
        self.db.execute_transaction([transaction])

    def get_recycle_bin(self, choir_id):
        query = """
        SELECT s.*, rb.deleted_at, u.name as deleted_by_name
        FROM songs s
        JOIN recycle_bin rb ON s.uuid = rb.object_uuid
        LEFT JOIN users u ON rb.deleted_by = u.id
        WHERE s.choir_id = ? AND s.is_deleted = 1 AND rb.object_type = 'SONG'
        ORDER BY rb.deleted_at DESC
        """
        rows = self.db.fetch_all(query, (choir_id,))
        result = []
        for row in rows:
            song = self._build_song_object(row)
            result.append({
                "song": song,
                "deleted_at": row["deleted_at"],
                "deleted_by_name": row["deleted_by_name"]
            })
        return result

    def get_activity_logs(self, choir_id, limit=50):
        query = """
        SELECT al.*, u.name as user_name
        FROM activity_logs al
        LEFT JOIN users u ON al.user_id = u.id
        WHERE al.choir_id = ?
        ORDER BY al.created_at DESC
        LIMIT ?
        """
        return self.db.fetch_all(query, (choir_id, limit))

    def get_sync_history(self, choir_id, limit=50):
        query = """
        SELECT sh.*, c.name as choir_name
        FROM sync_history sh
        JOIN choirs c ON c.uuid = sh.choir_uuid
        WHERE c.id = ?
        ORDER BY sh.finished_at DESC
        LIMIT ?
        """
        return self.db.fetch_all(query, (choir_id, limit))

    # --- FAVORITES ---
    def add_favorite(self, user_id, song_id):
        query = "INSERT OR IGNORE INTO favorites (user_id, song_id, created_at) VALUES (?, ?, datetime('now'))"
        self.db.execute_query(query, (user_id, song_id))

    def remove_favorite(self, user_id, song_id):
        query = "DELETE FROM favorites WHERE user_id = ? AND song_id = ?"
        self.db.execute_query(query, (user_id, song_id))

    def is_favorite(self, user_id, song_id):
        query = "SELECT id FROM favorites WHERE user_id = ? AND song_id = ?"
        return self.db.fetch_one(query, (user_id, song_id)) is not None

    def get_favorites(self, user_id, choir_id):
        query = """
        SELECT s.*
        FROM songs s
        JOIN favorites f ON s.id = f.song_id
        WHERE f.user_id = ? AND s.choir_id = ? AND s.is_deleted = 0
        ORDER BY s.number ASC
        """
        rows = self.db.fetch_all(query, (user_id, choir_id))
        return [self._build_song_object(row) for row in rows]

    # --- HISTORY ---
    def get_history(self, song_uuid):
        query = "SELECT * FROM song_history WHERE song_uuid = ? ORDER BY version DESC"
        return self.db.fetch_all(query, (song_uuid,))

    def get_history_version(self, song_uuid, version):
        query = "SELECT * FROM song_history WHERE song_uuid = ? AND version = ?"
        return self.db.fetch_one(query, (song_uuid, version))

    # --- INTERNAL HELPERS ---
    def _build_song_object(self, row):
        # Fetch blocks for this song
        blocks_query = "SELECT * FROM song_blocks WHERE song_id = ? ORDER BY order_number"
        block_rows = self.db.fetch_all(blocks_query, (row['id'],))
        blocks = [SongBlock(id=br['id'], uuid=br['uuid'], song_id=br['song_id'], order_number=br['order_number'],
                            type=br['type'], content=br['content'], version=br['version'],
                            updated_by=br['updated_by'], updated_at=br['updated_at']) for br in block_rows]
        
        return Song(id=row['id'], uuid=row['uuid'], choir_id=row['choir_id'], number=row['number'],
                    title=row['title'], category_id=row['category_id'], created_by=row['created_by'],
                    updated_by=row['updated_by'], version=row['version'], is_deleted=row['is_deleted'],
                    created_at=row['created_at'], updated_at=row['updated_at'], blocks=blocks)

    def _save_to_history(self, cursor, song):
        # Serialise the song state to JSON
        song_data = {
            "uuid": song.uuid,
            "choir_id": song.choir_id,
            "number": song.number,
            "title": song.title,
            "category_id": song.category_id,
            "is_deleted": song.is_deleted,
            "blocks": [{
                "uuid": b.uuid,
                "order_number": b.order_number,
                "type": b.type,
                "content": b.content,
                "version": b.version
            } for b in song.blocks]
        }
        
        query = """
        INSERT INTO song_history (song_uuid, version, data, modified_by, modified_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        """
        cursor.execute(query, (song.uuid, song.version, json.dumps(song_data), song.updated_by))
