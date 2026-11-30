import os
import sqlite3
import tempfile
import unittest
from app.core.app_config import AppConfig
from app.database.connection import DatabaseConnection

class TestDatabase(unittest.TestCase):
    def setUp(self):
        # Override database name to use a test database
        self.original_db_name = AppConfig.DB_NAME
        AppConfig.DB_NAME = "choralbook_test.db"
        
        # Reset connections
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None
        
        self.db = DatabaseConnection()
        self.conn = self.db.get_connection()

    def tearDown(self):
        self.db.close()
        db_path = AppConfig.get_db_path()
        if os.path.exists(db_path):
            try:
                os.remove(db_path)
            except OSError:
                pass
        # Restore original DB Name
        AppConfig.DB_NAME = self.original_db_name
        DatabaseConnection._connection = None
        DatabaseConnection._instance = None

    def test_tables_created(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = [row['name'] for row in cursor.fetchall()]
        
        expected_tables = [
            'users', 'choirs', 'choir_members', 'categories', 
            'songs', 'song_blocks', 'song_history', 'programs', 
            'program_songs', 'favorites', 'recycle_bin', 
            'sync_history', 'conflicts', 'activity_logs'
        ]
        
        for table in expected_tables:
            self.assertIn(table, tables, f"Table {table} was not created.")

    def test_foreign_key_enforcement(self):
        # Verify PRAGMA foreign_keys is enabled
        row = self.db.fetch_one("PRAGMA foreign_keys;")
        self.assertEqual(row[0], 1, "Foreign key constraint checking is not enabled.")

    def test_backup_captures_wal_data_and_restores_live_connection(self):
        self.db.execute_query("CREATE TABLE backup_probe (value TEXT NOT NULL)")
        self.db.execute_query(
            "INSERT INTO backup_probe (value) VALUES (?)", ("before backup",)
        )
        self.assertEqual(self.db.fetch_one("PRAGMA journal_mode")[0], "wal")
        self.assertTrue(os.path.exists(f"{AppConfig.get_db_path()}-wal"))

        with tempfile.TemporaryDirectory() as backup_dir:
            backup_path = os.path.join(backup_dir, "choralbook_backup_test.db")
            self.db.backup_to(backup_path)

            self.db.execute_query(
                "UPDATE backup_probe SET value = ?", ("after backup",)
            )
            live_connection = self.db.get_connection()
            self.db.restore_from(backup_path)

            restored = self.db.fetch_one("SELECT value FROM backup_probe")
            self.assertEqual(restored["value"], "before backup")
            self.assertIs(self.db.get_connection(), live_connection)
            self.assertEqual(
                self.db.fetch_one("PRAGMA foreign_keys")[0], 1
            )

    def test_invalid_backup_does_not_change_live_database(self):
        self.db.execute_query("CREATE TABLE backup_probe (value TEXT NOT NULL)")
        self.db.execute_query(
            "INSERT INTO backup_probe (value) VALUES (?)", ("keep this",)
        )

        with tempfile.TemporaryDirectory() as backup_dir:
            backup_path = os.path.join(backup_dir, "invalid.db")
            with open(backup_path, "w", encoding="utf-8") as invalid_file:
                invalid_file.write("not a SQLite database")

            with self.assertRaises(sqlite3.DatabaseError):
                self.db.restore_from(backup_path)

            restored = self.db.fetch_one("SELECT value FROM backup_probe")
            self.assertEqual(restored["value"], "keep this")

    def test_existing_database_sync_columns_are_migrated(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        cursor = connection.cursor()
        cursor.execute("CREATE TABLE programs (created_at DATETIME)")
        cursor.execute("CREATE TABLE sync_history (id INTEGER PRIMARY KEY)")
        cursor.execute("CREATE TABLE conflicts (id INTEGER PRIMARY KEY)")

        DatabaseConnection._migrate_sync_metadata(cursor)

        expected = {
            "programs": {"version", "updated_at", "updated_by"},
            "sync_history": {
                "category_count", "program_count", "duration_seconds",
                "status", "error_message"
            },
            "conflicts": {"author_a", "author_b", "created_at", "resolved_at"}
        }
        for table, columns in expected.items():
            cursor.execute(f"PRAGMA table_info({table})")
            actual = {row["name"] for row in cursor.fetchall()}
            self.assertTrue(columns.issubset(actual), table)
        connection.close()
