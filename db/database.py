from __future__ import annotations

from pathlib import Path

import aiosqlite

from db.schema import PRAGMAS, SCHEMA_SQL


class Database:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._conn: aiosqlite.Connection | None = None

    @property
    def connection(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not connected. Call await db.connect() first.")
        return self._conn

    async def connect(self) -> str:
        if self._path.parent and str(self._path.parent) != ".":
            self._path.parent.mkdir(parents=True, exist_ok=True)

        conn = await aiosqlite.connect(self._path)
        conn.row_factory = aiosqlite.Row

        for pragma in PRAGMAS:
            await conn.execute(pragma)

        cursor = await conn.execute("PRAGMA journal_mode;")
        row = await cursor.fetchone()
        journal_mode = str(row[0]) if row else "unknown"

        await conn.executescript(SCHEMA_SQL)
        await conn.commit()

        self._conn = conn
        return journal_mode

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None
