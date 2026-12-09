# Documented proxy result limits

**Evidence:** Microsoft fhir-proxy configuration documentation.
**Source review:** December 9, 2026.

## Documented capability

The date-sort post-processor documents a 5,000-resource retrieval cap. Above it, the module
returns truncated data without an error and logs a warning. The limited Patient `$everything`
module also documents a 5,000-resource limit without paging.
[Configuration](https://github.com/microsoft/fhir-proxy/blob/main/docs/configuration.md#date-sort-post-processor)

This is a module constraint, not a universal FHIR or Microsoft-service limit. A successful capped
response cannot establish that the consumer retrieved the patient's complete record.

## Regression contract

Use independently inventoried fixtures with 4,999, 5,000, and 5,001 expected resources. Run the
specific module configuration, compare returned identities, and retain sorting behavior and
observable warnings. Require an explicit incomplete outcome when expected identities are absent.

Exactly 5,000 results can be complete or capped; the count alone cannot distinguish them.
An alternative retrieval path must establish full coverage through its supported filters or
paging contract. Repeating the same capped query does not recover the missing tail.

## Current coverage

The kit's completeness assertions could support a proxy adapter. No proxy adapter or executed
4,999/5,000/5,001 boundary suite exists in the current corpus.
