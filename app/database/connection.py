import sqlite3
import os
from app.core.app_config import AppConfig
from app.database.schema import CREATE_TABLES_SQL, CREATE_INDEXES_SQL

class DatabaseConnection:
    _instance = None
    _connection = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(DatabaseConnection, cls).__new__(cls)
        return cls._instance

    def get_connection(self):
        if self._connection is None:
            db_path = AppConfig.get_db_path()
            # Ensure containing directory exists
            os.makedirs(os.path.dirname(db_path), exist_ok=True)
            
            self._connection = sqlite3.connect(db_path)
            self._connection.row_factory = sqlite3.Row
            # Enable Foreign Keys
            self._connection.execute("PRAGMA foreign_keys = ON;")
            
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

            for index_query in CREATE_INDEXES_SQL:
                cursor.execute(index_query)
            self._connection.commit()
        except Exception as e:
            self._connection.rollback()
            raise RuntimeError(f"Database initialisation failed: {e}")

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
