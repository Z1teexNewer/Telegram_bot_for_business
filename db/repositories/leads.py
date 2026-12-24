from __future__ import annotations

from dataclasses import dataclass

import aiosqlite

from db.database import Database


@dataclass(frozen=True, slots=True)
class Lead:
    id: int
    user_id: int
    product_id: int | None
    name: str
    phone: str
    task: str
    budget: str
    attachment_file_id: str | None
    attachment_type: str | None
    comment: str
    status: str
    sheets_sync_status: str
    sheets_retry_count: int
    sheets_last_error: str | None
    sheets_synced_at: str | None
    created_at: str


def _row_to_lead(row: aiosqlite.Row) -> Lead:
    return Lead(
        id=row["id"],
        user_id=row["user_id"],
        product_id=row["product_id"],
        name=row["name"],
        phone=row["phone"],
        task=row["task"],
        budget=row["budget"],
        attachment_file_id=row["attachment_file_id"],
        attachment_type=row["attachment_type"],
        comment=row["comment"],
        status=row["status"],
        sheets_sync_status=row["sheets_sync_status"],
        sheets_retry_count=row["sheets_retry_count"],
        sheets_last_error=row["sheets_last_error"],
        sheets_synced_at=row["sheets_synced_at"],
        created_at=row["created_at"],
    )


class LeadsRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def create(
        self,
        *,
        user_id: int,
        name: str,
        phone: str,
        task: str,
        budget: str,
        attachment_file_id: str | None = None,
        attachment_type: str | None = None,
        comment: str = "",
        product_id: int | None = None,
    ) -> Lead:
        async with self._db.session() as conn:
            async with conn.execute(
                """
                INSERT INTO leads (
                    user_id, product_id, name, phone, task, budget,
                    attachment_file_id, attachment_type, comment,
                    status, sheets_sync_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', 'pending')
                """,
                (
                    user_id,
                    product_id,
                    name,
                    phone,
                    task,
                    budget,
                    attachment_file_id,
                    attachment_type,
                    comment,
                ),
            ) as cursor:
                lead_id = int(cursor.lastrowid)
            await conn.commit()

            async with conn.execute(
                """
                SELECT id, user_id, product_id, name, phone, task, budget,
                       attachment_file_id, attachment_type, comment, status,
                       sheets_sync_status, sheets_retry_count, sheets_last_error,
                       sheets_synced_at, created_at
                FROM leads
                WHERE id = ?
                """,
                (lead_id,),
            ) as cursor:
                row = await cursor.fetchone()

        if row is None:
            raise RuntimeError(f"Failed to load lead {lead_id} after insert.")
        return _row_to_lead(row)

    async def get_by_id(self, lead_id: int) -> Lead | None:
        async with self._db.session() as conn:
            async with conn.execute(
                """
                SELECT id, user_id, product_id, name, phone, task, budget,
                       attachment_file_id, attachment_type, comment, status,
                       sheets_sync_status, sheets_retry_count, sheets_last_error,
                       sheets_synced_at, created_at
                FROM leads
                WHERE id = ?
                """,
                (lead_id,),
            ) as cursor:
                row = await cursor.fetchone()
        return _row_to_lead(row) if row is not None else None
