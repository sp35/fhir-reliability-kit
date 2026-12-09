import asyncio
from pathlib import Path

import httpx
import pytest
from redis.asyncio import Redis

from fhir_reliability.invariants import DEFAULT_INVARIANTS
from fhir_reliability.models import Identity
from fhir_reliability.provider import WireMockProvider
from fhir_reliability.runner import ScenarioRunner
from reference_app.adapter import ReferenceAdapter
from reference_app.config import Settings
from reference_app.scenarios import DEFECTS, corpus, with_defect
from reference_app.storage import Database
from reference_app.worker import Worker

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def test_identical_resource_ids_in_independent_sources_and_urn_subjects(system):
    scenario = corpus()["C"]
    other_source = "urn:frk:synthetic:provider-b"
    patient = scenario.patients[0].model_copy(deep=True)
    patient.source = other_source
    scenario.patients.append(patient)
    cycle = scenario.cycles[0].model_copy(deep=True)
    cycle.id = "other-source-patient-a"
    cycle.source = other_source
    urn = "urn:uuid:other-source-patient-a"
    cycle.resources[0]["subject"]["reference"] = urn
    scenario.policies["reference_aliases"][urn] = "Patient/patient-a"
    scenario.cycles.append(cycle)
    expected = scenario.expected[0].model_copy(deep=True)
    expected.identity = Identity(
        source=other_source, resource_type="Observation", logical_id="obs-1"
    )
    expected.patient = patient.identity
    expected.raw = cycle.resources[0]
    scenario.expected.append(expected)
    system.start_worker()
    report = await ScenarioRunner(WireMockProvider(system.infrastructure["provider_url"])).execute(
        scenario, ReferenceAdapter(system.app_url)
    )
    assert report.passed, report.model_dump_json()
    assert report.observed is not None
    assert len(report.observed.persisted) == 3
    assert len({r.canonical_id for r in report.observed.persisted}) == 3


@pytest.mark.parametrize("key", list("ABCDE"))
@pytest.mark.parametrize("defective", [False, True], ids=["clean", "seeded-defect"])
async def test_actual_pipeline_detects_each_defect(system, key, defective):
    scenario = corpus()[key]
    if defective:
        scenario = with_defect(scenario, key)
    system.start_worker()
    adapter = ReferenceAdapter(system.app_url, defects=DEFECTS[key][0] if defective else None)
    report = await ScenarioRunner(WireMockProvider(system.infrastructure["provider_url"])).execute(
        scenario,
        adapter,
        report_path=Path(f"reports/integration/{key}-{'defective' if defective else 'clean'}.json"),
    )
    assert report.execution_error is None, report.execution_error
    if defective:
        assert not report.passed
        assert DEFECTS[key][1] in {c.name for c in report.checks if not c.passed}
    else:
        assert report.passed, [c.model_dump() for c in report.checks if not c.passed]
    if key == "E" and not defective:
        async with httpx.AsyncClient() as client:
            records = (
                await client.get(
                    system.app_url + "/records/patient-a",
                    params={"source": scenario.patients[0].source},
                )
            ).json()
            quarantined = (
                await client.get(
                    system.app_url + "/quarantine/patient-a",
                    params={"source": scenario.patients[0].source},
                )
            ).json()
        assert {r["logical_id"] for r in records} == {"obs-1", "obs-3"}
        assert [r["logical_id"] for r in quarantined] == ["obs-4"]


async def test_durable_resume_without_worker_and_pending_event_reclamation(system):
    # The same real path, with a stopped consumer and an API process restart.
    scenario = corpus()["A"]
    provider = WireMockProvider(system.infrastructure["provider_url"])
    adapter = ReferenceAdapter(system.app_url)
    await provider.configure(scenario)
    await adapter.initialize(scenario, provider.base_url)
    cycle = scenario.cycles[0]
    interrupted = await adapter.synchronize(cycle)
    assert interrupted.status == "failed"
    assert interrupted.pages == 1 and interrupted.staged == 2 and interrupted.settled == 0
    assert interrupted.cursor and "/fhir/pages/" in interrupted.cursor
    assert not interrupted.committed
    system.restart_api()
    resumed = await adapter.synchronize(cycle)
    assert resumed.pages == 2 and resumed.staged == 4 and resumed.settled == 0
    assert resumed.status == "staged" and not resumed.committed
    settings = Settings(
        database_url=system.infrastructure["database_url"],
        redis_url=system.infrastructure["redis_url"],
    )
    db = Database(settings)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        await redis.xgroup_create(settings.stream, settings.group, id="0", mkstream=True)
        event = (await db.rows("SELECT id FROM outbox ORDER BY ingested_at LIMIT 1"))[0]
        await redis.xadd(settings.stream, {"event_id": str(event["id"])})
        # Simulate XADD before publisher acknowledgement and delivery to a dead consumer.
        pending = await redis.xreadgroup(
            settings.group, "dead-consumer", {settings.stream: ">"}, count=1
        )
        assert pending
        system.start_worker()
        await adapter.wait_for_completion(cycle, 10)
        replay = scenario.cycles[1]
        await adapter.synchronize(replay)
        await adapter.wait_for_completion(replay, 10)
        snapshot = await adapter.snapshot(scenario)
        assert all(i.evaluate(scenario, snapshot).passed for i in DEFAULT_INVARIANTS)
        # All SQL side effects occurred once despite repeated broker messages.
        assert all(s.staged == s.settled for s in snapshot.syncs)
        deadline = asyncio.get_running_loop().time() + 5
        while (await redis.xpending(settings.stream, settings.group))["pending"]:
            assert asyncio.get_running_loop().time() < deadline
            await asyncio.sleep(0.025)
    finally:
        await redis.aclose()


async def test_sql_commit_before_ack_is_idempotent_on_reclaimed_delivery(system):
    scenario = corpus()["D"]
    provider = WireMockProvider(system.infrastructure["provider_url"])
    adapter = ReferenceAdapter(system.app_url)
    await provider.configure(scenario)
    await adapter.initialize(scenario, provider.base_url)
    cycle = scenario.cycles[0]
    await adapter.synchronize(cycle)
    settings = Settings(
        database_url=system.infrastructure["database_url"],
        redis_url=system.infrastructure["redis_url"],
    )
    db = Database(settings)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        worker = Worker(db, settings, redis)
        await worker.setup()
        await worker.publish()
        delivered = await redis.xreadgroup(
            settings.group, "crashed-before-ack", {settings.stream: ">"}, count=1
        )
        fields = delivered[0][1][0][1]
        await worker.process(fields["event_id"])
        assert (await redis.xpending(settings.stream, settings.group))["pending"] == 1
        system.start_worker()
        await adapter.wait_for_completion(cycle, 10)
        async with httpx.AsyncClient() as client:
            inspection = (await client.get(system.app_url + "/test/inspection")).json()
        assert len(inspection["records"]) == 2
        assert len(inspection["versions"]) == 2
        assert inspection["syncs"][0]["staged"] == inspection["syncs"][0]["settled"] == 2
    finally:
        await redis.aclose()
