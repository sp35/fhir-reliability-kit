from __future__ import annotations

import asyncio
import logging
from typing import Any
from uuid import uuid4

from psycopg.types.json import Jsonb
from redis.asyncio import Redis
from redis.exceptions import ResponseError

from .config import Defects, Settings
from .normalization import normalize
from .storage import Database, stable_id

logger = logging.getLogger(__name__)


class Worker:
    def __init__(self, db: Database, settings: Settings, redis: Redis) -> None:
        self.db, self.settings, self.redis = db, settings, redis
        self.consumer = "worker-" + str(uuid4())

    async def setup(self) -> None:
        await self.db.initialize()
        try:
            await self.redis.xgroup_create(
                self.settings.stream, self.settings.group, id="0", mkstream=True
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def publish(self) -> None:
        # XADD and SQL acknowledgement cannot be atomic. A crash between them causes replay,
        # which is safe because the outbox id is the worker's idempotency key.
        rows = await self.db.rows(
            "SELECT id FROM outbox WHERE NOT published ORDER BY ingested_at LIMIT 100"
        )
        for row in rows:
            await self.redis.xadd(self.settings.stream, {"event_id": str(row["id"])})
            await self.db.execute("UPDATE outbox SET published=true WHERE id=%s", (row["id"],))

    async def process(self, event_id: str) -> None:
        config = await self.db.config()
        defects = Defects.model_validate(config.get("defects", {}))
        async with self.db.connect() as conn:
            rows = await (
                await conn.execute("SELECT * FROM outbox WHERE id=%s FOR UPDATE", (event_id,))
            ).fetchall()
            if not rows:
                raise ValueError("unknown event")
            event = rows[0]
            if event["settled"]:
                return
            payload, raw = event["payload"], event["payload"]["raw"]
            source, patient_id = payload["source"], payload["patient_id"]
            resource_type, logical_id = raw["resourceType"], raw["id"]
            version = raw.get("meta", {}).get("versionId")
            if not version:
                raise ValueError("reference source contract requires an opaque meta.versionId")
            reference = raw.get("subject", {}).get("reference", "")
            resolved = config.get("reference_aliases", {}).get(reference, reference)
            if resolved not in {
                f"Patient/{patient_id}",
                f"{self.settings.provider_url}/fhir/Patient/{patient_id}",
            }:
                raise ValueError(f"source Patient association mismatch: {reference}")
            # Protect the version ledger as well as the canonical projection across workers.
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (stable_id(source, resource_type, logical_id),),
            )
            history = await (
                await conn.execute(
                    "SELECT raw_digest FROM raw_versions WHERE source=%s AND resource_type=%s "
                    "AND logical_id=%s AND version=%s",
                    (source, resource_type, logical_id, version),
                )
            ).fetchall()
            if history and history[0]["raw_digest"] != payload["raw_digest"]:
                raise ValueError("same source identity and version has conflicting bytes")
            await conn.execute(
                "INSERT INTO raw_versions(source,resource_type,logical_id,version,"
                "patient_id,raw,raw_digest) VALUES (%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT DO NOTHING",
                (
                    source,
                    resource_type,
                    logical_id,
                    version,
                    patient_id,
                    Jsonb(raw),
                    payload["raw_digest"],
                ),
            )
            if defects.patient_join:
                # Seeded defect: identifier value without namespace is treated as patient identity.
                patient_rows = await (
                    await conn.execute(
                        "SELECT logical_id,raw FROM patients WHERE source=%s ORDER BY logical_id",
                        (source,),
                    )
                ).fetchall()
                own = next(p for p in patient_rows if p["logical_id"] == patient_id)
                value = own["raw"].get("identifier", [{}])[0].get("value")
                patient_id = next(
                    p["logical_id"]
                    for p in patient_rows
                    if p["raw"].get("identifier", [{}])[0].get("value") == value
                )
            canonical_logical_id = (
                raw["code"]["coding"][0]["code"] if defects.code_dedup else logical_id
            )
            normalized_value, normalized_unit, disposition = normalize(raw, defects)
            sequence = payload["authority_sequence"]
            # Serializes different event deliveries for the same logical source resource.
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (stable_id(source, resource_type, canonical_logical_id),),
            )
            current = await (
                await conn.execute(
                    "SELECT version,authority_sequence FROM canonical_records "
                    "WHERE source=%s AND resource_type=%s AND logical_id=%s",
                    (source, resource_type, canonical_logical_id),
                )
            ).fetchall()
            if (
                current
                and sequence == current[0]["authority_sequence"]
                and version != current[0]["version"]
                and not defects.code_dedup
            ):
                raise ValueError("ambiguous source authority: same sequence, different versions")
            if (
                not current
                or sequence > current[0]["authority_sequence"]
                or defects.stale_overwrite
            ):
                await conn.execute(
                    "INSERT INTO canonical_records(canonical_id,source,resource_type,logical_id,"
                    "patient_id,version,authority_sequence,raw,raw_digest,source_url,normalized_value,"
                    "normalized_unit,disposition,ingested_at) VALUES "
                    "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT(source,resource_type,logical_id) DO UPDATE SET "
                    "patient_id=excluded.patient_id,version=excluded.version,"
                    "authority_sequence=excluded.authority_sequence,raw=excluded.raw,"
                    "raw_digest=excluded.raw_digest,source_url=excluded.source_url,"
                    "normalized_value=excluded.normalized_value,normalized_unit=excluded.normalized_unit,"
                    "disposition=excluded.disposition,ingested_at=excluded.ingested_at,processed_at=now()",
                    (
                        stable_id(source, resource_type, canonical_logical_id),
                        source,
                        resource_type,
                        canonical_logical_id,
                        patient_id,
                        version,
                        sequence,
                        Jsonb(raw),
                        payload["raw_digest"],
                        "" if defects.lost_provenance else payload["source_url"],
                        normalized_value,
                        normalized_unit,
                        disposition,
                        event["ingested_at"],
                    ),
                )
            await conn.execute("UPDATE outbox SET settled=true WHERE id=%s", (event_id,))
            await conn.execute(
                "UPDATE syncs SET settled=settled+1 WHERE id=%s", (event["sync_id"],)
            )
            await conn.execute(
                "UPDATE syncs SET status='complete',committed=true "
                "WHERE id=%s AND status='staged' AND settled=staged",
                (event["sync_id"],),
            )
            # SQL commits before Redis ACK. A crash before ACK safely repeats this ledger check.

    async def consume(self, message_id: str, fields: dict[str, Any]) -> None:
        event_id = fields["event_id"]
        try:
            await self.process(event_id)
        except Exception as exc:
            logger.exception("event processing failed: %s", event_id)
            await self.db.execute(
                "UPDATE outbox SET attempts=attempts+1,last_error=%s WHERE id=%s",
                (str(exc), event_id),
            )
            await self.db.execute(
                "UPDATE syncs SET status='processing_failed',last_error=%s WHERE id IN "
                "(SELECT sync_id FROM outbox WHERE id=%s AND attempts>=5)",
                (str(exc), event_id),
            )
            return
        await self.redis.xack(self.settings.stream, self.settings.group, message_id)

    async def tick(self) -> None:
        await self.publish()
        reclaimed = await self.redis.xautoclaim(
            self.settings.stream, self.settings.group, self.consumer, min_idle_time=500, count=100
        )
        for message_id, fields in reclaimed[1]:
            await self.consume(message_id, fields)
        messages = await self.redis.xreadgroup(
            self.settings.group, self.consumer, {self.settings.stream: ">"}, count=100, block=100
        )
        for _, batch in messages:
            for message_id, fields in batch:
                await self.consume(message_id, fields)

    async def run(self) -> None:
        await self.setup()
        while True:
            try:
                await self.tick()
            except ResponseError as exc:
                if "NOGROUP" not in str(exc):
                    raise
                await self.setup()


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await Worker(Database(settings), settings, redis).run()
    finally:
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(main())
