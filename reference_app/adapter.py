"""Reference schema translation lives outside the reusable toolkit."""

import asyncio
from time import monotonic

import httpx

from fhir_reliability.models import (
    Cycle,
    Identity,
    ObservedRecord,
    Scenario,
    Snapshot,
    SyncFact,
    VersionFact,
)
from fhir_reliability.provider import first_url

from .config import Defects
from .storage import Row


def sync_fact(row: Row) -> SyncFact:
    return SyncFact.model_validate({key: row[key] for key in SyncFact.model_fields})


def record_fact(row: Row, *, requested_patient: str | None = None) -> ObservedRecord:
    return ObservedRecord(
        identity=Identity(
            source=row["source"], resource_type=row["resource_type"], logical_id=row["logical_id"]
        ),
        # A downstream API may return a row whose own patient field disagrees with the
        # requested patient. Record the consumption boundary so the oracle sees that leak.
        patient=Identity(
            source=row["source"],
            resource_type="Patient",
            logical_id=requested_patient or row["patient_id"],
        ),
        canonical_id=str(row["canonical_id"]),
        version=row["version"],
        authority_sequence=row["authority_sequence"],
        raw=row["raw"],
        source_url=row["source_url"],
        raw_digest=row["raw_digest"],
        normalized_value=row["normalized_value"],
        normalized_unit=row["normalized_unit"],
        disposition=row["disposition"],
        ingested_at=str(row["ingested_at"]),
        processed_at=str(row["processed_at"]),
    )


class ReferenceAdapter:
    def __init__(
        self, app_url: str, *, provider_url: str | None = None, defects: Defects | None = None
    ) -> None:
        self.app_url = app_url.rstrip("/")
        # The app may see a different provider URL from within a Compose network.
        self.provider_url = provider_url
        self.defects = defects or Defects()
        self.scenario: Scenario | None = None

    async def initialize(self, scenario: Scenario, provider_url: str) -> None:
        self.scenario = scenario
        self.provider_url = self.provider_url or provider_url
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                self.app_url + "/test/reset",
                json={
                    "defects": self.defects.model_dump(),
                    "reference_aliases": scenario.policies.get("reference_aliases", {}),
                },
            )
            response.raise_for_status()

    async def reset(self) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            (await client.post(self.app_url + "/test/reset", json={})).raise_for_status()

    async def synchronize(self, cycle: Cycle) -> SyncFact:
        if self.provider_url is None:
            raise ValueError("initialize adapter first")
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                self.app_url + "/sync",
                json={
                    "source": cycle.source,
                    "patient_id": cycle.patient_id,
                    "cycle_id": cycle.id,
                    "initial_url": first_url(self.provider_url, cycle),
                },
            )
            response.raise_for_status()
            return sync_fact(response.json())

    async def wait_for_completion(self, cycle: Cycle, timeout: float) -> None:  # noqa: ASYNC109
        deadline = monotonic() + timeout
        async with httpx.AsyncClient(timeout=min(timeout, 5)) as client:
            while monotonic() < deadline:
                response = await client.get(
                    self.app_url + "/sync",
                    params={
                        "source": cycle.source,
                        "patient_id": cycle.patient_id,
                        "cycle_id": cycle.id,
                    },
                )
                response.raise_for_status()
                fact = sync_fact(response.json())
                if fact.status == "complete" and fact.committed:
                    return
                if fact.status in {"failed", "processing_failed"}:
                    raise RuntimeError(f"{cycle.id}: {fact.model_dump_json()}")
                await asyncio.sleep(0.025)
        raise TimeoutError(
            f"completion deadline for {cycle.id}; last state: {fact.model_dump_json()}"
        )

    async def snapshot(self, scenario: Scenario) -> Snapshot:
        async with httpx.AsyncClient(timeout=10) as client:
            inspection = await client.get(self.app_url + "/test/inspection")
            inspection.raise_for_status()
            data = inspection.json()
            api: list[ObservedRecord] = []
            for patient in scenario.patients:
                patient_id = patient.resource["id"]
                for endpoint in ("records", "quarantine"):
                    response = await client.get(
                        self.app_url + f"/{endpoint}/{patient_id}",
                        params={"source": patient.source},
                    )
                    response.raise_for_status()
                    api.extend(
                        record_fact(r, requested_patient=patient_id) for r in response.json()
                    )
        versions = [
            VersionFact(
                identity=Identity(
                    source=r["source"], resource_type=r["resource_type"], logical_id=r["logical_id"]
                ),
                version=r["version"],
                patient=Identity(
                    source=r["source"], resource_type="Patient", logical_id=r["patient_id"]
                ),
                raw_digest=r["raw_digest"],
            )
            for r in data["versions"]
        ]
        return Snapshot(
            persisted=[record_fact(r) for r in data["records"]],
            api=api,
            versions=versions,
            syncs=[sync_fact(r) for r in data["syncs"]],
        )
