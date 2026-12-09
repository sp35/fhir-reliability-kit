# FHIR Reliability Kit

Test whether a FHIR ingestion pipeline preserves the expected records after interrupted
retrieval, replay, corrections, and quantity normalization.

The toolkit provides deterministic scenarios, WireMock mappings, target-adapter interfaces,
and assertions against persisted state and downstream APIs. A small asynchronous reference
application makes the contracts runnable from source to API.

## Run a scenario

From a repository checkout, install [uv](https://docs.astral.sh/uv/) and start Docker:

```sh
uv sync --locked --extra reference
docker compose up --build -d
uv run python -m reference_app.demo --benchmark
```

The command runs five clean scenarios and five deliberately defective variants. It succeeds
when the clean scenarios pass and each defective variant fails its intended assertion.
Results are written to `reports/benchmark.json` and individual JSON reports.

| Scenario | Input or failure | Expected guarantee |
|---|---|---|
| Interrupted synchronization | Page two fails; retrieval resumes; records replay | Complete ingestion with durable checkpoints |
| Out-of-order versions | `z9` → corrected `a1` → delayed `z9` | Configured authoritative state and history survive |
| Patient isolation | Identifier values overlap across namespaces | Source records remain associated with the expected Patient |
| Duplicate delivery | One Observation repeats; a similar measurement is distinct | Replays are idempotent without collapsing distinct source identities |
| Quantity normalization | Grams and kilograms; an unsupported conversion | Original quantities remain intact; configured values and quarantine are correct |

The reference path is:

```text
WireMock → ingestion → PostgreSQL outbox → Redis Streams → worker → PostgreSQL → Health Records API
```

The outbox and retrieval cursor commit together. Completion waits for processing.
Repeated delivery is safe through a locked event ledger and unique logical source identities.
See [the contracts](docs/architecture.md) for the exact recovery and authority policies.

`docker compose down` stops the demo. The reference app uses synthetic data and local
test-control endpoints; it is an example consumer rather than a production service.

## Run the tests

Python 3.12+ and Docker are required for the full suite.

```sh
uv run pytest -q --junitxml=reports/junit.xml
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

Integration tests start disposable PostgreSQL, Redis, and WireMock containers and separate API
and worker processes. They cover API restart after staging, a stopped worker, repeated
publication, pending-message reclamation, and SQL commit before Redis acknowledgement.

For the core and wrapper tests without Docker, run `uv run pytest -m 'not integration' -q`.
The [recorded local run](docs/validation-results.md) passed 22 cases. Its small seeded-defect
experiment is described in [the benchmark contract](docs/benchmark.md).

## Validate the source fixtures

Install Java 21, fetch the pinned official HL7 Validator, and validate the two clean fixtures:

```sh
uv run python scripts/fetch_validator.py
uv run frk validate fixtures/synthetic-patients.json \
  --jar .cache/validator_cli.jar --output reports/standards-initial.json
uv run frk validate fixtures/corrected-observation.json \
  --jar .cache/validator_cli.jar --output reports/standards-corrected.json
```

The validator release is 6.5.26, verified by SHA-256, with R4 core 4.0.1. Checks include the
required body-weight/vital-signs constraints. Default `-tx n/a` disables remote terminology
validation and preserves its warnings. Pass `--terminology https://tx.fhir.org/r4` to request
remote checks, or `--java /path/to/java` to select a Java executable.

The wrapper checks OperationOutcome severities as well as process status. Standards results,
transport checks, and application assertions remain separate in the report.

## Export ordinary testing artifacts

```sh
uv run python -m examples.export_scenario --case B --output reports/scenario-B.json
uv run frk export reports/scenario-B.json --base-url http://localhost:8089 --output reports/exported
```

This writes a scenario manifest and standard WireMock mapping files. The JSON artifacts can
be inspected or used outside Python. The seed and semantic fingerprint identify the input
scenario; runtime timestamps and execution duration remain diagnostic values.

## Connect your own pipeline

Implement the async [TargetAdapter protocol](src/fhir_reliability/runner.py): initialize,
synchronize, wait for observable completion, inspect a snapshot, and reset. The adapter translates
your storage and API representation into source identities, version facts, quantities, and
synchronization facts. The toolkit does not depend on the reference application's database schema.

`frk run` accepts an external `module:factory`, JSON adapter configuration, a provider URL, and
a report path. `--validator-jar` enables source validation within a run. For a containerized target,
`--response-base-url` sets the provider address reachable from that target.

The [reference adapter](reference_app/adapter.py) is a worked example.
The Python wheel contains the toolkit; the reference application and fixtures live in this
repository. `Scenario.from_bundle` imports the Patient/Observation subset of curated or Synthea
JSON Bundles and resolves exact fullUrl aliases while preserving original resources.

## Scope

The initial provider exposes Patient reads and patient-scoped Observation search with pagination
and scripted synchronization cycles. Resource identity is scoped by source namespace, type, and
logical id. Version ids are opaque; the demo's explicit authority sequence is a simulated source
contract. Quantity normalization supports a narrow configured body-mass policy.

The toolkit does not claim a general FHIR server, patient-matching engine, or universal EHR
compatibility. The [evidence ledger](docs/evidence.md) distinguishes public reports from the
synthetic scenarios they motivate.
Browse the [case notes](docs/case-notes/README.md) for source evidence, proposed regressions,
and the boundary between those proposals and current coverage.

Contributions are welcome through [the contributing guide](CONTRIBUTING.md).
Licensed under [MIT](LICENSE).
