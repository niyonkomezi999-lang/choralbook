import sqlite3
import os
import threading
from app.core.app_config import AppConfig
from app.database.schema import CREATE_TABLES_SQL, CREATE_INDEXES_SQL


class DatabaseConnection:
    _instance = None
    _connection = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DatabaseConnection, cls).__new__(cls)
        return cls._instance

    def get_connection(self):
        if self._connection is None:
            db_path = AppConfig.get_db_path()
            # Ensure containing directory exists
            os.makedirs(os.path.dirname(db_path), exist_ok=True)

            # Fixed: check_same_thread=False + busy_timeout + WAL mode for multi-thread safety
            self._connection = sqlite3.connect(
                db_path,
                check_same_thread=False,
                timeout=30  # busy_timeout in seconds
            )
            self._connection.row_factory = sqlite3.Row

            # Enable Foreign Keys immediately after connection (before any operations)
            self._connection.execute("PRAGMA foreign_keys = ON;")

            # Set WAL mode for better concurrent access
            self._connection.execute("PRAGMA journal_mode=WAL;")

            # Initialise schema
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
                "updated_by": "INTEGER REFERENCES users(id) ON DELETE SET NULL"
            },
            "conflicts": {
                "author_a": "TEXT",
                "author_b": "TEXT",
                "created_at": "DATETIME",
                "resolved_at": "DATETIME"
            }
        }
        for table, columns in migrations.items():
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

    def execute_query(self, query, params=()):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(query, params)
            conn.commit()
            return cursor
        except Exception as e:
            conn.rollback()
            raise e

    def execute_many(self, query, params_list):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.executemany(query, params_list)
            conn.commit()
            return cursor
        except Exception as e:
            conn.rollback()
            raise e

    def fetch_all(self, query, params=()):
        cursor = self.execute_query(query, params)
        return cursor.fetchall()

    def fetch_one(self, query, params=()):
        cursor = self.execute_query(query, params)
        return cursor.fetchone()

    def close(self):
        """Properly close the database connection."""
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def execute_transaction(self, callbacks):
        """
        Executes a sequence of callback functions inside a single transaction.
        callbacks should be a list of functions that take a cursor as parameter.
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            results = []
            for cb in callbacks:
                res = cb(cursor)
                results.append(res)
            conn.commit()
            return results
        except Exception as e:
            conn.rollback()
            raise e