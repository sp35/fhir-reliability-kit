# Evidence ledger

The initial issue bodies were retrieved on December 8, 2026; the expanded source review was
completed on December 9, 2026. They motivate consumer guarantees; the harness does not reproduce
the external implementations. Issue state can change.

The [case notes](case-notes/README.md) record mechanisms, evidence limits, and proposed tests for
the expanded research, including terminology imports, partitioning, serialization, and freshness.

| Source | Source record | Relationship to this corpus |
|---|---|---|
| [HAPI #4638](https://github.com/hapifhir/hapi-fhir/issues/4638) | Reporter observed missing included Patients in dQM/MeasureReport search and suspected a response-size cutoff | Motivates completeness and the omitted-page mutant. The cutoff is a reported hypothesis; this is a different mechanism from the transient 503 injected in A. |
| [OpenEMR #12378](https://github.com/openemr/openemr/issues/12378) | Review issue reports missing If-Match/ETag preconditions, risking lost updates | Motivates version reconciliation. B tests delayed ingestion of opaque versions, not OpenEMR's write path. |
| [HAPI #2653](https://github.com/hapifhir/hapi-fhir/issues/2653) | Maintainer diagnosed unescaped plus decoded as space in a conditional-create search, leading to repeated Observations | Motivates replay/idempotency. D performs downstream ingestion replay, not conditional creation or identifier encoding. The ticket was closed at retrieval; the research's older open-state description was stale. |
| [FHIR/v2 duplicate question](https://stackoverflow.com/questions/27463373/how-to-avoid-duplicates-when-creating-updating-a-patient-resource-from-v2-messag) | Upstream question about repeated create/update and patient identity | Context only. This corpus does not emulate HL7 v2, conditional writes or patient matching. |
| [Pathling #2504](https://github.com/aehrc/pathling/issues/2504) | Enhancement for full UCUM conversions in FHIRPath; exact-match behavior is explicitly spec-compliant | Motivates an explicitly configured unit policy. E's incorrect g factor is a seeded application defect, not evidence of a standards violation or a Pathling bug. Ticket was closed at retrieval. |

Cross-patient contamination is an authored synthetic application defect based on an explicit identity
policy. It has no claimed exact upstream reproducer or clinical review. Its manifest labels it as
an application invariant violation. Quantity normalization is labeled as requiring domain
configuration. Transient retrieval is labeled as transport failure. None is a universal clinical rule.

The scenarios encode explicit integration contracts. They do not infer a vendor's architecture,
incident frequency, or internal testing practices from public issue reports. Comparisons with
existing fixtures and assertions need the same source inputs and expected outcomes.
