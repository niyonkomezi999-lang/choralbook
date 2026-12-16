# SQLite Schema Definition for ChoralBook

CREATE_TABLES_SQL = [
    # 1. Table users
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uuid TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        photo TEXT,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    
    # 2. Table choirs
    """
    CREATE TABLE IF NOT EXISTS choirs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uuid TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        description TEXT,
        logo TEXT,
        owner_id INTEGER,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE SET NULL
    );
    """,
    
    # 3. Table choir_members
    """
    CREATE TABLE IF NOT EXISTS choir_members (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        choir_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('ADMIN', 'CHOIR_MASTER', 'MEMBER')),
        joined_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (choir_id) REFERENCES choirs(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        UNIQUE(choir_id, user_id)
    );
    """,

    # Device keys are paired during an approved offline synchronization session.
    """
    CREATE TABLE IF NOT EXISTS user_device_keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        device_uuid TEXT NOT NULL,
        public_key TEXT NOT NULL,
        private_key TEXT,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        UNIQUE(user_id, device_uuid),
        UNIQUE(public_key)
    );
    """,
    
    # 4. Table categories
    """
    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uuid TEXT NOT NULL UNIQUE,
        choir_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        created_by INTEGER,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (choir_id) REFERENCES choirs(id) ON DELETE CASCADE,
        FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL,
        UNIQUE(choir_id, name)
    );
    """,
    
    # 5. Table songs
    """
    CREATE TABLE IF NOT EXISTS songs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uuid TEXT NOT NULL UNIQUE,
        choir_id INTEGER NOT NULL,
        number INTEGER NOT NULL,
        title TEXT NOT NULL,
        category_id INTEGER,
        created_by INTEGER,
        updated_by INTEGER,
        version INTEGER NOT NULL DEFAULT 1,
        is_deleted INTEGER NOT NULL DEFAULT 0 CHECK(is_deleted IN (0, 1)),
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (choir_id) REFERENCES choirs(id) ON DELETE CASCADE,
        FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE SET NULL,
        FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY (updated_by) REFERENCES users(id) ON DELETE SET NULL,
        UNIQUE(choir_id, number)
    );
    """,
    
    # 6. Table song_blocks
    """
    CREATE TABLE IF NOT EXISTS song_blocks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uuid TEXT NOT NULL UNIQUE,
        song_id INTEGER NOT NULL,
        order_number INTEGER NOT NULL,
        type TEXT NOT NULL CHECK(type IN ('couplet', 'refrain')),
        content TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 1,
        updated_by INTEGER,
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (song_id) REFERENCES songs(id) ON DELETE CASCADE,
        FOREIGN KEY (updated_by) REFERENCES users(id) ON DELETE SET NULL
    );
    """,
    
    # 7. Table song_history
    """
    CREATE TABLE IF NOT EXISTS song_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        song_uuid TEXT NOT NULL,
        version INTEGER NOT NULL,
        data TEXT NOT NULL, -- JSON string representation of the song
        modified_by INTEGER,
        modified_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (modified_by) REFERENCES users(id) ON DELETE SET NULL
    );
    """,
    
    # 8. Table programs
    """
    CREATE TABLE IF NOT EXISTS programs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        uuid TEXT NOT NULL UNIQUE,
        choir_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        event_date DATE NOT NULL,
        expiration_date DATE,
        status TEXT NOT NULL CHECK(status IN ('PRIVATE', 'SHARED', 'OFFICIAL', 'ARCHIVED')),
        created_by INTEGER,
        owner_id INTEGER,
        owner_public_key TEXT,
        signature_public_key TEXT,
        owner_signature TEXT,
        ownership_generation INTEGER NOT NULL DEFAULT 1,
        is_deleted INTEGER NOT NULL DEFAULT 0 CHECK(is_deleted IN (0, 1)),
        last_synced_at DATETIME,
        updated_by INTEGER,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        version INTEGER NOT NULL DEFAULT 1,
        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (choir_id) REFERENCES choirs(id) ON DELETE CASCADE,
        FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY (updated_by) REFERENCES users(id) ON DELETE SET NULL
    );
    """,

    # 9. Functions are scoped to one choir; program_songs retain a name snapshot.
    """
    CREATE TABLE IF NOT EXISTS program_functions (
        uuid TEXT PRIMARY KEY,
        choir_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        created_by INTEGER,
        is_archived INTEGER NOT NULL DEFAULT 0 CHECK(is_archived IN (0, 1)),
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (choir_id) REFERENCES choirs(id) ON DELETE CASCADE,
        FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL,
        UNIQUE(choir_id, name COLLATE NOCASE)
    );
    """,
    
    # 10. Table program_songs
    """
    CREATE TABLE IF NOT EXISTS program_songs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        program_id INTEGER NOT NULL,
        song_id INTEGER NOT NULL,
        position INTEGER NOT NULL,
        function TEXT NOT NULL, -- Entrance, Gloria, etc.
        function_uuid TEXT,
        FOREIGN KEY (program_id) REFERENCES programs(id) ON DELETE CASCADE,
        FOREIGN KEY (song_id) REFERENCES songs(id) ON DELETE CASCADE,
        FOREIGN KEY (function_uuid) REFERENCES program_functions(uuid) ON DELETE SET NULL,
        UNIQUE(program_id, position)
    );
    """,

    # Ownership and content changes are kept separately from the live program row.
    """
    CREATE TABLE IF NOT EXISTS program_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        program_uuid TEXT NOT NULL,
        version INTEGER NOT NULL,
        ownership_generation INTEGER NOT NULL,
        action TEXT NOT NULL,
        actor_id INTEGER,
        data TEXT NOT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (actor_id) REFERENCES users(id) ON DELETE SET NULL
    );
    """,
    
    # 10. Table favorites (personal and local)
    """
    CREATE TABLE IF NOT EXISTS favorites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        song_id INTEGER NOT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY (song_id) REFERENCES songs(id) ON DELETE CASCADE,
        UNIQUE(user_id, song_id)
    );
    """,
    
    # 11. Table recycle_bin
    """
    CREATE TABLE IF NOT EXISTS recycle_bin (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        object_type TEXT NOT NULL CHECK(object_type IN ('SONG', 'PROGRAM', 'CATEGORY')),
        object_uuid TEXT NOT NULL,
        deleted_by INTEGER,
        deleted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (deleted_by) REFERENCES users(id) ON DELETE SET NULL
    );
    """,
    
    # 12. Table sync_history
    """
    CREATE TABLE IF NOT EXISTS sync_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        device_uuid TEXT NOT NULL,
        choir_uuid TEXT NOT NULL,
        started_at DATETIME NOT NULL,
        finished_at DATETIME,
        added_count INTEGER DEFAULT 0,
        updated_count INTEGER DEFAULT 0,
        conflict_count INTEGER DEFAULT 0,
        category_count INTEGER DEFAULT 0,
        program_count INTEGER DEFAULT 0,
        duration_seconds REAL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'COMPLETED',
        error_message TEXT
    );
    """,
    
    # 13. Table conflicts
    """
    CREATE TABLE IF NOT EXISTS conflicts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        object_uuid TEXT NOT NULL,
        type TEXT NOT NULL, -- e.g. SONG, SONG_BLOCK, ROLE
        version_a TEXT NOT NULL, -- JSON formatted data
        version_b TEXT NOT NULL, -- JSON formatted data
        status TEXT NOT NULL CHECK(status IN ('PENDING', 'SOLVED')) DEFAULT 'PENDING',
        author_a TEXT,
        author_b TEXT,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        resolved_at DATETIME
    );
    """,
    
    # 14. Table activity_logs
    """
    CREATE TABLE IF NOT EXISTS activity_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        choir_id INTEGER,
        user_id INTEGER,
        action TEXT NOT NULL,
        object_type TEXT NOT NULL,
        object_uuid TEXT,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (choir_id) REFERENCES choirs(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
    );
    """
]

