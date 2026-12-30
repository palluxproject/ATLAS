import os
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def get_connection():
    # Resolved on every call so tests can point at a temporary database.
    database = os.getenv("ATLAS_DATABASE_PATH") or str(PROJECT_ROOT / "atlas.db")
    conn = sqlite3.connect(database)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
