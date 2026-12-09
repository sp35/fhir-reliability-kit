# Contributing

Use Python 3.12 and `uv sync --locked --extra reference`. Run Ruff, mypy and the pytest suite before
proposing changes. Docker is required for integration tests. GitHub Actions runs the actual pipeline
and separate official HL7 fixture validation.

New operators need deterministic parameters, preconditions, an expected effect, an explicit
classification, and evidence with a statement of what it does and does not demonstrate. Keep
original source JSON and source identity available for lineage. Never derive expected outcomes
using the application normalization implementation.

Application policies belong in expectations or adapters. Clinical code similarity, identifier value
similarity, numeric version ordering, and cross-source update timestamps are not universal identity
or authority rules. Do not label an operator as clinically reviewed without qualified review.

Fixtures must be authored synthetic or redistributable public synthetic records with provenance and
license. Do not contribute real patient data or captured production responses. Keep standards
validation, integration behavior and application assertions separate. The project uses MIT.
