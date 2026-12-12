import sqlite3
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def connect(path: str) -> sqlite3.Connection:
    """Open the database and bring its schema up to date."""
    # shortcut: one shared connection used only from the event-loop thread (all routes are
    # async). Move to a connection pool or Postgres before running several workers.
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    migrate(conn)
    return conn


def migrate(conn: sqlite3.Connection) -> None:
    """Apply each migrations/*.sql file once, in name order, each in its own transaction."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    for file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if file.stem in applied:
            continue
        try:
            conn.executescript(
                f"BEGIN;\n{file.read_text()}\n"
                f"INSERT INTO schema_migrations VALUES ('{file.stem}', datetime('now'));\n"
                "COMMIT;"
            )
        except sqlite3.Error:
            conn.rollback()
            raise
