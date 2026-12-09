# Problem-list aggregation and status reconciliation

**Evidence:** OpenMed development task, not a locally observed clinical incident.
**Source review:** December 9, 2026.

## Described problem

Multi-note extraction produces repeated coded problems with different negation and temporality.
The task proposes grouping by system/code, falling back to normalized text, and applying a
documented heuristic precedence. Contributing mention offsets are retained for provenance.
The task excludes emitting FHIR Condition resources.
[OpenMed #657](https://github.com/maziyarpanahi/openmed/issues/657)

## Regression contract

Use affirmed, historical, and negated mentions sharing a code. Check the configured reconciliation
outcome and contributing offsets, reorder inputs, and include separate-episode fixtures. Code
similarity alone does not establish that mentions should become one clinical record.

An exporter needs a separate mapping to R4 Condition. `refuted` belongs to `verificationStatus`,
not `clinicalStatus`. Deterministic aggregation does not make an incorrect field mapping valid.
[R4 Condition](https://hl7.org/fhir/R4/condition.html)

## Current coverage

The kit has no Condition extractor, reconciliation helper, or clinical precedence policy.
These tests are proposed; the source task is not a universal clinical merge rule.
