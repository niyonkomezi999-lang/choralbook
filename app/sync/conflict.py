import json
from app.database.connection import DatabaseConnection

class ConflictManager:
    def __init__(self):
        self.db = DatabaseConnection()

    def add_conflict(
        self, object_uuid, obj_type, version_a_dict, version_b_dict,
        author_a=None, author_b=None
    ):
        """
        Saves a pending conflict to the database
        """
        version_a = json.dumps(version_a_dict, sort_keys=True)
        version_b = json.dumps(version_b_dict, sort_keys=True)
        from app.core.exceptions import SyncConflictError
        # Raise SyncConflictError if both versions are identical (no real conflict)
        if version_a == version_b:
            raise SyncConflictError(f"Aucun conflit détecté : les versions sont identiques pour {object_uuid}.")
        self.db.execute_query("""
            INSERT INTO conflicts (
                object_uuid, type, version_a, version_b, status,
                author_a, author_b, created_at
            )
            SELECT ?, ?, ?, ?, 'PENDING', ?, ?, datetime('now')
            WHERE NOT EXISTS (
                SELECT 1 FROM conflicts
                WHERE object_uuid = ? AND type = ? AND status = 'PENDING'
                AND (
                    (version_a = ? AND version_b = ?)
                    OR (version_a = ? AND version_b = ?)
                )
            )
        """, (
            object_uuid, obj_type, version_a, version_b, author_a, author_b,
            object_uuid, obj_type, version_a, version_b, version_b, version_a
        ))

    def get_pending_conflicts(self):
        query = "SELECT * FROM conflicts WHERE status = 'PENDING'"
        rows = self.db.fetch_all(query)
        result = []
        for row in rows:
            result.append({
                "id": row["id"],
                "object_uuid": row["object_uuid"],
                "type": row["type"],
                "version_a": json.loads(row["version_a"]),
                "version_b": json.loads(row["version_b"]),
                "status": row["status"],
                "author_a": row["author_a"],
                "author_b": row["author_b"],
                "created_at": row["created_at"]
            })
        return result

    def resolve_block_conflict(self, conflict_id, chosen_block_data, actor_user_id):
        """
        Resolves a block conflict by updating the block in database with the chosen data.
        chosen_block_data should be a dict matching the block schema.
        """
        def transaction(cursor):
            # 1. Update the block
            query_block = """
            UPDATE song_blocks
            SET type = ?, content = ?, version = version + 1, updated_by = ?, updated_at = datetime('now')
            WHERE uuid = ?
            """
            cursor.execute(query_block, (
                chosen_block_data["type"], 
                chosen_block_data["content"], 
                actor_user_id, 
                chosen_block_data["uuid"]
            ))

            # 2. Mark conflict as solved
            cursor.execute(
                "UPDATE conflicts SET status = 'SOLVED', resolved_at = datetime('now') WHERE id = ?",
                (conflict_id,)
            )
            
            # 3. Retrieve the associated song and increment its version
            # First find song_id
            cursor.execute("SELECT song_id FROM song_blocks WHERE uuid = ?", (chosen_block_data["uuid"],))
            row = cursor.fetchone()
            if row:
                song_id = row["song_id"]
                cursor.execute("UPDATE songs SET version = version + 1, updated_at = datetime('now') WHERE id = ?", (song_id,))
                self._append_song_history(cursor, song_id, actor_user_id)

        self.db.execute_transaction([transaction])

    def resolve_song_conflict(self, conflict_id, chosen_meta, actor_user_id):
        """
        Resolves a song-level metadata conflict (title / category) by applying the
        chosen version's metadata to the song.
        chosen_meta is a dict: {"title": ..., "category_id": ...}
        """
        def transaction(cursor):
            cursor.execute("SELECT * FROM conflicts WHERE id = ?", (conflict_id,))
            row = cursor.fetchone()
            if not row or row["status"] == "SOLVED":
                return
            song_uuid = row["object_uuid"]
            cursor.execute(
                "UPDATE songs SET title = ?, category_id = ?, version = version + 1, updated_at = datetime('now') WHERE uuid = ?",
                (chosen_meta.get("title"), chosen_meta.get("category_id"), song_uuid))
            cursor.execute(
                "UPDATE conflicts SET status = 'SOLVED', resolved_at = datetime('now') WHERE id = ?",
                (conflict_id,)
            )
            cursor.execute("SELECT id FROM songs WHERE uuid = ?", (song_uuid,))
            sr = cursor.fetchone()
            if sr:
                self._append_song_history(cursor, sr["id"], actor_user_id)

        self.db.execute_transaction([transaction])

    def resolve_deletion_conflict(self, conflict_id, keep_active, actor_user_id):
        """
        Resolves a deletion conflict: keep the song active (restore) or keep it deleted
        (move to recycle bin).
        """
        def transaction(cursor):
            cursor.execute("SELECT * FROM conflicts WHERE id = ?", (conflict_id,))
            row = cursor.fetchone()
            if not row or row["status"] == "SOLVED":
                return
            song_uuid = row["object_uuid"]
            if keep_active:
                cursor.execute(
                    "UPDATE songs SET is_deleted = 0, version = version + 1, updated_at = datetime('now') WHERE uuid = ?",
                    (song_uuid,))
                cursor.execute("DELETE FROM recycle_bin WHERE object_type = 'SONG' AND object_uuid = ?", (song_uuid,))
            else:
                cursor.execute(
                    "UPDATE songs SET is_deleted = 1, version = version + 1, updated_at = datetime('now') WHERE uuid = ?",
                    (song_uuid,))
                cursor.execute(
                    "INSERT OR IGNORE INTO recycle_bin (object_type, object_uuid, deleted_by, deleted_at) VALUES ('SONG', ?, ?, datetime('now'))",
                    (song_uuid, actor_user_id))
            cursor.execute(
                "UPDATE conflicts SET status = 'SOLVED', resolved_at = datetime('now') WHERE id = ?",
                (conflict_id,)
            )
            cursor.execute("SELECT id FROM songs WHERE uuid = ?", (song_uuid,))
            sr = cursor.fetchone()
            if sr:
                self._append_song_history(cursor, sr["id"], actor_user_id)

        self.db.execute_transaction([transaction])

    def resolve_program_conflict(self, conflict_id, chosen_program, actor_user_id):
        def transaction(cursor):
            cursor.execute("SELECT * FROM conflicts WHERE id = ?", (conflict_id,))
            conflict = cursor.fetchone()
            if not conflict or conflict["status"] == "SOLVED":
                return
            cursor.execute(
                "SELECT id, choir_id FROM programs WHERE uuid = ?",
                (conflict["object_uuid"],)
            )
            program = cursor.fetchone()
            if not program:
                raise ValueError("Le programme associé au conflit n'existe plus.")

            mapped_songs = []
            for item in chosen_program.get("songs", []):
                cursor.execute(
                    "SELECT id FROM songs WHERE uuid = ? AND choir_id = ?",
                    (item["song_uuid"], program["choir_id"])
                )
                song = cursor.fetchone()
                if not song:
                    raise ValueError("Un chant du programme conflictuel est introuvable.")
                mapped_songs.append((
                    program["id"], song["id"], item["position"], item["function"]
                ))

            cursor.execute("""
                UPDATE programs
                SET title = ?, description = ?, event_date = ?, expiration_date = ?,
                    status = ?, updated_by = ?, version = version + 1,
                    updated_at = datetime('now')
                WHERE id = ?
            """, (
                chosen_program["title"], chosen_program.get("description"),
                chosen_program["event_date"], chosen_program.get("expiration_date"),
                chosen_program["status"], actor_user_id, program["id"]
            ))
            cursor.execute("DELETE FROM program_songs WHERE program_id = ?", (program["id"],))
            cursor.executemany("""
                INSERT INTO program_songs (program_id, song_id, position, function)
                VALUES (?, ?, ?, ?)
            """, mapped_songs)
            cursor.execute("""
                UPDATE conflicts SET status = 'SOLVED', resolved_at = datetime('now')
                WHERE id = ?
            """, (conflict_id,))

        self.db.execute_transaction([transaction])

    def _append_song_history(self, cursor, song_id, actor_user_id):
        """Reconstructs the song state and appends a history entry (version already bumped)."""
        cursor.execute("SELECT * FROM songs WHERE id = ?", (song_id,))
        song_row = cursor.fetchone()
        if not song_row:
            return
        song_uuid = song_row["uuid"]
        song_ver = song_row["version"]
        cursor.execute("SELECT * FROM song_blocks WHERE song_id = ? ORDER BY order_number", (song_id,))
        block_rows = cursor.fetchall()
        song_data = {
            "uuid": song_uuid,
            "choir_id": song_row["choir_id"],
            "number": song_row["number"],
            "title": song_row["title"],
            "category_id": song_row["category_id"],
            "is_deleted": song_row["is_deleted"],
            "blocks": [{
                "uuid": br["uuid"],
                "order_number": br["order_number"],
                "type": br["type"],
                "content": br["content"],
                "version": br["version"]
            } for br in block_rows]
        }
        query_hist = """
        INSERT INTO song_history (song_uuid, version, data, modified_by, modified_at)
        VALUES (?, ?, ?, ?, datetime('now'))
        """
        cursor.execute(query_hist, (song_uuid, song_ver, json.dumps(song_data), actor_user_id))
