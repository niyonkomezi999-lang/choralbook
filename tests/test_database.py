import os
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
