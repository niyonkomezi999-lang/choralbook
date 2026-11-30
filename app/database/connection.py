import sqlite3
import os
import tempfile
import threading
import json
import uuid
from app.core.app_config import AppConfig
from app.database.schema import CREATE_TABLES_SQL, CREATE_INDEXES_SQL


DEFAULT_PROGRAM_FUNCTIONS = (
    "Entrée", "Kyrie", "Gloria", "Offertoire", "Communion", "Sortie", "Autre"
)


class DatabaseConnection:
    _instance = None
    _connection = None
    _lock = threading.RLock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DatabaseConnection, cls).__new__(cls)
        return cls._instance

    def get_connection(self):
        with self._lock:
            if self._connection is None:
                db_path = AppConfig.get_db_path()
                os.makedirs(os.path.dirname(db_path), exist_ok=True)

                self._connection = sqlite3.connect(
                    db_path,
                    check_same_thread=False,
                    timeout=30
                )
                self._connection.row_factory = sqlite3.Row
                self._connection.execute("PRAGMA foreign_keys = ON;")
                self._connection.execute("PRAGMA journal_mode=WAL;")
                self._init_db()

            return self._connection

    def _init_db(self):
        cursor = self._connection.cursor()
        try:
            # Check if song_blocks needs table migration for constraint update
            cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='song_blocks';")
            row = cursor.fetchone()
            if row and ('VERSE' in row['sql'] or 'CHORUS' in row['sql']):
                cursor.execute("PRAGMA foreign_keys = OFF;")
                cursor.execute("ALTER TABLE song_blocks RENAME TO song_blocks_old;")
                for query in CREATE_TABLES_SQL:
                    cursor.execute(query)
                cursor.execute("""
                    INSERT INTO song_blocks (id, uuid, song_id, order_number, type, content, version, updated_by, updated_at)
                    SELECT id, uuid, song_id, order_number,
                        CASE 
                            WHEN type IN ('CHORUS', 'refrain', 'REFRAIN') THEN 'refrain'
                            ELSE 'couplet'
                        END as type,
                        content, version, updated_by, updated_at
                    FROM song_blocks_old;
                """)
                cursor.execute("DROP TABLE song_blocks_old;")
                cursor.execute("PRAGMA foreign_keys = ON;")
            else:
                for query in CREATE_TABLES_SQL:
                    cursor.execute(query)
                cursor.execute("UPDATE song_blocks SET type = 'couplet' WHERE type IN ('VERSE', 'INTRO', 'BRIDGE', 'OUTRO');")
                cursor.execute("UPDATE song_blocks SET type = 'refrain' WHERE type IN ('CHORUS', 'REFRAIN');")

            self._migrate_sync_metadata(cursor)

            for index_query in CREATE_INDEXES_SQL:
                cursor.execute(index_query)
            self._connection.commit()
        except Exception as e:
            self._connection.rollback()
            raise RuntimeError(f"Database initialisation failed: {e}")

    @staticmethod
    def _migrate_sync_metadata(cursor):
        migrations = {
            "sync_history": {
                "category_count": "INTEGER DEFAULT 0",
                "program_count": "INTEGER DEFAULT 0",
                "duration_seconds": "REAL DEFAULT 0",
                "status": "TEXT NOT NULL DEFAULT 'COMPLETED'",
                "error_message": "TEXT"
            },
            "programs": {
                "version": "INTEGER NOT NULL DEFAULT 1",
                "updated_at": "DATETIME",
                "updated_by": "INTEGER REFERENCES users(id) ON DELETE SET NULL",
                "owner_id": "INTEGER REFERENCES users(id) ON DELETE SET NULL",
                "owner_public_key": "TEXT",
                "signature_public_key": "TEXT",
                "owner_signature": "TEXT",
                "ownership_generation": "INTEGER NOT NULL DEFAULT 1",
                "is_deleted": "INTEGER NOT NULL DEFAULT 0",
                "last_synced_at": "DATETIME"
            },
            "program_songs": {
                "function_uuid": "TEXT REFERENCES program_functions(uuid) ON DELETE SET NULL"
            },
            "conflicts": {
                "author_a": "TEXT",
                "author_b": "TEXT",
                "created_at": "DATETIME",
                "resolved_at": "DATETIME"
            }
        }
        for table, columns in migrations.items():
            cursor.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table,)
            )
            if cursor.fetchone() is None:
                continue
            cursor.execute(f"PRAGMA table_info({table})")
            existing_columns = {row["name"] for row in cursor.fetchall()}
            for name, definition in columns.items():
                if name not in existing_columns:
                    cursor.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
            if table == "conflicts":
                cursor.execute(
                    "UPDATE conflicts SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"
                )
            elif table == "programs":
                cursor.execute(
                    "UPDATE programs SET updated_at = created_at WHERE updated_at IS NULL"
                )

        cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'choirs'")
        if cursor.fetchone() is None:
            return

        cursor.execute("PRAGMA table_info(programs)")
        program_columns = {row["name"] for row in cursor.fetchall()}
        cursor.execute("PRAGMA table_info(program_songs)")
        program_song_columns = {row["name"] for row in cursor.fetchall()}
        if not {"choir_id", "created_by", "owner_id"}.issubset(program_columns):
            return

        # Preserve creators where possible; fall back only when the creator is
        # missing to the choir owner, then to an administrator of that choir.
        cursor.execute("""
            UPDATE programs
            SET owner_id = created_by
            WHERE owner_id IS NULL AND created_by IS NOT NULL
              AND EXISTS (SELECT 1 FROM users WHERE users.id = programs.created_by)
        """)
        cursor.execute("""
            UPDATE programs
            SET owner_id = (
                SELECT c.owner_id FROM choirs c
                WHERE c.id = programs.choir_id
                  AND EXISTS (SELECT 1 FROM users u WHERE u.id = c.owner_id)
            )
            WHERE owner_id IS NULL
        """)
        cursor.execute("""
            UPDATE programs
            SET owner_id = (
                SELECT cm.user_id FROM choir_members cm
                WHERE cm.choir_id = programs.choir_id AND cm.role = 'ADMIN'
                ORDER BY cm.joined_at, cm.user_id LIMIT 1
            )
            WHERE owner_id IS NULL
        """)

        cursor.execute("SELECT id, uuid FROM choirs")
        choir_rows = cursor.fetchall()
        for choir_row in choir_rows:
            for name in DEFAULT_PROGRAM_FUNCTIONS:
                cursor.execute("""
                    INSERT OR IGNORE INTO program_functions (uuid, choir_id, name)
                    VALUES (?, ?, ?)
                """, (
                    str(uuid.uuid5(
                        uuid.NAMESPACE_URL,
                        f"choralbook:program-function:{choir_row['uuid']}:{name.casefold()}"
                    )),
                    choir_row["id"],
                    name
                ))

        if "function_uuid" in program_song_columns:
            cursor.execute("""
                SELECT ps.program_id, ps.function, p.choir_id
                FROM program_songs ps
                JOIN programs p ON p.id = ps.program_id
                WHERE ps.function_uuid IS NULL
            """)
            for row in cursor.fetchall():
                cursor.execute("""
                    INSERT OR IGNORE INTO program_functions (uuid, choir_id, name)
                    VALUES (?, ?, ?)
                """, (str(uuid.uuid4()), row["choir_id"], row["function"]))
                cursor.execute("""
                    SELECT uuid FROM program_functions
                    WHERE choir_id = ? AND name = ? COLLATE NOCASE
                """, (row["choir_id"], row["function"]))
                function_row = cursor.fetchone()
                if function_row:
                    cursor.execute("""
                        UPDATE program_songs SET function_uuid = ?
                        WHERE program_id = ? AND function = ? AND function_uuid IS NULL
                    """, (function_row["uuid"], row["program_id"], row["function"]))

        cursor.execute("""
            SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'program_history'
        """)
        if cursor.fetchone() is not None:
            cursor.execute("""
                SELECT p.uuid, p.version, p.ownership_generation, p.owner_id,
                       p.title, p.description, p.event_date, p.expiration_date, p.status
                FROM programs p
                WHERE NOT EXISTS (
                    SELECT 1 FROM program_history h WHERE h.program_uuid = p.uuid
                )
            """)
            for row in cursor.fetchall():
                cursor.execute("""
                    INSERT INTO program_history (
                        program_uuid, version, ownership_generation, action, actor_id, data
                    ) VALUES (?, ?, ?, 'MIGRATED', ?, ?)
                """, (
                    row["uuid"], row["version"], row["ownership_generation"],
                    row["owner_id"], json.dumps({
                        "title": row["title"],
                        "description": row["description"],
                        "event_date": row["event_date"],
                        "expiration_date": row["expiration_date"],
                        "status": row["status"],
                    }, ensure_ascii=False, sort_keys=True)
                ))

    def execute_query(self, query, params=()):
        with self._lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            try:
                cursor.execute(query, params)
                conn.commit()
                return cursor
            except Exception:
                conn.rollback()
                raise

    def execute_many(self, query, params_list):
        with self._lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            try:
                cursor.executemany(query, params_list)
                conn.commit()
                return cursor
            except Exception:
                conn.rollback()
                raise

    def fetch_all(self, query, params=()):
        with self._lock:
            cursor = self.execute_query(query, params)
            return cursor.fetchall()

    def fetch_one(self, query, params=()):
        with self._lock:
            cursor = self.execute_query(query, params)
            return cursor.fetchone()

    @staticmethod
    def _validate_backup(connection):
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if integrity is None or integrity[0] != "ok":
            detail = integrity[0] if integrity else "no integrity-check result"
            raise sqlite3.DatabaseError(f"Database integrity check failed: {detail}")

        tables = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        required_tables = {"users", "choirs", "categories", "songs"}
        missing_tables = required_tables - tables
        if missing_tables:
            missing = ", ".join(sorted(missing_tables))
            raise sqlite3.DatabaseError(
                f"Backup is missing required tables: {missing}"
            )

    def backup_to(self, backup_path):
        """Create a consistent SQLite backup and atomically publish the file."""
        backup_path = os.path.abspath(backup_path)
        db_path = os.path.abspath(AppConfig.get_db_path())
        if os.path.normcase(os.path.realpath(backup_path)) == os.path.normcase(
            os.path.realpath(db_path)
        ):
            raise ValueError("The backup path must differ from the active database.")

        backup_dir = os.path.dirname(backup_path)
        os.makedirs(backup_dir, exist_ok=True)
        fd, temporary_path = tempfile.mkstemp(
            prefix=".choralbook_backup_", suffix=".tmp", dir=backup_dir
        )
        os.close(fd)

        try:
            with self._lock:
                source = self.get_connection()
                destination = sqlite3.connect(temporary_path)
                try:
                    source.backup(destination)
                    self._validate_backup(destination)
                finally:
                    destination.close()
                os.replace(temporary_path, backup_path)
        finally:
            if os.path.exists(temporary_path):
                os.remove(temporary_path)

    def restore_from(self, backup_path):
        """Validate and migrate a backup before replacing the live database."""
        backup_path = os.path.abspath(backup_path)
        db_path = os.path.abspath(AppConfig.get_db_path())
        if os.path.normcase(os.path.realpath(backup_path)) == os.path.normcase(
            os.path.realpath(db_path)
        ):
            raise ValueError("The backup path must differ from the active database.")
        if not os.path.isfile(backup_path):
            raise FileNotFoundError(backup_path)

        db_dir = os.path.dirname(db_path)
        os.makedirs(db_dir, exist_ok=True)
        fd, staging_path = tempfile.mkstemp(
            prefix=".choralbook_restore_", suffix=".db", dir=db_dir
        )
        os.close(fd)

        try:
            with self._lock:
                live_connection = self.get_connection()
                source = sqlite3.connect(backup_path)
                try:
                    staging = sqlite3.connect(
                        staging_path, check_same_thread=False, timeout=30
                    )
                    try:
                        staging.row_factory = sqlite3.Row
                        staging.execute("PRAGMA foreign_keys = ON;")
                        source.backup(staging)
                        self._validate_backup(staging)

                        self._connection = staging
                        try:
                            self._init_db()
                        finally:
                            self._connection = live_connection

                        staging.backup(live_connection)
                        live_connection.commit()
                    finally:
                        staging.close()
                finally:
                    source.close()
        finally:
            if os.path.exists(staging_path):
                os.remove(staging_path)

    def close(self):
        """Properly close the database connection."""
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None

    def execute_transaction(self, callbacks):
        """
        Executes a sequence of callback functions inside a single transaction.
        callbacks should be a list of functions that take a cursor as parameter.
        """
        with self._lock:
            conn = self.get_connection()
            cursor = conn.cursor()
            try:
                results = []
                for cb in callbacks:
                    res = cb(cursor)
                    results.append(res)
                conn.commit()
                return results
            except Exception:
                conn.rollback()
                raise