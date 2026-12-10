"""SQLite connection and schema. Each entry in MIGRATIONS runs once, in order."""
import contextlib
import sqlite3
import threading

MIGRATIONS = [
    """
    CREATE TABLE households (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL
    );
    CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        household_id INTEGER NOT NULL REFERENCES households(id),
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE sessions (
        token_hash TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE recipes (
        id INTEGER PRIMARY KEY,
        household_id INTEGER NOT NULL REFERENCES households(id),
        name TEXT NOT NULL,
        emoji TEXT NOT NULL DEFAULT '',
        ingredients TEXT NOT NULL DEFAULT '[]',
        instructions TEXT NOT NULL DEFAULT '',
        tags TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE meals (
        household_id INTEGER NOT NULL REFERENCES households(id),
        date TEXT NOT NULL,
        title TEXT,
        recipe_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
        PRIMARY KEY (household_id, date)
    );
    """,
    """
    CREATE TABLE shopping_items (
        id INTEGER PRIMARY KEY,
        household_id INTEGER NOT NULL REFERENCES households(id),
        name TEXT NOT NULL,
        quantity TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL,
        checked INTEGER NOT NULL DEFAULT 0,
        source TEXT NOT NULL DEFAULT '',
        source_key TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE UNIQUE INDEX shopping_source_key ON shopping_items (household_id, source_key);
    """,
    """
    CREATE TABLE events (
        id INTEGER PRIMARY KEY,
        household_id INTEGER NOT NULL REFERENCES households(id),
        title TEXT NOT NULL,
        date TEXT NOT NULL,
        time TEXT,
        who TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX events_by_date ON events (household_id, date);
    CREATE TABLE notes (
        id INTEGER PRIMARY KEY,
        household_id INTEGER NOT NULL REFERENCES households(id),
        kind TEXT NOT NULL CHECK (kind IN ('note', 'idea', 'message')),
        text TEXT NOT NULL,
        author_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        recipient TEXT NOT NULL DEFAULT '',
        done INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    """,
    """
    ALTER TABLE events ADD COLUMN end_date TEXT;
    ALTER TABLE events ADD COLUMN end_time TEXT;
    ALTER TABLE events ADD COLUMN place TEXT NOT NULL DEFAULT '';
    ALTER TABLE events ADD COLUMN repeat TEXT NOT NULL DEFAULT 'none';
    ALTER TABLE events ADD COLUMN repeat_until TEXT;
    CREATE TABLE event_skips (
        event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE CASCADE,
        date TEXT NOT NULL,
        PRIMARY KEY (event_id, date)
    );
    ALTER TABLE users ADD COLUMN color TEXT NOT NULL DEFAULT '#3B82F6';
    """,
    """
    ALTER TABLE households ADD COLUMN system INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE recipes ADD COLUMN shared INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE recipes ADD COLUMN author_id INTEGER REFERENCES users(id) ON DELETE SET NULL;
    ALTER TABLE recipes ADD COLUMN source_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL;
    CREATE INDEX recipes_shared ON recipes (shared);
    CREATE INDEX recipes_source ON recipes (household_id, source_id);
    """,
    """
    ALTER TABLE households ADD COLUMN invite_code TEXT;
    CREATE UNIQUE INDEX households_invite_code ON households (invite_code);
    ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'member';
    UPDATE users SET role = 'admin' WHERE id IN (SELECT MIN(id) FROM users GROUP BY household_id);
    """,
    """
    ALTER TABLE households ADD COLUMN invite_id TEXT;
    ALTER TABLE households ADD COLUMN invite_salt BLOB;
    ALTER TABLE households ADD COLUMN invite_wrapped_key BLOB;
    ALTER TABLE households ADD COLUMN invite_code_enc TEXT;
    CREATE UNIQUE INDEX households_invite_id ON households (invite_id);
    UPDATE households SET invite_code = NULL;
    ALTER TABLE users ADD COLUMN key_salt BLOB;
    ALTER TABLE users ADD COLUMN wrapped_key BLOB;
    ALTER TABLE sessions ADD COLUMN wrapped_key BLOB;
    ALTER TABLE recipes ADD COLUMN author_name TEXT;
    """,
    """
    ALTER TABLE households ADD COLUMN settings_enc TEXT;
    """,
    """
    DELETE FROM meals WHERE title IS NULL AND recipe_id IS NULL;
    """,
    """
    CREATE TABLE shopping_added_keys (
        household_id INTEGER NOT NULL REFERENCES households(id),
        source_key TEXT NOT NULL,
        PRIMARY KEY (household_id, source_key)
    );
    INSERT OR IGNORE INTO shopping_added_keys (household_id, source_key)
        SELECT household_id, source_key FROM shopping_items WHERE source_key IS NOT NULL;
    """,
    """
    CREATE INDEX sessions_expires ON sessions (expires_at);
    CREATE INDEX sessions_user ON sessions (user_id);
    """,
]


class Result:
    """A fully read query result, so no cursor is used outside the lock."""

    def __init__(self, cursor: sqlite3.Cursor):
        self.rows = cursor.fetchall()
        self.lastrowid = cursor.lastrowid
        self.rowcount = cursor.rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows

    def __iter__(self):
        return iter(self.rows)


class Database:
    """One SQLite connection shared by FastAPI's worker threads. sqlite3 objects are not safe to use
    from several threads at once, so every statement runs under a lock and is read to the end.

    Steps that belong together ("check, then write") run in transaction(): the lock is held until
    COMMIT, so no other thread runs a statement in between. Do slow work (Argon2) before it."""

    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn
        self._lock = threading.RLock()

    @contextlib.contextmanager
    def transaction(self):
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

    def execute(self, sql: str, params=()) -> Result:
        with self._lock:
            return Result(self._conn.execute(sql, params))

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def connect(path: str) -> Database:
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    # SQLite's lower()/LIKE only fold ASCII; this folds å, ä, ö too (recipe bank search).
    conn.create_function("fl_lower", 1, lambda s: s.lower() if isinstance(s, str) else s, deterministic=True)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    migrate(conn)
    seed_recipe_bank(conn)
    return Database(conn)


def migrate(conn: sqlite3.Connection, upto: int | None = None) -> None:
    """Runs the migrations not yet run (only the first `upto`, for tests of a migration)."""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    for i, sql in enumerate(MIGRATIONS[version:upto], start=version + 1):
        conn.executescript("BEGIN;" + sql + f"PRAGMA user_version = {i}; COMMIT;")


def seed_recipe_bank(conn: sqlite3.Connection) -> None:
    """The shared recipe bank starts with the built-in classics. They belong to a system household
    that no user is a member of, so nobody can change them; everyone can save a copy."""
    import json
    from app.catalog import CATALOG

    if conn.execute("SELECT 1 FROM households WHERE system = 1").fetchone():
        return
    conn.execute("BEGIN")
    hid = conn.execute("INSERT INTO households (name, system) VALUES ('Familjeliv', 1)").lastrowid
    for r in CATALOG:
        conn.execute(
            "INSERT INTO recipes (household_id, name, emoji, ingredients, instructions, tags, shared) "
            "VALUES (?, ?, ?, ?, ?, ?, 1)",
            (hid, r["name"], r["emoji"], json.dumps(r["ingredients"], ensure_ascii=False),
             r["instructions"], json.dumps(r["tags"], ensure_ascii=False)))
    conn.execute("COMMIT")

