# Case notes

Source-backed integration cases, capability limits, and one implemented reference-app case.
Each note records the evidence, a regression contract, and current toolkit coverage.
Public sources were reviewed on December 9, 2026; historical claims retain their reported scope.

## Cases

| Note | Evidence type | Current coverage |
|---|---|---|
| [Identifier query encoding](identifier-query-encoding.md) | Historical report and maintainer diagnosis | Local decoding illustration; downstream replay in D; no conditional-write reproduction |
| [Included Patient completeness](included-patient-completeness.md) | Reporter observation; cutoff remains a hypothesis | Adjacent retrieval completeness in A; no MeasureReport include test |
| [Conditional-update preconditions](conditional-update-preconditions.md) | Write-path review finding | Adjacent ingestion authority in B; no server-side PUT test |
| [Terminology version selection](terminology-version-selection.md) | Maintainer reproduction and confirmed workaround | No terminology-import adapter |
| [Mixed-subject partitions](mixed-subject-partitions.md) | Report and proposed, unmerged regression | Adjacent identity checks in C; no HAPI partition adapter |
| [FHIRPath evaluation failure](fhirpath-evaluation-failure.md) | Version-specific reported reproducer | Structured validator-output checks; no duration-crash reproduction |
| [Throttled Bundle recovery](throttled-bundle-recovery.md) | Historical release notes | Adjacent consumer recovery in A; no BundleHandler reproduction |
| [Proxy result limits](proxy-result-limits.md) | Documented module constraints | Boundary suite proposed |
| [FHIR response serialization](fhir-response-serialization.md) | Public QA findings, fixes, and a retraction | Representation-rejection case proposed |
| [Patient create identity](patient-create-identity.md) | Practitioner reports and R4 interaction semantics | Explicit source identity in C; no matching, merge, or conditional writes |
| [Problem-list reconciliation](problem-list-reconciliation.md) | Development task and R4 status semantics | No Condition reconciliation implementation |
| [Quantity-conversion capabilities](quantity-conversion-capabilities.md) | Permitted capability boundary and release statement | Configured g/kg policy in E; no Pathling reproduction |
| [Durable sync completion](durable-sync-completion.md) | Implemented synthetic case and recorded tests | Stopped-worker and replay/recovery checks executed |
| [Request budgets and freshness](request-budget-freshness.md) | Vendor guidance and hypothetical capacity model | Freshness, quota, and fairness tests proposed |

## Reading the evidence

The kit does not reproduce the external implementations listed here. “Adjacent” means a
consumer guarantee is implemented using a different controlled mechanism. A proposed test is
not counted among the current passing cases. The decoding illustration and reference-app results
state what was actually executed.

Citations sit beside their supported claims. A closed issue does not identify a fixed release;
a proposed PR is not a released fix; a module limit is not a universal FHIR limit. Mutable release
and capability statements need a new source check before being used as current integration advice.
Material corrections to these notes should state the changed claim, date, and supporting evidence.

[Evidence ledger](../evidence.md) · [Recorded validation](../validation-results.md) ·
[Project README](../../README.md)
