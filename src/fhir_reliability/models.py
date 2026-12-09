from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

Resource = dict[str, Any]


def digest(resource: Resource) -> str:
    return hashlib.sha256(
        json.dumps(resource, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class Classification(StrEnum):
    STANDARD = "standards_violation"
    TRANSPORT = "transport_failure"
    IMPLEMENTATION = "documented_implementation_defect"
    APPLICATION = "application_invariant_violation"
    DOMAIN = "requires_domain_configuration"


class Identity(BaseModel):
    """Logical identity: server/source namespace, resource type, logical id."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    source: str
    resource_type: str
    logical_id: str


class MutationManifest(BaseModel):
    name: str
    description: str
    preconditions: str
    expected_effect: str
    classification: Classification
    evidence: list[str] = Field(default_factory=list)
    parameters: Resource = Field(default_factory=dict)
    seed: int


class Patient(BaseModel):
    source: str
    resource: Resource

    @property
    def identity(self) -> Identity:
        return Identity(source=self.source, resource_type="Patient", logical_id=self.resource["id"])


class RetrievalFault(BaseModel):
    page: int = Field(ge=1)
    attempts: int = Field(default=1, ge=1)
    status: int = Field(default=503, ge=400, le=599)
    delay_ms: int = Field(default=0, ge=0)


class Cycle(BaseModel):
    id: str
    source: str
    patient_id: str
    resources: list[Resource]
    authority_sequence: int = Field(ge=0)
    page_size: int = Field(default=2, ge=1)
    group: int = Field(default=0, ge=0)
    fault: RetrievalFault | None = None


class ExpectedRecord(BaseModel):
    identity: Identity
    patient: Identity
    version: str
    authority_sequence: int
    raw: Resource
    normalized_value: str | None = None
    normalized_unit: str | None = None
    disposition: str = "available"


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    seed: int = 42
    patients: list[Patient]
    cycles: list[Cycle]
    expected: list[ExpectedRecord] = Field(default_factory=list)
    mutations: list[MutationManifest] = Field(default_factory=list)
    clean_fixtures: list[str] = Field(default_factory=list)
    policies: Resource = Field(default_factory=dict)

    @model_validator(mode="after")
    def unique_cycles(self) -> Scenario:
        if len({c.id for c in self.cycles}) != len(self.cycles):
            raise ValueError("cycle ids must be unique")
        return self

    @classmethod
    def from_bundle(cls, path: str | Path, *, source: str, scenario_id: str) -> Scenario:
        """Import Patient/Observation subset of a curated or Synthea JSON Bundle.

        Resolve exact fullUrl references (including Synthea urn:uuid references) without
        reassigning resource ids or confusing identifiers with logical identities.
        Other resource types remain in the original file for external standards validation.
        """
        bundle = json.loads(Path(path).read_text())
        if bundle.get("resourceType") != "Bundle":
            raise ValueError("expected a FHIR JSON Bundle")
        entries = [e for e in bundle.get("entry", []) if "resource" in e]
        aliases = {
            e["fullUrl"]: f"{e['resource']['resourceType']}/{e['resource']['id']}"
            for e in entries
            if e.get("fullUrl") and e["resource"].get("id")
        }
        patients = [
            Patient(source=source, resource=e["resource"])
            for e in entries
            if e["resource"]["resourceType"] == "Patient"
        ]
        cycles = []
        for patient in patients:
            observations = []
            for entry in entries:
                raw = entry["resource"]
                if raw["resourceType"] != "Observation":
                    continue
                ref = raw.get("subject", {}).get("reference", "")
                resolved = aliases.get(ref, ref)
                if resolved == f"Patient/{patient.resource['id']}":
                    # Retain original FHIR for lineage; reference aliases travel separately.
                    observations.append(raw)
            cycles.append(
                Cycle(
                    id=f"initial-{patient.resource['id']}",
                    source=source,
                    patient_id=patient.resource["id"],
                    resources=observations,
                    authority_sequence=1,
                )
            )
        return cls(
            id=scenario_id,
            patients=patients,
            cycles=cycles,
            clean_fixtures=[str(path)],
            policies={"reference_aliases": aliases},
        )

    def fingerprint(self) -> str:
        # I/O locations vary across machines; the clinical scenario content does not.
        return digest(self.model_dump(mode="json", exclude={"clean_fixtures"}))


class ObservedRecord(BaseModel):
    identity: Identity
    patient: Identity
    canonical_id: str
    version: str
    authority_sequence: int
    raw: Resource
    source_url: str
    raw_digest: str
    normalized_value: str | None
    normalized_unit: str | None
    disposition: str
    ingested_at: str
    processed_at: str


class VersionFact(BaseModel):
    identity: Identity
    version: str
    patient: Identity
    raw_digest: str


class SyncFact(BaseModel):
    cycle_id: str
    patient_id: str
    status: str
    cursor: str | None
    staged: int
    settled: int
    pages: int
    failures: int
    committed: bool
    last_error: str | None = None


class Snapshot(BaseModel):
    persisted: list[ObservedRecord]
    api: list[ObservedRecord]
    versions: list[VersionFact]
    syncs: list[SyncFact]


class Check(BaseModel):
    name: str
    category: str
    passed: bool
    diagnostics: Resource = Field(default_factory=dict)


class StandardsResult(BaseModel):
    status: str
    engine: str = "HL7 Validator CLI"
    fhir_version: str = "4.0.1"
    profile: str = "base R4 with mandated bodyweight/vital-signs constraints; no external IG"
    terminology: str = "not run"
    diagnostics: Resource = Field(default_factory=dict)


class Report(BaseModel):
    scenario_id: str
    seed: int
    fingerprint: str
    input_metadata: Resource
    mutations: list[MutationManifest]
    standards: list[StandardsResult]
    expected: list[ExpectedRecord]
    observed: Snapshot | None
    checks: list[Check]
    duration_seconds: float
    execution_error: str | None = None

    @property
    def passed(self) -> bool:
        return (
            self.execution_error is None
            and all(c.passed for c in self.checks)
            and all(s.status not in {"failed", "error"} for s in self.standards)
        )

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = self.model_dump(mode="json")
        data["passed"] = self.passed
        data["failed_invariants"] = [c.name for c in self.checks if not c.passed]
        path.write_text(json.dumps(data, indent=2) + "\n")
