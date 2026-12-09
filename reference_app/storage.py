from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .config import Settings

Row = dict[str, Any]


def stable_id(*parts: str) -> str:
    # Length-delimited encoding avoids delimiter collisions in namespace and opaque ids.
    return str(uuid5(NAMESPACE_URL, "".join(f"{len(p)}:{p}" for p in parts)))


class Database:
    def __init__(self, settings: Settings) -> None:
        self.url = settings.database_url

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[psycopg.AsyncConnection[Row]]:
        async with await psycopg.AsyncConnection.connect(
            self.url, row_factory=dict_row
        ) as connection:
            yield connection

    async def initialize(self) -> None:
        async with self.connect() as conn:
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext('frk-schema-init'))")
            await conn.execute(Path(__file__).with_name("schema.sql").read_text())

    async def rows(self, sql: str, params: tuple[Any, ...] = ()) -> list[Row]:
        async with self.connect() as conn:
            cursor = await conn.execute(sql, params)
            return list(await cursor.fetchall())

    async def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        async with self.connect() as conn:
            await conn.execute(sql, params)

    async def set_config(self, value: Row) -> None:
        await self.execute(
            "INSERT INTO configuration(key,value) VALUES ('runtime',%s) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (Jsonb(value),),
        )

    async def config(self) -> Row:
        rows = await self.rows("SELECT value FROM configuration WHERE key='runtime'")
        return rows[0]["value"] if rows else {}

    async def sync(self, sync_id: str) -> Row:
        rows = await self.rows("SELECT * FROM syncs WHERE id=%s", (sync_id,))
        if not rows:
            raise ValueError(f"unknown sync {sync_id}")
        return rows[0]

    async def stage(self, sync_id: str, payloads: list[Row], cursor: str | None) -> None:
        async with self.connect() as conn:
            job = (
                await (
                    await conn.execute("SELECT * FROM syncs WHERE id=%s FOR UPDATE", (sync_id,))
                ).fetchall()
            )[0]
            for i, payload in enumerate(payloads):
                event_id = stable_id(sync_id, str(job["pages"]), str(i))
                await conn.execute(
                    "INSERT INTO outbox(id,sync_id,payload) VALUES (%s,%s,%s)",
                    (event_id, sync_id, Jsonb(payload)),
                )
            # One transaction owns the outbox page AND the cursor. No Redis dependency here.
            await conn.execute(
                "UPDATE syncs SET pages=pages+1,staged=staged+%s,cursor=%s,status=%s WHERE id=%s",
                (len(payloads), cursor, "retrieving" if cursor else "staged", sync_id),
            )
            await conn.execute(
                "UPDATE syncs SET status='complete',committed=true "
                "WHERE id=%s AND status='staged' AND staged=settled",
                (sync_id,),
            )
