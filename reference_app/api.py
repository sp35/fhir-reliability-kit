from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from redis.asyncio import Redis

from .config import Defects, Settings
from .ingestion import Ingestor
from .storage import Database, Row, stable_id

settings = Settings()
db = Database(settings)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await db.initialize()
    yield


app = FastAPI(title="Synthetic Health Records reference application", lifespan=lifespan)


class SyncRequest(BaseModel):
    source: str
    patient_id: str
    cycle_id: str
    initial_url: str


class TestConfiguration(BaseModel):
    defects: Defects = Field(default_factory=Defects)
    reference_aliases: dict[str, str] = Field(default_factory=dict)


@app.get("/health")
async def health() -> dict[str, str]:
    await db.rows("SELECT 1")
    return {"status": "ok"}


@app.post("/sync")
async def sync(request: SyncRequest) -> Row:
    return await Ingestor(db, settings).synchronize(
        request.source, request.patient_id, request.cycle_id, request.initial_url
    )


@app.get("/sync")
async def sync_status(source: str, patient_id: str, cycle_id: str) -> Row:
    return await db.sync(stable_id(source, patient_id, cycle_id))


@app.get("/records/{patient_id}")
async def records(patient_id: str, source: str) -> list[Row]:
    return await db.rows(
        "SELECT * FROM canonical_records WHERE source=%s AND patient_id=%s "
        "AND disposition='available' ORDER BY logical_id",
        (source, patient_id),
    )


@app.get("/quarantine/{patient_id}")
async def quarantine(patient_id: str, source: str) -> list[Row]:
    return await db.rows(
        "SELECT * FROM canonical_records WHERE source=%s AND patient_id=%s "
        "AND disposition='quarantined' ORDER BY logical_id",
        (source, patient_id),
    )


def require_test_control() -> None:
    if not settings.test_control:
        raise HTTPException(status_code=404, detail="test control disabled")


@app.post("/test/reset")
async def reset(configuration: TestConfiguration) -> dict[str, str]:
    require_test_control()
    active = await db.rows(
        "SELECT id FROM syncs WHERE status NOT IN ('complete','processing_failed','failed')"
    )
    if active:
        raise HTTPException(status_code=409, detail="wait for active synchronization before reset")
    await db.execute("TRUNCATE outbox,raw_versions,canonical_records,syncs,patients,configuration")
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await redis.delete(settings.stream)
    finally:
        await redis.aclose()
    await db.set_config(configuration.model_dump())
    return {"status": "reset"}


@app.get("/test/inspection")
async def inspection() -> dict[str, Any]:
    require_test_control()
    return {
        "records": await db.rows("SELECT * FROM canonical_records ORDER BY source,logical_id"),
        "versions": await db.rows("SELECT * FROM raw_versions ORDER BY source,logical_id,version"),
        "syncs": await db.rows("SELECT * FROM syncs ORDER BY cycle_id"),
        "events": await db.rows(
            "SELECT id,sync_id,published,settled,attempts,last_error FROM outbox"
        ),
    }
