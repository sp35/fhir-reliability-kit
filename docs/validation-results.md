# Initial validation evidence

Executed on December 8, 2026 using Python 3.12.10, Testcontainers 4.10.0 and Docker 29.5.3
on an Apple Silicon host. This is one local run of a small synthetic corpus.

- **22 pytest cases passed** in 18.59 seconds: nine core/wrapper cases, thirteen integration cases.
- All five clean scenarios passed through real WireMock, PostgreSQL, Redis Streams, API and worker processes.
- All five individual reference defects were detected by their intended named assertions.
- Recovery cases verified durable retrieval after an API restart, stopped-worker completion gating,
  repeated publication, pending-message reclamation and SQL commit before Redis ACK.
- An additional integration case verified identical Patient and Observation ids in independent source
  namespaces, including an exact `urn:uuid` subject alias.
- Ruff lint, Ruff formatting and strict mypy passed. Source distribution and wheel built successfully;
  the wheel contains no reference application package.
- Generic CLI scenario export and an external adapter run succeeded.

The separate Docker Compose benchmark produced these measured case durations:

| Case | Clean | Defective | Intended assertion detected |
|---|---:|---:|---|
| A | 0.87 s | 0.47 s | correct-checkpoints |
| B | 0.70 s | 0.74 s | authoritative-version-preserved |
| C | 0.28 s | 0.31 s | patient-isolation |
| D | 0.52 s | 0.52 s | complete-ingestion |
| E | 0.30 s | 0.31 s | configured-quantity-normalization |

Both clean FHIR fixtures passed HL7 Validator 6.5.26 with R4 core 4.0.1 and **zero errors**.
The initial bundle emitted 38 warnings and the correction emitted 7 warnings, including disabled
terminology checks and narrative/performer recommendations. Validation used `-tx n/a`; full
terminology conformance was not established. The initial run correctly caught missing mandatory
vital-signs categories; the checked-in fixtures contain the corrected categories.

`reports/junit.xml`, `reports/benchmark.json`, `reports/standards-{initial,corrected}.json`, and
individual scenario reports contain the local run artifacts. They are generated and gitignored.
Reproduce them with the commands in the README. These observations do not measure authoring effort
or superiority to an incumbent handwritten pytest suite. Hosted CI results are separate from this
recorded local run.
