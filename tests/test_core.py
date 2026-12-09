import json

import pytest

from fhir_reliability.invariants import (
    AuthoritativeVersionPreserved,
    NoDuplicateSourceIdentities,
    PatientIsolation,
)
from fhir_reliability.models import (
    Identity,
    ObservedRecord,
    Scenario,
    Snapshot,
    VersionFact,
    digest,
)
from fhir_reliability.mutations import DelayedVersion, DuplicateReplay, InterruptedRetrieval
from fhir_reliability.provider import wiremock_mappings
from reference_app.scenarios import corpus


def test_reproducible_mutations_leave_input_untouched():
    original = corpus()["C"]
    before = original.fingerprint()
    one = DuplicateReplay("initial-patient-a").apply(original)
    two = DuplicateReplay("initial-patient-a").apply(original)
    assert one.fingerprint() == two.fingerprint()
    assert wiremock_mappings(one, "http://provider") == wiremock_mappings(two, "http://provider")
    assert original.fingerprint() == before
    assert (
        original.model_copy(
            update={"clean_fixtures": ["/another/machine/fixture.json"]}
        ).fingerprint()
        == before
    )
    assert one.fingerprint() != before
    assert corpus(seed=7)["A"].fingerprint() != corpus(seed=42)["A"].fingerprint()


def test_fault_and_delayed_version_require_real_preconditions():
    scenario = corpus()["C"]
    with pytest.raises(ValueError, match="page must exist"):
        InterruptedRetrieval("initial-patient-a").apply(scenario)
    with pytest.raises(ValueError, match="authoritative newer"):
        DelayedVersion("initial-patient-a").apply(scenario)
    replay = DuplicateReplay("initial-patient-a").apply(scenario)
    with pytest.raises(ValueError, match="unique"):
        DuplicateReplay("initial-patient-a").apply(replay)


def test_synthea_urn_references_resolve_without_rewriting_raw(tmp_path):
    path = tmp_path / "bundle.json"
    observation = {
        "resourceType": "Observation",
        "id": "obs",
        "subject": {"reference": "urn:uuid:p"},
    }
    path.write_text(
        json.dumps(
            {
                "resourceType": "Bundle",
                "type": "collection",
                "entry": [
                    {"fullUrl": "urn:uuid:p", "resource": {"resourceType": "Patient", "id": "p"}},
                    {"fullUrl": "urn:uuid:o", "resource": observation},
                ],
            }
        )
    )
    scenario = Scenario.from_bundle(path, source="server", scenario_id="synthea-import")
    assert scenario.cycles[0].resources == [observation]
    assert scenario.policies["reference_aliases"]["urn:uuid:p"] == "Patient/p"


def observed(expected):
    return ObservedRecord(
        identity=expected.identity,
        patient=expected.patient,
        canonical_id="canonical",
        version=expected.version,
        authority_sequence=expected.authority_sequence,
        raw=expected.raw,
        raw_digest=digest(expected.raw),
        source_url="http://source",
        normalized_value=expected.normalized_value,
        normalized_unit=expected.normalized_unit,
        disposition=expected.disposition,
        ingested_at="2025-01-01",
        processed_at="2025-01-01",
    )


def test_oracles_detect_api_only_patient_leak_and_duplicates():
    scenario = corpus()["C"]
    a, b = [observed(e) for e in scenario.expected]
    snapshot = Snapshot(
        persisted=[a, b],
        api=[a, b.model_copy(update={"patient": a.patient})],
        versions=[],
        syncs=[],
    )
    check = PatientIsolation().evaluate(scenario, snapshot)
    assert not check.passed
    assert check.diagnostics["leaks"][0]["layer"] == "api"
    snapshot.api = [a, a, b]
    assert not NoDuplicateSourceIdentities().evaluate(scenario, snapshot).passed


def test_same_id_in_distinct_servers_or_resource_types_is_not_a_duplicate():
    scenario = corpus()["C"]
    a = observed(scenario.expected[0])
    other = a.model_copy(
        update={
            "identity": Identity(
                source="another-server",
                resource_type="Observation",
                logical_id=a.identity.logical_id,
            )
        }
    )
    other_type = a.model_copy(
        update={
            "identity": Identity(
                source=a.identity.source,
                resource_type="Condition",
                logical_id=a.identity.logical_id,
            )
        }
    )
    snapshot = Snapshot(persisted=[a, other, other_type], api=[], versions=[], syncs=[])
    assert NoDuplicateSourceIdentities().evaluate(scenario, snapshot).passed


def test_authority_oracle_compares_opaque_versions_by_equality():
    scenario = corpus()["B"]
    record = observed(scenario.expected[0])
    versions = [
        VersionFact(
            identity=record.identity,
            patient=record.patient,
            version=raw["meta"]["versionId"],
            raw_digest=digest(raw),
        )
        for c in scenario.cycles
        for raw in c.resources
    ]
    snapshot = Snapshot(persisted=[record], api=[record], versions=versions, syncs=[])
    assert AuthoritativeVersionPreserved().evaluate(scenario, snapshot).passed
    snapshot.api = [record.model_copy(update={"version": "z9"})]
    assert not AuthoritativeVersionPreserved().evaluate(scenario, snapshot).passed
