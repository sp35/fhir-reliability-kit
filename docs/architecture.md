# Design and correctness contracts

The toolkit connects deterministic FHIR inputs, scripted provider behavior, target adapters, and
independent downstream assertions. WireMock handles HTTP simulation; the official HL7 Validator
handles standards validation. The reference application demonstrates the integration contracts.

```mermaid
flowchart LR
  S[Scenario + independent expectations] --> W[WireMock mappings]
  W --> I[FastAPI ingestion]
  I --> O[PostgreSQL page outbox + retrieval cursor]
  O --> R[Redis Streams]
  R --> N[Normalization worker]
  N --> P[Raw version ledger + canonical rows]
  P --> A[Health Records API]
  P --> T[External target adapter]
  A --> T
  T --> C[Reusable invariants + JSON / pytest]
  S --> V[Official HL7 Validator]
```

## Separation

The toolkit owns typed scenario inputs, pure deterministic mutation operators, WireMock mapping
generation, adapter protocols, bounded orchestration, configured oracles, and JSON reports.
It imports no reference application modules and exposes no SQL queries. Only the reference
adapter knows the reference schema. The wheel excludes the reference app and fixture corpus;
the repository demonstrates how adopters compose them.

Pydantic validates configuration shape, not FHIR conformance. Standards results are separate from
transport checks and application checks. `Report.passed` means the configured integration checks
passed and no configured validator failed; inspect `standards` to establish whether standards
validation ran. `not_run` is explicit and never a standards result of `passed`.

## Synthetic identity

Logical source identity is `(source namespace, resource type, logical id)`. The provider URL is a
runtime routing address; the configured source namespace identifies the simulated server across
container restarts. Each namespace must identify exactly one logical server. Distinct resource
types and distinct servers can reuse logical ids.

Patient identity is `(source namespace, Patient, logical id)`. Canonical UUIDs are stable UUIDv5
identities derived from a length-delimited source identity; business identifiers do not participate.
Patients A and B deliberately share `shared-001` in different `Identifier.system` namespaces.
Their identifiers are stored intact. There is no probabilistic matching, cross-source patient merge,
or assumption that identifier value alone establishes identity.

Patient reads are served by WireMock. Observation retrieval is patient-scoped. Relative references
and exact fixture fullUrl aliases are supported; unknown cross-server or version-specific subject
references are outside this reference adapter's contract. The source patient relationship is checked
before persistence. The isolation mutant intentionally violates the application association after
that check. Its source version lineage remains correct, allowing diagnosis of where contamination
appeared. API observations record the patient requested by the consumer, so an API-only leak cannot
hide behind a correct patient column on the returned row.

## Synchronization, queue and recovery

Each `(source, patient, cycle)` has a durable synchronization row. A session advisory lock allows
one retriever per row. It does not hold a SQL transaction across an HTTP request.

Each page transaction writes deterministic event ids into the outbox and advances the opaque next
URL together. HTTP retry handles only timeouts, transport errors, 429 and 5xx, with two attempts and
a short bounded backoff. A failed retrieval retains its cursor and failure diagnostics. Triggering
the same cycle resumes it; a completed cycle is idempotent.

The retrieval cursor means **durably staged**, not normalized. `committed=true` means all retrieved
pages are staged and every staged event has reached a terminal supported/quarantined disposition.
It cannot become true while a worker is stopped or while processing fails. An empty search completes
without waiting for an event that does not exist. A dropped page fails both dataset completeness and
the configured expected staging count; `Bundle.total` alone is not used as a correctness oracle.

The worker publishes the PostgreSQL outbox into Redis Streams. Redis AOF is enabled in Compose and
tests. XADD before SQL publisher acknowledgement can create duplicate messages. SQL processing
commits before Redis ACK; a crash between them also repeats delivery. Both use the outbox event id
and its locked `settled` ledger. Canonical rows additionally have a unique logical source identity.
The worker reclaims pending deliveries using XAUTOCLAIM after a bounded idle interval.

