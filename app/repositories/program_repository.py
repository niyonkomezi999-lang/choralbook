import json
from app.database.connection import DatabaseConnection
from app.models.program import Program
from app.models.song import Song
from app.models.song_block import SongBlock
from app.repositories.song_repository import SongRepository

class ProgramRepository:
    def __init__(self):
        self.db = DatabaseConnection()

    def create(self, program):
        def transaction(cursor):
            query_prog = """
            INSERT INTO programs (
                uuid, choir_id, title, description, event_date, expiration_date,
                status, created_by, updated_by, created_at, version, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), ?, datetime('now'))
            """
            cursor.execute(query_prog, (program.uuid, program.choir_id, program.title, program.description,
                                        program.event_date, program.expiration_date, program.status, program.created_by,
                                        program.updated_by or program.created_by, program.version))
            program.id = cursor.lastrowid
            # After create, reset updated_at to None so created_at is the reference point
            program.updated_at = None

            # Save program songs mapping
            query_song = """
            INSERT INTO program_songs (program_id, song_id, position, function)
            VALUES (?, ?, ?, ?)
            """
            for song_obj, pos, func in program.songs:
                cursor.execute(query_song, (program.id, song_obj.id, pos, func))

            return program

        return self.db.execute_transaction([transaction])[0]

    def get_by_id(self, program_id):
        query = "SELECT * FROM programs WHERE id = ?"
        row = self.db.fetch_one(query, (program_id,))
        if not row:
            return None
        return self._build_program_object(row)

    def get_by_uuid(self, uuid):
        query = "SELECT * FROM programs WHERE uuid = ?"
        row = self.db.fetch_one(query, (uuid,))
        if not row:
            return None
        return self._build_program_object(row)

    def get_by_choir(self, choir_id):
        query = "SELECT * FROM programs WHERE choir_id = ? ORDER BY event_date DESC"
        rows = self.db.fetch_all(query, (choir_id,))
        return [self._build_program_object(row) for row in rows]

    def get_upcoming(self, choir_id):
        query = """
        SELECT * FROM programs 
        WHERE choir_id = ? AND status != 'ARCHIVED' AND event_date >= date('now')
        ORDER BY event_date ASC
        """
        rows = self.db.fetch_all(query, (choir_id,))
        return [self._build_program_object(row) for row in rows]

    def get_archived(self, choir_id):
        query = """
        SELECT * FROM programs 
        WHERE choir_id = ? AND (status = 'ARCHIVED' OR event_date < date('now'))
        ORDER BY event_date DESC
        """
        rows = self.db.fetch_all(query, (choir_id,))
        return [self._build_program_object(row) for row in rows]

    def update(self, program, modifier_user_id=None):
        def transaction(cursor):
            query_prog = """
            UPDATE programs
            SET title = ?, description = ?, event_date = ?, expiration_date = ?, status = ?,
                updated_by = ?, version = version + 1, updated_at = datetime('now')
            WHERE id = ?
            """
            cursor.execute(query_prog, (program.title, program.description, program.event_date,
                                        program.expiration_date, program.status,
                                        modifier_user_id or program.updated_by or program.created_by, program.id))
            program.version += 1
            program.updated_by = modifier_user_id or program.updated_by or program.created_by

            # Delete old program songs mapping and insert new ones
            cursor.execute("DELETE FROM program_songs WHERE program_id = ?", (program.id,))

            query_song = """
            INSERT INTO program_songs (program_id, song_id, position, function)
            VALUES (?, ?, ?, ?)
            """
            for song_obj, pos, func in program.songs:
                cursor.execute(query_song, (program.id, song_obj.id, pos, func))

            return program

        return self.db.execute_transaction([transaction])[0]

    def apply_synced_program(
        self, program, modifier_user_id, conflict_mgr,
        local_author_uuid=None, remote_author_uuid=None
    ):
        existing = self.get_by_uuid(program.uuid)
        if existing is None:
            return self.create(program), True, False

        local_data = self._program_payload(existing)
        remote_data = self._program_payload(program)
        if existing.version > program.version:
            return existing, False, False
        if existing.version == program.version and local_data == remote_data:
            return existing, False, False

        has_conflict = existing.version == program.version
        if has_conflict:
            conflict_mgr.add_conflict(
                program.uuid, "PROGRAM", local_data, remote_data,
                author_a=local_author_uuid, author_b=remote_author_uuid
            )
            local_key = json.dumps(local_data, sort_keys=True, ensure_ascii=False)
            remote_key = json.dumps(remote_data, sort_keys=True, ensure_ascii=False)
            chosen = program if remote_key > local_key else existing
            chosen.version = existing.version + 1
        else:
            chosen = program

        chosen.id = existing.id
        self._write_program_state(chosen, modifier_user_id)
        return chosen, True, has_conflict

    def apply_conflict_snapshot(self, program_uuid, snapshot, modifier_user_id):
        program = self.get_by_uuid(program_uuid)
        if program is None:
            raise ValueError(f"Programme introuvable : {program_uuid}")
        mapped_songs = []
        for item in snapshot.get("songs", []):
            song = self.db.fetch_one(
                "SELECT * FROM songs WHERE uuid = ? AND choir_id = ?",
                (item["song_uuid"], program.choir_id)
            )
            if song is None:
                raise ValueError("Un chant du programme conflictuel est introuvable dans cette chorale.")
            mapped_songs.append((
                SongRepository()._build_song_object(song), item["position"], item["function"]
            ))
        program.title = snapshot["title"]
        program.description = snapshot.get("description")
        program.event_date = snapshot["event_date"]
        program.expiration_date = snapshot.get("expiration_date")
        program.status = snapshot["status"]
        program.songs = mapped_songs
        self._write_program_state(program, modifier_user_id, increment_version=True)
        return program

    def _write_program_state(self, program, modifier_user_id, increment_version=False):
        def transaction(cursor):
            if increment_version:
                cursor.execute("""
                    UPDATE programs
                    SET title = ?, description = ?, event_date = ?, expiration_date = ?,
                        status = ?, updated_by = ?, version = version + 1,
                        updated_at = datetime('now')
                    WHERE id = ?
                """, (
                    program.title, program.description, program.event_date,
                    program.expiration_date, program.status, modifier_user_id, program.id
                ))
                program.version += 1
            else:
                cursor.execute("""
                    UPDATE programs
                    SET title = ?, description = ?, event_date = ?, expiration_date = ?,
                        status = ?, updated_by = ?, version = ?, updated_at = datetime('now')
                    WHERE id = ?
                """, (
                    program.title, program.description, program.event_date,
                    program.expiration_date, program.status, modifier_user_id,
                    program.version, program.id
                ))
            program.updated_by = modifier_user_id
            # Rewrite program_songs mapping: DELETE old + INSERT new
            cursor.execute("DELETE FROM program_songs WHERE program_id = ?", (program.id,))
            cursor.executemany("""
                INSERT INTO program_songs (program_id, song_id, position, function)
                VALUES (?, ?, ?, ?)
            """, [
                (program.id, song.id, position, function)
                for song, position, function in program.songs
            ])

        self.db.execute_transaction([transaction])

    @staticmethod
    def _program_payload(program):
        return {
            "title": program.title,
            "description": program.description,
            "event_date": program.event_date,
            "expiration_date": program.expiration_date,
            "status": program.status,
            "songs": [{
                "song_uuid": song.uuid,
                "position": position,
                "function": function
            } for song, position, function in program.songs]
        }

    def delete(self, program_id):
        query = "DELETE FROM programs WHERE id = ?"
        self.db.execute_query(query, (program_id,))

    def archive_program(self, program_id, modifier_user_id=None):
        query = """
        UPDATE programs SET status = 'ARCHIVED', version = version + 1,
            updated_by = COALESCE(?, updated_by), updated_at = datetime('now')
        WHERE id = ? AND status != 'ARCHIVED'
        """
        self.db.execute_query(query, (modifier_user_id, program_id))

    # --- INTERNAL HELPERS ---
    def _build_program_object(self, row):
        # Fetch songs in this program
        songs_query = """
        SELECT ps.position, ps.function, s.*
        FROM program_songs ps
        JOIN songs s ON ps.song_id = s.id
        WHERE ps.program_id = ?
        ORDER BY ps.position ASC
        """
        song_rows = self.db.fetch_all(songs_query, (row['id'],))

        songs = []
        for sr in song_rows:
            # Reconstruct Song Block Objects
            blocks_query = "SELECT * FROM song_blocks WHERE song_id = ? ORDER BY order_number"
            block_rows = self.db.fetch_all(blocks_query, (sr['id'],))
            blocks = [SongBlock(id=br['id'], uuid=br['uuid'], song_id=br['song_id'], order_number=br['order_number'],
                                type=br['type'], content=br['content'], version=br['version'],
                                updated_by=br['updated_by'], updated_at=br['updated_at']) for br in block_rows]

            song = Song(id=sr['id'], uuid=sr['uuid'], choir_id=sr['choir_id'], number=sr['number'],
                        title=sr['title'], category_id=sr['category_id'], created_by=sr['created_by'],
                        updated_by=sr['updated_by'], version=sr['version'], is_deleted=sr['is_deleted'],
                        created_at=sr['created_at'], updated_at=sr['updated_at'], blocks=blocks)

            songs.append((song, sr['position'], sr['function']))

        return Program(id=row['id'], uuid=row['uuid'], choir_id=row['choir_id'], title=row['title'],
                       event_date=row['event_date'], expiration_date=row['expiration_date'], status=row['status'],
                       description=row['description'], created_by=row['created_by'], created_at=row['created_at'],
                       songs=songs, version=row["version"], updated_at=row["updated_at"],
                       updated_by=row["updated_by"])