# Included Patient completeness across search pages

**Evidence:** HAPI FHIR reporter observation, March 2023.
**Source review:** December 9, 2026.

## Observed behavior

A MeasureReport search using `_include=*` returned the following counts as `_count` increased:

| Requested count | MeasureReports | Included Patients |
|---|---|---|
| 10 | 10 | 10 |
| 25 | 25 | 19 |
| 50 | 50 | 22 |

The reporter said some subject references lacked corresponding included Patients and suspected
a cutoff as the combined response approached roughly 950 resources. The issue does not establish
that cause. Counts alone are insufficient: multiple reports can reference the same Patient.
[HAPI #4638](https://github.com/hapifhir/hapi-fhir/issues/4638)

## Regression contract

Seed independently known report-to-Patient references, including shared Patients. Vary page size,
follow returned next links, and reconcile expected Patient identities under the provider's
supported include behavior. Retain each page's identities, references, and links.

[R4 search paging](https://hl7.org/fhir/R4/search.html#paging) and
[Bundle definitions](https://hl7.org/fhir/R4/bundle.html) distinguish matching entries from included
resources. `Bundle.total` counts search matches; it does not establish included-resource completeness.

## Current coverage

[Scenario A](../../reference_app/scenarios.py) tests interrupted Observation retrieval, resume,
and a deliberately omitted page. It does not reproduce MeasureReport inclusion or the suspected
cutoff. The reference reconciliation above is proposed, not executed against HAPI.
