# Stale writes and conditional-update preconditions

**Evidence:** OpenEMR write-path review finding, June 2026.
**Source review:** December 9, 2026.

## Reported gap

The issue reports that generic PUT does not honor `If-Match`/ETag preconditions. If two clients
read the same version, the second write can replace an intervening correction without a conflict
signal. This is a reported implementation gap and risk, not a locally observed production incident.
[OpenEMR #12378](https://github.com/openemr/openemr/issues/12378)

## Regression contract

Let two clients read the same resource version. Commit the first update, then send the second
with the original `If-Match`. Under the supported version-aware contract, require `412` and
verify that the first correction remains stored.
[R4 resource contention](https://hl7.org/fhir/R4/http.html#concurrency)

A header such as `If-Match: W/"z9"` identifies the version the client read. Version ids are opaque;
they must not be ordered numerically or lexically. After a conflict, the client needs an explicit
merge or retry policy. Retrying the stale body with a new ETag can still overwrite the correction.

## Current coverage

[Scenario B](../../reference_app/scenarios.py) tests delayed ingestion using opaque versions and
a separate synthetic source-authority sequence. It does not test OpenEMR or server-side PUT.
The two-client provider regression is proposed.
