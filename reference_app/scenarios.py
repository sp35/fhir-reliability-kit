"""Checked-in, synthetic five-case corpus and independent golden values."""

import json
from pathlib import Path

from fhir_reliability.models import (
    Classification,
    Cycle,
    ExpectedRecord,
    Identity,
    MutationManifest,
    Scenario,
)
from fhir_reliability.mutations import DelayedVersion, DuplicateReplay, InterruptedRetrieval

from .config import Defects

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "urn:frk:synthetic:provider-a"


def corpus(seed: int = 42) -> dict[str, Scenario]:
    fixture = ROOT / "fixtures/synthetic-patients.json"
    initial = Scenario.from_bundle(fixture, source=SOURCE, scenario_id="initial")
    initial.seed = seed
    golden = json.loads((ROOT / "fixtures/golden-quantities.json").read_text())
    all_raw = {r["id"]: r for c in initial.cycles for r in c.resources}

    def build(case: str, ids: list[str]) -> Scenario:
        result = initial.model_copy(deep=True)
        result.id = case
        result.cycles = []
        result.expected = []
        for patient in result.patients:
            patient_id = patient.resource["id"]
            resources = [
                all_raw[id]
                for id in ids
                if all_raw[id]["subject"]["reference"] == f"Patient/{patient_id}"
            ]
            if resources:
                result.cycles.append(
                    Cycle(
                        id="initial-" + patient_id,
                        source=SOURCE,
                        patient_id=patient_id,
                        resources=resources,
                        authority_sequence=1,
                        page_size=2,
                    )
                )
            for raw in resources:
                value, unit, disposition = golden[raw["id"]]
                result.expected.append(
                    ExpectedRecord(
                        identity=Identity(
                            source=SOURCE, resource_type="Observation", logical_id=raw["id"]
                        ),
                        patient=patient.identity,
                        version=raw["meta"]["versionId"],
                        authority_sequence=1,
                        raw=raw,
                        normalized_value=value,
                        normalized_unit=unit,
                        disposition=disposition,
                    )
                )
        result.policies.update(
            {
                "identity": "(source namespace, resource type, logical id); "
                "identifiers do not merge patients",
                "authority": "explicit per-source sequence; "
                "opaque FHIR version id is used only for equality",
                "quantity": "LOINC 29463-7, UCUM g * 0.001 or kg * 1 -> kg; "
                "other quantities quarantined",
                "status": "final/amended/corrected body mass available; other statuses quarantined",
                "checkpoint": "retrieval cursor after SQL outbox staging; "
                "completion after all events settle",
            }
        )
        return result

    a = InterruptedRetrieval("initial-patient-a").apply(
        build("A-interrupted-sync", ["obs-1", "obs-2", "obs-3", "obs-5"])
    )
    a = DuplicateReplay("initial-patient-a").apply(a)
    b = build("B-out-of-order-updates", ["obs-1"])
    corrected_path = ROOT / "fixtures/corrected-observation.json"
    corrected = (
        Scenario.from_bundle(corrected_path, source=SOURCE, scenario_id="corrected")
        .cycles[0]
        .resources[0]
    )
    b.clean_fixtures.append(str(corrected_path))
    b.cycles.append(
        Cycle(
            id="correction-patient-a",
            source=SOURCE,
            patient_id="patient-a",
            resources=[corrected],
            authority_sequence=2,
            group=1,
        )
    )
    b.expected[0] = b.expected[0].model_copy(
        update={
            "raw": corrected,
            "version": "a1",
            "authority_sequence": 2,
            "normalized_value": "72",
        }
    )
    b = DelayedVersion("initial-patient-a").apply(b)
    c = build("C-patient-isolation", ["obs-1", "obs-b"])
    d = DuplicateReplay("initial-patient-a").apply(build("D-duplicate-replay", ["obs-1", "obs-2"]))
    e = build("E-quantity-normalization", ["obs-1", "obs-3", "obs-4"])
    return {"A": a, "B": b, "C": c, "D": d, "E": e}


DEFECTS = {
    "A": (Defects(omit_page=True), "correct-checkpoints"),
    "B": (Defects(stale_overwrite=True), "authoritative-version-preserved"),
    "C": (Defects(patient_join=True), "patient-isolation"),
    "D": (Defects(code_dedup=True), "complete-ingestion"),
    "E": (Defects(quantity_factor=True), "configured-quantity-normalization"),
}


def with_defect(scenario: Scenario, key: str) -> Scenario:
    result = scenario.model_copy(deep=True)
    defects, expected_check = DEFECTS[key]
    result.mutations.append(
        MutationManifest(
            name=f"reference-defect-{key}",
            seed=result.seed,
            description="Explicitly seeded reference application defect (not a FHIR data mutation)",
            preconditions="ReferenceAdapter configured with the corresponding opt-in Defects model",
            expected_effect=f"Application assertion {expected_check} fails",
            classification=Classification.DOMAIN if key == "E" else Classification.APPLICATION,
            evidence={
                "A": ["https://github.com/hapifhir/hapi-fhir/issues/4638"],
                "B": ["https://github.com/openemr/openemr/issues/12378"],
                "C": [],
                "D": ["https://github.com/hapifhir/hapi-fhir/issues/2653"],
                "E": ["https://github.com/aehrc/pathling/issues/2504"],
            }[key],
            parameters={"target_defects": defects.model_dump()},
        )
    )
    return result
