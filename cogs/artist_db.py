"""
Data layer for the artist dashboard feature.
Ported from artist_bot/db.py. Stores data in data/artist_dashboard.db.
"""

import os
import sqlite3
from contextlib import contextmanager

DB_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "pixelbones_artist_dashboard.db")


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_FILE)
    try:
        yield conn.cursor()
        conn.commit()
    finally:
        conn.close()


def init_db():
    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    with get_db() as cursor:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS artists (
                user_id  INTEGER PRIMARY KEY,
                role     TEXT,
                projects INTEGER DEFAULT 0
            )
        """)


# --- Artist CRUD ---

def register(user_id: int, role: str):
    with get_db() as cursor:
        cursor.execute(
            "INSERT OR REPLACE INTO artists (user_id, role, projects) VALUES (?, ?, 0)",
            (user_id, role)
        )


def unregister(user_id: int):
    with get_db() as cursor:
        cursor.execute("DELETE FROM artists WHERE user_id = ?", (user_id,))


def reset(user_id: int):
    with get_db() as cursor:
        cursor.execute(
            "UPDATE artists SET projects = 0 WHERE user_id = ?",
            (user_id,)
        )


def fetch(user_id: int) -> tuple | None:
    with get_db() as cursor:
        cursor.execute(
            "SELECT role, projects FROM artists WHERE user_id = ?",
            (user_id,)
        )
        return cursor.fetchone()


def fetch_leaderboard(limit: int = 10) -> list:
    with get_db() as cursor:
        cursor.execute(
            "SELECT user_id, projects, role FROM artists ORDER BY projects DESC LIMIT ?",
            (limit,)
        )
        return cursor.fetchall()


# --- Projects ---

def adjust_projects(user_id: int, delta: int):
    with get_db() as cursor:
        cursor.execute(
            "SELECT projects FROM artists WHERE user_id = ?", (user_id,)
        )
        row = cursor.fetchone()
        if row:
            new_projects = max(0, row[0] + delta)
            cursor.execute(
                "UPDATE artists SET projects = ? WHERE user_id = ?",
                (new_projects, user_id)
            )
