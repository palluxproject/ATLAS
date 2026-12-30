import json
import sqlite3
from datetime import datetime, timezone


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def create_tables(conn):
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS economic_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            country_code TEXT NOT NULL,
            indicator TEXT NOT NULL,
            year INTEGER NOT NULL,
            value REAL,
            unit TEXT,
            source TEXT DEFAULT 'World Bank',
            UNIQUE(country_code, indicator, year)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    # Tokens that were logged out before they expired.
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS revoked_tokens (
            jti TEXT PRIMARY KEY,
            expires_at INTEGER NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS simulation_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            commodity TEXT NOT NULL,
            percentage_change REAL NOT NULL,
            selected_countries TEXT NOT NULL,
            results TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)

    conn.commit()

def save_economic_data(conn, country_code, indicator, year, value, unit):
    cursor = conn.cursor()

    cursor.execute("""
        INSERT OR REPLACE INTO economic_data
        (country_code, indicator, year, value, unit)
        VALUES (?, ?, ?, ?, ?)
    """, (country_code, indicator, year, value, unit))

    conn.commit()

def get_economic_data(conn, country_code, indicator, year):
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM economic_data
        WHERE country_code = ?
        AND indicator = ?
        AND year = ?
    """, (country_code, indicator, year))

    result = cursor.fetchone()

    if result is None:
        return None

    return dict(result)

def get_country_data(conn, country_code):
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM economic_data
        WHERE country_code = ?
        ORDER BY year DESC
    """, (country_code,))

    results = cursor.fetchall()

    return [dict(row) for row in results]


def create_user(conn, email, password_hash):
    """Return the new user, or None if the email is already registered."""
    created_at = _now()

    try:
        cursor = conn.execute(
            "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
            (email, password_hash, created_at)
        )
    except sqlite3.IntegrityError:
        return None

    conn.commit()

    return {"id": cursor.lastrowid, "email": email, "created_at": created_at}


def get_user_by_email(conn, email):
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    return dict(row) if row else None


def get_user_by_id(conn, user_id):
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def revoke_token(conn, jti, expires_at):
    now = int(datetime.now(timezone.utc).timestamp())

    # Expired tokens are rejected anyway, so they need not be remembered.
    conn.execute("DELETE FROM revoked_tokens WHERE expires_at < ?", (now,))
    conn.execute(
        "INSERT OR IGNORE INTO revoked_tokens (jti, expires_at) VALUES (?, ?)",
        (jti, expires_at)
    )
    conn.commit()


def is_token_revoked(conn, jti):
    row = conn.execute("SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,)).fetchone()
    return row is not None


def save_simulation(conn, user_id, commodity, percentage_change, countries, results):
    created_at = _now()

    cursor = conn.execute("""
        INSERT INTO simulation_sessions
        (user_id, commodity, percentage_change, selected_countries, results, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (user_id, commodity, percentage_change,
          json.dumps(countries), json.dumps(results), created_at))

    conn.commit()

    return get_simulation(conn, user_id, cursor.lastrowid)


def _simulation_from_row(row):
    simulation = {
        "id": row["id"],
        "commodity": row["commodity"],
        "percentage_change": row["percentage_change"],
        "countries": json.loads(row["selected_countries"]),
        "created_at": row["created_at"]
    }

    if "results" in row.keys():
        simulation["results"] = json.loads(row["results"])

    return simulation


def list_simulations(conn, user_id):
    rows = conn.execute("""
        SELECT id, commodity, percentage_change, selected_countries, created_at
        FROM simulation_sessions
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,)).fetchall()

    return [_simulation_from_row(row) for row in rows]


def get_simulation(conn, user_id, simulation_id):
    row = conn.execute(
        "SELECT * FROM simulation_sessions WHERE id = ? AND user_id = ?",
        (simulation_id, user_id)
    ).fetchone()

    return _simulation_from_row(row) if row else None


def delete_simulation(conn, user_id, simulation_id):
    cursor = conn.execute(
        "DELETE FROM simulation_sessions WHERE id = ? AND user_id = ?",
        (simulation_id, user_id)
    )
    conn.commit()

    return cursor.rowcount > 0
