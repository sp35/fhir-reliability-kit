"""Application oracles compare independent expectations with persisted AND consumed state."""

from collections import Counter
from typing import Protocol

from .models import Check, Identity, Scenario, Snapshot, digest


class Invariant(Protocol):
    def evaluate(self, scenario: Scenario, snapshot: Snapshot) -> Check: ...


class CompleteIngestion:
    def evaluate(self, scenario: Scenario, snapshot: Snapshot) -> Check:
        expected = {e.identity for e in scenario.expected}
        missing = {
            layer: [i.model_dump() for i in expected - {r.identity for r in rows}]
            for layer, rows in (("persisted", snapshot.persisted), ("api", snapshot.api))
        }
        # Quarantined records have explicit disposition in the reference inspection API.
        return Check(
            name="complete-ingestion",
            category="application",
            passed=not any(missing.values()),
            diagnostics=missing,
        )


class NoDuplicateSourceIdentities:
    def evaluate(self, scenario: Scenario, snapshot: Snapshot) -> Check:
        duplicates = {}
        for layer, rows in (("persisted", snapshot.persisted), ("api", snapshot.api)):
            duplicates[layer] = [
                i.model_dump() for i, n in Counter(r.identity for r in rows).items() if n != 1
            ]
        return Check(
            name="no-duplicate-source-identities",
            category="application",
            passed=not any(duplicates.values()),
            diagnostics=duplicates,
        )


class PatientIsolation:
    def evaluate(self, scenario: Scenario, snapshot: Snapshot) -> Check:
        expected = {e.identity: e.patient for e in scenario.expected}
        leaks = []
        for layer, rows in (("persisted", snapshot.persisted), ("api", snapshot.api)):
            for row in rows:
                if row.identity not in expected or expected[row.identity] != row.patient:
                    leaks.append(
                        {
                            "layer": layer,
                            "identity": row.identity.model_dump(),
                            "observed_patient": row.patient.model_dump(),
                            "expected_patient": expected[row.identity].model_dump()
                            if row.identity in expected
                            else None,
                        }
                    )
        return Check(
            name="patient-isolation",
            category="application",
            passed=not leaks,
            diagnostics={"leaks": leaks},
        )


class AuthoritativeVersionPreserved:
    def evaluate(self, scenario: Scenario, snapshot: Snapshot) -> Check:
        expected = {e.identity: e for e in scenario.expected}
        stale = []
        for layer, rows in (("persisted", snapshot.persisted), ("api", snapshot.api)):
            for row in rows:
                e = expected.get(row.identity)
                if e and (
                    row.version != e.version
                    or row.authority_sequence != e.authority_sequence
                    or digest(row.raw) != digest(e.raw)
                ):
                    stale.append(
                        {
                            "layer": layer,
                            "identity": row.identity.model_dump(),
                            "expected_version": e.version,
                            "observed_version": row.version,
                        }
                    )
        history = {(v.identity, v.version) for v in snapshot.versions}
        absent_history = []
        for cycle in scenario.cycles:
            for raw in cycle.resources:
                identity = Identity(
                    source=cycle.source, resource_type=raw["resourceType"], logical_id=raw["id"]
                )
                version = raw.get("meta", {}).get("versionId", "")
                if (identity, version) not in history:
                    absent_history.append({"identity": identity.model_dump(), "version": version})
        return Check(
            name="authoritative-version-preserved",
            category="application",
            passed=not stale and not absent_history,
            diagnostics={"stale": stale, "missing_history": absent_history},
        )


class ProvenancePreserved:
    def evaluate(self, scenario: Scenario, snapshot: Snapshot) -> Check:
        allowed = {
            (
                Identity(source=c.source, resource_type=r["resourceType"], logical_id=r["id"]),
                r.get("meta", {}).get("versionId", ""),
            ): (digest(r), c.patient_id)
            for c in scenario.cycles
            for r in c.resources
        }
        bad = [
            r.identity.model_dump()
            for r in snapshot.persisted + snapshot.api
            if r.raw_digest != digest(r.raw)
            or allowed.get((r.identity, r.version), (None, None))[0] != r.raw_digest
            or r.raw.get("resourceType") != r.identity.resource_type
            or r.raw.get("id") != r.identity.logical_id
            or not r.source_url
            or not r.ingested_at
            or not r.processed_at
        ]
        bad_history = [
            v.identity.model_dump()
            for v in snapshot.versions
            if allowed.get((v.identity, v.version)) != (v.raw_digest, v.patient.logical_id)
            or v.patient.source != v.identity.source
        ]
        return Check(
            name="provenance-preserved",
            category="application",
            passed=not bad and not bad_history,
            diagnostics={"invalid_lineage": bad, "invalid_history_lineage": bad_history},
        )


class CorrectCheckpoints:
    def evaluate(self, scenario: Scenario, snapshot: Snapshot) -> Check:
        expected = {c.id: c for c in scenario.cycles}
        failures = []
        for fact in snapshot.syncs:
            cycle = expected.get(fact.cycle_id)
            if not cycle or (
                fact.status != "complete"
                or fact.cursor is not None
                or fact.staged != len(cycle.resources)
                or fact.staged != fact.settled
                or not fact.committed
                or (cycle.fault is not None and fact.failures < 1)
            ):
                failures.append(fact.model_dump())
        missing = sorted(set(expected) - {s.cycle_id for s in snapshot.syncs})
        return Check(
            name="correct-checkpoints",
            category="transport",
            passed=not failures and not missing,
            diagnostics={"invalid": failures, "missing": missing},
        )


class ConfiguredQuantityNormalization:
    def evaluate(self, scenario: Scenario, snapshot: Snapshot) -> Check:
        expected = {e.identity: e for e in scenario.expected}
        mismatches = []
        for layer, rows in (("persisted", snapshot.persisted), ("api", snapshot.api)):
            for row in rows:
                e = expected.get(row.identity)
                if e and (
                    row.raw.get("valueQuantity") != e.raw.get("valueQuantity")
                    or row.normalized_value != e.normalized_value
                    or row.normalized_unit != e.normalized_unit
                    or row.disposition != e.disposition
                ):
                    mismatches.append(
                        {
                            "layer": layer,
                            "identity": row.identity.model_dump(),
                            "expected": [e.normalized_value, e.normalized_unit, e.disposition],
                            "observed": [
                                row.normalized_value,
                                row.normalized_unit,
                                row.disposition,
                            ],
                        }
                    )
        return Check(
            name="configured-quantity-normalization",
            category="application",
            passed=not mismatches,
            diagnostics={"mismatches": mismatches},
        )


DEFAULT_INVARIANTS: tuple[Invariant, ...] = (
    CompleteIngestion(),
    NoDuplicateSourceIdentities(),
    PatientIsolation(),
    AuthoritativeVersionPreserved(),
    ProvenancePreserved(),
    CorrectCheckpoints(),
    ConfiguredQuantityNormalization(),
)