Processing errors remain durable with attempts and diagnostics; after five failed attempts the
sync is visibly `processing_failed`, with no successful checkpoint. Pending delivery is retained
for investigation. Automatic repair of malformed or contradictory source data is outside the
demo contract. A worker restart with valid pending events recovers without operator repair.

The demo outbox is the durable staging boundary, not an unlimited Redis backup. Restoring a lost
Redis dataset after published messages disappear requires explicitly re-publishing unsettled outbox
rows; that infrastructure-loss workflow is not part of the five scenarios. Schema initialization
is idempotent and serialized, but this example does not implement a production migration system.

## Source authority and longitudinal state

FHIR `meta.versionId` is opaque and used only for equality and history identity. Scenario B deliberately
uses lexically descending `z9` → `a1`. Neither its numeric value nor `lastUpdated` determines authority.

The simulated provider supplies a nonstandard `X-FRK-Authority-Sequence` header. It is an explicit
ordered source revision contract for each resource in that response. The adapter compares it only
within one logical source resource, never across independent systems. It is a demonstration of an
application policy, not a claim that real EHRs supply this field. A real adapter must supply its own
authority strategy (for example authoritative re-read with appropriate server capabilities).

Old deliveries add to history but cannot replace the authoritative projection. The same sequence
with different opaque versions is an ambiguous source contract and fails processing. The same
source identity/version with different bytes also fails. Advisory locks protect both the raw
version ledger and the projection across multiple worker instances.

Raw Observation JSON preserves status, effective time, update time, quantities, codings and subject.
Ingestion and processing timestamps are stored separately. Only final, amended and corrected body
mass values are exposed as available under the reference policy; other statuses are quarantined.
The toolkit does not infer clinical supersession between different logical Observation ids.

## Quantity policy

For LOINC `29463-7`, with UCUM system `http://unitsofmeasure.org`, support `g * 0.001 -> kg` and
`kg * 1 -> kg`. Decimal arithmetic produces exact configured values. Comparators, unsupported
statuses/concepts/units, and missing quantities are quarantined. Original Quantity and all raw FHIR
are retained. `[lb_av]` is valid in the R4 body-weight profile, but its conversion is deliberately
unsupported by this application. It is omitted from `/records` and inspectable through `/quarantine`.
The target adapter observes both endpoints and retains disposition.

This is a configured data policy, not a terminology engine or a clinical plausibility assertion.
The independent golden file supplies `70000 g -> 70 kg`, `70500 g -> 70.5 kg`, `71 kg -> 71 kg`,
and the correction `72000 g -> 72 kg`; expected values are never calculated with target code.

## Provider scope and FHIR sources

WireMock implements Patient reads, patient-scoped Observation search Bundles, opaque next links,
repeated responses, independent cycles, transient HTTP errors, and configurable response delays.
`X-FRK-Cycle` selects test-source behavior; `X-FRK-Source` selects source-scoped Patient fixtures.
These are harness headers, not standard FHIR features. No CapabilityStatement, SMART authorization,
general history service, write interactions, or universal EHR compatibility is claimed.

Next links are followed without reconstructing cursors. The reference origin policy rejects links
outside its configured provider and bounds pagination to 1000 pages. Relative links resolve against
the response URL. Compose has separate control and response base URLs, so links contain the source
address reachable by the application rather than the host's administrative address.

Authoritative references:

- [FHIR R4 REST and opaque versions](https://hl7.org/fhir/R4/http.html)
- [R4 paging](https://hl7.org/fhir/R4/search.html#paging)
- [Bundle fullUrl, search entries and links](https://hl7.org/fhir/R4/bundle.html)
- [Observation effective time, status and quantities](https://hl7.org/fhir/R4/observation.html)
- [Mandatory body-weight profile constraints and supported UCUM codes](https://hl7.org/fhir/R4/bodyweight.html)

The official validator is pinned and checks OperationOutcome errors. Its automatically loaded
support package summary remains in each report log; remote terminology availability and support
package resolution can affect future validation runs. An entirely offline, fully locked terminology
environment is future work. Current validation does not claim US Core, HIPAA compliance, clinical
safety, or complete terminology conformance.