CREATE_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_songs_title ON songs(title);",
    "CREATE INDEX IF NOT EXISTS idx_songs_number ON songs(number);",
    "CREATE INDEX IF NOT EXISTS idx_songs_uuid ON songs(uuid);",
    "CREATE INDEX IF NOT EXISTS idx_songs_choir_deleted_number ON songs(choir_id, is_deleted, number);",
    "CREATE INDEX IF NOT EXISTS idx_songs_category_deleted ON songs(category_id, is_deleted);",
    "CREATE INDEX IF NOT EXISTS idx_song_blocks_song_id ON song_blocks(song_id);",
    "CREATE INDEX IF NOT EXISTS idx_song_blocks_song_order ON song_blocks(song_id, order_number);",
    "CREATE INDEX IF NOT EXISTS idx_song_history_song_version ON song_history(song_uuid, version);",
    "CREATE INDEX IF NOT EXISTS idx_programs_choir_deleted_date ON programs(choir_id, is_deleted, event_date);",
    "CREATE INDEX IF NOT EXISTS idx_program_songs_song_id ON program_songs(song_id);",
    "CREATE INDEX IF NOT EXISTS idx_program_history_program_uuid ON program_history(program_uuid);",
    "CREATE INDEX IF NOT EXISTS idx_choir_members_user_id ON choir_members(user_id);",
    "CREATE INDEX IF NOT EXISTS idx_favorites_song_id ON favorites(song_id);",
    "CREATE INDEX IF NOT EXISTS idx_recycle_bin_type_uuid ON recycle_bin(object_type, object_uuid);",
    "CREATE INDEX IF NOT EXISTS idx_conflicts_status_lookup ON conflicts(status, object_uuid, type);",
    "CREATE INDEX IF NOT EXISTS idx_activity_logs_choir_created ON activity_logs(choir_id, created_at DESC);",
    "CREATE INDEX IF NOT EXISTS idx_sync_history_choir_finished ON sync_history(choir_uuid, finished_at DESC);"
]
