from __future__ import annotations

from dataclasses import dataclass

import aiosqlite


@dataclass(frozen=True, slots=True)
class User:
    user_id: int
    username: str | None
    full_name: str | None
    language: str
    is_blocked: bool
    created_at: str
    updated_at: str


def _row_to_user(row: aiosqlite.Row) -> User:
    return User(
        user_id=row["user_id"],
        username=row["username"],
        full_name=row["full_name"],
        language=row["language"],
        is_blocked=bool(row["is_blocked"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class UsersRepository:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    async def upsert(
        self,
        user_id: int,
        username: str | None,
        full_name: str | None,
        default_language: str = "ru",
    ) -> User:
        await self._conn.execute(
            """
            INSERT INTO users (user_id, username, full_name, language, is_blocked)
            VALUES (?, ?, ?, ?, 0)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                full_name = excluded.full_name,
                is_blocked = 0,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, username, full_name, default_language),
        )
        await self._conn.commit()
        user = await self.get_by_id(user_id)
        if user is None:
            raise RuntimeError(f"Failed to load user {user_id} after upsert.")
        return user

    async def get_by_id(self, user_id: int) -> User | None:
        cursor = await self._conn.execute(
            """
            SELECT user_id, username, full_name, language, is_blocked, created_at, updated_at
            FROM users
            WHERE user_id = ?
            """,
            (user_id,),
        )
        row = await cursor.fetchone()
        return _row_to_user(row) if row is not None else None

    async def get_language(self, user_id: int) -> str | None:
        cursor = await self._conn.execute(
            "SELECT language FROM users WHERE user_id = ?",
            (user_id,),
        )
        row = await cursor.fetchone()
        return str(row["language"]) if row is not None else None

    async def set_language(self, user_id: int, language: str) -> None:
        if language not in ("ru", "uz"):
            raise ValueError(f"Unsupported language: {language}")
        await self._conn.execute(
            """
            UPDATE users
            SET language = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (language, user_id),
        )
        await self._conn.commit()

    async def set_blocked(self, user_id: int, is_blocked: bool) -> None:
        await self._conn.execute(
            """
            UPDATE users
            SET is_blocked = ?, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ?
            """,
            (1 if is_blocked else 0, user_id),
        )
        await self._conn.commit()

    async def get_active_after(self, last_user_id: int, limit: int = 100) -> list[User]:
        cursor = await self._conn.execute(
            """
            SELECT user_id, username, full_name, language, is_blocked, created_at, updated_at
            FROM users
            WHERE is_blocked = 0 AND user_id > ?
            ORDER BY user_id ASC
            LIMIT ?
            """,
            (last_user_id, limit),
        )
        rows = await cursor.fetchall()
        return [_row_to_user(row) for row in rows]
