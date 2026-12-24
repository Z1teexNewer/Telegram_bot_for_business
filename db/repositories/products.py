from __future__ import annotations

from dataclasses import dataclass

import aiosqlite

from db.database import Database


@dataclass(frozen=True, slots=True)
class Product:
    id: int
    external_id: str
    name_ru: str
    name_uz: str
    description_ru: str
    description_uz: str
    price: int
    currency: str
    is_active: bool
    updated_at: str

    def name_for(self, lang: str) -> str:
        if lang == "uz" and self.name_uz:
            return self.name_uz
        return self.name_ru or self.name_uz

    def description_for(self, lang: str) -> str:
        if lang == "uz" and self.description_uz:
            return self.description_uz
        return self.description_ru or self.description_uz


def _row_to_product(row: aiosqlite.Row) -> Product:
    return Product(
        id=row["id"],
        external_id=row["external_id"],
        name_ru=row["name_ru"],
        name_uz=row["name_uz"],
        description_ru=row["description_ru"],
        description_uz=row["description_uz"],
        price=row["price"],
        currency=row["currency"],
        is_active=bool(row["is_active"]),
        updated_at=row["updated_at"],
    )


class ProductsRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    async def count_active(self) -> int:
        async with self._db.session() as conn:
            async with conn.execute(
                "SELECT COUNT(*) FROM products WHERE is_active = 1"
            ) as cursor:
                row = await cursor.fetchone()
        return int(row[0]) if row is not None else 0

    async def list_active(self, limit: int = 5, offset: int = 0) -> list[Product]:
        async with self._db.session() as conn:
            async with conn.execute(
                """
                SELECT id, external_id, name_ru, name_uz, description_ru, description_uz,
                       price, currency, is_active, updated_at
                FROM products
                WHERE is_active = 1
                ORDER BY id ASC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ) as cursor:
                rows = await cursor.fetchall()
        return [_row_to_product(row) for row in rows]

    async def get_active_by_id(self, product_id: int) -> Product | None:
        async with self._db.session() as conn:
            async with conn.execute(
                """
                SELECT id, external_id, name_ru, name_uz, description_ru, description_uz,
                       price, currency, is_active, updated_at
                FROM products
                WHERE id = ? AND is_active = 1
                """,
                (product_id,),
            ) as cursor:
                row = await cursor.fetchone()
        return _row_to_product(row) if row is not None else None
