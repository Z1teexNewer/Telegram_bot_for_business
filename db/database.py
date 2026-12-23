from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

from db.schema import INIT_PRAGMAS, SCHEMA_SQL, SESSION_PRAGMAS


class Database:
    """Manages SQLite schema initialization and isolated per-operation connections."""

    def __init__(self, path: Path) -> None:
        self._path = path

    async def init(self) -> str:
        if self._path.parent and str(self._path.parent) != ".":
            self._path.parent.mkdir(parents=True, exist_ok=True)

        conn = await aiosqlite.connect(self._path)
        try:
            conn.row_factory = aiosqlite.Row
            for pragma in INIT_PRAGMAS:
                await conn.execute(pragma)

            async with conn.execute("PRAGMA journal_mode;") as cursor:
                row = await cursor.fetchone()
                journal_mode = str(row[0]) if row else "unknown"

            await conn.executescript(SCHEMA_SQL)
            await conn.commit()
            return journal_mode
        finally:
            await conn.close()

    @asynccontextmanager
    async def session(self) -> AsyncIterator[aiosqlite.Connection]:
        conn = await aiosqlite.connect(self._path)
        try:
            conn.row_factory = aiosqlite.Row
            for pragma in SESSION_PRAGMAS:
                await conn.execute(pragma)
            yield conn
        finally:
            await conn.close()
