# Throttled Bundle processing and cancellation

**Evidence:** Microsoft Azure FHIR release notes, February 2022 and May 2026.
**Source review:** December 9, 2026.

## Documented behavior

The February 2022 notes describe BundleHandler aborting processing on `429` and skipping remaining
resources. The change added one handler-level retry per throttled resource beyond the data-store
retry. [Release note](https://learn.microsoft.com/en-us/azure/healthcare-apis/azure-api-for-fhir/release-notes#february-2022) ·
[PR #2400](https://github.com/microsoft/fhir-server/pull/2400)

The May 2026 notes describe cancellation during retry delays, affected-entry `408` responses,
and a 15-second maximum Retry-After delay.
[Release note](https://learn.microsoft.com/en-us/azure/healthcare-apis/azure-api-for-fhir/release-notes-2026#may-2026)

These are historical behavior and mitigation records, not a claim that current Azure always
skips work on throttling.

## Regression contract

Place throttling at an intermediate operation and account for subsequent work. Test cancellation
inside the backoff window. Reconcile request identities, response entries, and resulting state.

Specify the interaction: [R4 batch and transaction](https://hl7.org/fhir/R4/http.html#transaction)
have different contracts. Batch entries are independent; transactions are all-or-nothing. The
release-note paragraph does not establish each persisted outcome or permit partial transaction
commits.

## Current coverage

[Scenario A](../../reference_app/scenarios.py) uses `503` during consumer retrieval and checks
durable resume. Azure BundleHandler, timed cancellation, and per-entry write outcomes are not
reproduced. The provider tests are proposed.
