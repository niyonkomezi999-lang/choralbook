from app.database.connection import DatabaseConnection
from app.models.program import Program
from app.models.song import Song
from app.models.song_block import SongBlock

class ProgramRepository:
    def __init__(self):
        self.db = DatabaseConnection()

    def create(self, program):
        def transaction(cursor):
            query_prog = """
            INSERT INTO programs (uuid, choir_id, title, description, event_date, expiration_date, status, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """
            cursor.execute(query_prog, (program.uuid, program.choir_id, program.title, program.description, 
                                        program.event_date, program.expiration_date, program.status, program.created_by))
            program.id = cursor.lastrowid

            # Save program songs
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

    def update(self, program):
        def transaction(cursor):
            query_prog = """
            UPDATE programs
            SET title = ?, description = ?, event_date = ?, expiration_date = ?, status = ?
            WHERE id = ?
            """
            cursor.execute(query_prog, (program.title, program.description, program.event_date, 
                                        program.expiration_date, program.status, program.id))

            # Delete old program songs mapping
            cursor.execute("DELETE FROM program_songs WHERE program_id = ?", (program.id,))

            # Save new program songs mapping
            query_song = """
            INSERT INTO program_songs (program_id, song_id, position, function)
            VALUES (?, ?, ?, ?)
            """
            for song_obj, pos, func in program.songs:
                cursor.execute(query_song, (program.id, song_obj.id, pos, func))

            return program

        return self.db.execute_transaction([transaction])[0]

    def delete(self, program_id):
        query = "DELETE FROM programs WHERE id = ?"
        self.db.execute_query(query, (program_id,))

    def archive_program(self, program_id):
        query = "UPDATE programs SET status = 'ARCHIVED' WHERE id = ?"
        self.db.execute_query(query, (program_id,))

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
                       songs=songs)
