# cogs/common/db.py
"""Shared async SQLite helper for the Pixelbones bot.

All database interactions are performed through a single aiosqlite
connection pattern. The helper abstracts the usual boilerplate:
    - ensure DB directory exists
    - execute schema script or query
    - commit (for write ops) / fetch results (for read ops)
    - close the connection automatically via async context manager

The naming convention for the underlying files is:
    pixelbones_<name>.db
"""

import os
from pathlib import Path
from typing import Any, List, Tuple
import aiosqlite

# Derive a stable prefix from the repo folder name (lowercase, no spaces)
PROJECT_PREFIX = "pixelbones"

# Base directory for all SQLite files – <repo>/data
DB_ROOT = Path(__file__).resolve().parents[2] / "data"
DB_ROOT.mkdir(parents=True, exist_ok=True)


def _db_path(name: str) -> str:
    """Return the absolute path to a named sqlite file using the naming convention.
    Example: name="artist_dashboard" -> "pixelbones_artist_dashboard.db"
    """
    filename = f"{PROJECT_PREFIX}_{name}.db"
    return str(DB_ROOT / filename)


def _normalize_params(params: tuple) -> Any:
    """Allow callers to pass either unpack args `db.execute(q, a, b)` or a tuple `db.execute(q, (a, b))`."""
    if len(params) == 1 and isinstance(params[0], (tuple, list)):
        return params[0]
    return params


class AsyncDB:
    """Thin wrapper around aiosqlite providing convenient, robust helpers."""

    def __init__(self, name: str):
        self.filepath = _db_path(name)

    async def init(self, schema: str = "") -> None:
        """Create tables if they do not exist using the supplied SQL schema."""
        async with aiosqlite.connect(self.filepath) as db:
            if schema.strip():
                await db.executescript(schema)
                await db.commit()

    async def execute(self, query: str, *params: Any) -> None:
        """Run INSERT/UPDATE/DELETE queries with auto-commit."""
        actual_params = _normalize_params(params)
        async with aiosqlite.connect(self.filepath) as db:
            await db.execute(query, actual_params)
            await db.commit()

    async def fetch_one(self, query: str, *params: Any) -> Tuple | None:
        """Fetch a single row from a SELECT query."""
        actual_params = _normalize_params(params)
        async with aiosqlite.connect(self.filepath) as db:
            async with db.execute(query, actual_params) as cur:
                return await cur.fetchone()

    async def fetch_all(self, query: str, *params: Any) -> List[Tuple]:
        """Fetch all rows from a SELECT query."""
        actual_params = _normalize_params(params)
        async with aiosqlite.connect(self.filepath) as db:
            async with db.execute(query, actual_params) as cur:
                return await cur.fetchall()
