import os
import sqlite3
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

    def test_filter_indexes_created_and_used_by_query_planner(self):
        cursor = self.conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index';")
        indexes = {row["name"] for row in cursor.fetchall()}

        expected_indexes = {
            "idx_songs_choir_deleted_number",
            "idx_songs_category_deleted",
            "idx_song_blocks_song_order",
            "idx_song_history_song_version",
            "idx_programs_choir_deleted_date",
            "idx_program_songs_song_id",
            "idx_program_history_program_uuid",
            "idx_choir_members_user_id",
            "idx_favorites_song_id",
            "idx_recycle_bin_type_uuid",
            "idx_conflicts_status_lookup",
            "idx_activity_logs_choir_created",
            "idx_sync_history_choir_finished",
        }
        self.assertTrue(expected_indexes.issubset(indexes), indexes)

        queries = [
            ("SELECT * FROM songs WHERE choir_id = ? AND is_deleted = 0 ORDER BY number ASC", (1,)),
            ("SELECT * FROM songs WHERE category_id = ? AND is_deleted = 0", (1,)),
            ("SELECT * FROM programs WHERE choir_id = ? AND is_deleted = 0 ORDER BY event_date DESC", (1,)),
            ("SELECT * FROM song_blocks WHERE song_id = ? ORDER BY order_number", (1,)),
            ("SELECT * FROM choir_members WHERE user_id = ?", (1,)),
            ("SELECT * FROM conflicts WHERE status = 'PENDING'", ()),
        ]
        for query, params in queries:
            cursor.execute(f"EXPLAIN QUERY PLAN {query}", params)
            plan = " | ".join(row["detail"] for row in cursor.fetchall())
            self.assertIn("USING INDEX", plan, f"Expected index usage for {query}: {plan}")
            self.assertNotIn("TEMP B-TREE", plan, f"Unexpected temp sort for {query}: {plan}")
