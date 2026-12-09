from __future__ import annotations

import asyncio
from urllib.parse import urljoin, urlsplit

import httpx
from psycopg.types.json import Jsonb

from fhir_reliability.models import digest

from .config import Defects, Settings
from .storage import Database, Row, stable_id


class Ingestor:
    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    async def fetch(self, client: httpx.AsyncClient, url: str, cycle_id: str) -> httpx.Response:
        if urlsplit(url).netloc != urlsplit(self.settings.provider_url).netloc:
            raise ValueError("pagination URL outside the configured source origin")
        for attempt in range(2):
            try:
                response = await client.get(url, headers={"X-FRK-Cycle": cycle_id})
                if response.status_code != 429 and response.status_code < 500:
                    response.raise_for_status()
                    return response
                response.raise_for_status()
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                if isinstance(exc, httpx.HTTPStatusError) and (
                    exc.response.status_code != 429 and exc.response.status_code < 500
                ):
                    raise
                if attempt == 1:
                    raise
                # Bounded backoff; the retry budget is deliberately small for regression tests.
                await asyncio.sleep(0.05)
        raise AssertionError("unreachable")

    async def synchronize(
        self, source: str, patient_id: str, cycle_id: str, initial_url: str
    ) -> Row:
        sync_id = stable_id(source, patient_id, cycle_id)
        # Session advisory lock prevents concurrent retrievers from staging the same page.
        # Transactions used to stage pages stay short and do not span external HTTP requests.
        async with self.db.connect() as lock_conn:
            cursor = await lock_conn.execute(
                "SELECT pg_try_advisory_lock(hashtext(%s)) AS locked", (sync_id,)
            )
            locked = (await cursor.fetchall())[0]["locked"]
            await lock_conn.commit()
            if not locked:
                return await self.db.sync(sync_id)
            try:
                await self.db.execute(
                    "INSERT INTO syncs(id,source,patient_id,cycle_id,cursor) "
                    "VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (sync_id, source, patient_id, cycle_id, initial_url),
                )
                job = await self.db.sync(sync_id)
                if job["status"] in {"complete", "staged", "processing_failed"}:
                    return job
                await self.db.execute(
                    "UPDATE syncs SET status='retrieving' WHERE id=%s", (sync_id,)
                )
                async with httpx.AsyncClient(
                    timeout=1, follow_redirects=False, headers={"X-FRK-Source": source}
                ) as client:
                    patient_response = await self.fetch(
                        client, self.settings.provider_url + f"/fhir/Patient/{patient_id}", cycle_id
                    )
                    patient = patient_response.json()
                    if patient.get("resourceType") != "Patient" or patient.get("id") != patient_id:
                        raise ValueError("provider returned a mismatched Patient")
                    await self.db.execute(
                        "INSERT INTO patients(canonical_id,source,logical_id,raw) "
                        "VALUES (%s,%s,%s,%s) ON CONFLICT(source,logical_id) "
                        "DO UPDATE SET raw=excluded.raw",
                        (
                            stable_id(source, "Patient", patient_id),
                            source,
                            patient_id,
                            Jsonb(patient),
                        ),
                    )
                    config = await self.db.config()
                    defects = Defects.model_validate(config.get("defects", {}))
                    seen: set[str] = set()
                    while job["cursor"]:
                        if len(seen) >= 1000 or job["cursor"] in seen:
                            raise ValueError("pagination loop or maximum page budget exceeded")
                        page_url = job["cursor"]
                        seen.add(page_url)
                        response = await self.fetch(client, page_url, cycle_id)
                        bundle = response.json()
                        if (
                            bundle.get("resourceType") != "Bundle"
                            or bundle.get("type") != "searchset"
                        ):
                            raise ValueError("expected a searchset Bundle")
                        # This is a test-source contract, not standard FHIR version ordering.
                        sequence = int(response.headers["X-FRK-Authority-Sequence"])
                        if sequence < 0:
                            raise ValueError("source authority sequence must be nonnegative")
                        payloads = []
                        for entry in bundle.get("entry", []):
                            if entry.get("search", {}).get("mode", "match") != "match":
                                continue
                            raw = entry["resource"]
                            if raw.get("resourceType") != "Observation" or not raw.get("id"):
                                raise ValueError("only Observation search matches are supported")
                            payloads.append(
                                {
                                    "source": source,
                                    "patient_id": patient_id,
                                    "authority_sequence": sequence,
                                    "raw": raw,
                                    "raw_digest": digest(raw),
                                    "source_url": entry["fullUrl"],
                                }
                            )
                        next_links = [
                            link["url"]
                            for link in bundle.get("link", [])
                            if link["relation"] == "next"
                        ]
                        if len(next_links) > 1:
                            raise ValueError("ambiguous next links")
                        next_url = urljoin(page_url, next_links[0]) if next_links else None
                        if defects.omit_page:
                            next_url = None
                        await self.db.stage(sync_id, payloads, next_url)
                        job = await self.db.sync(sync_id)
            except Exception as exc:
                await self.db.execute(
                    "UPDATE syncs SET status='failed',failures=failures+1,last_error=%s "
                    "WHERE id=%s AND status != 'complete'",
                    (str(exc), sync_id),
                )
                # Caller sees durable failed state and resumes the same cursor on next trigger.
            finally:
                await lock_conn.execute("SELECT pg_advisory_unlock(hashtext(%s))", (sync_id,))
            return await self.db.sync(sync_id)
