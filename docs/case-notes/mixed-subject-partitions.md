# Mixed Patient and Group searches under partitioning

**Evidence:** HAPI PatientId-partitioning report and proposed regression.
**Source review:** December 9, 2026.

## Reported behavior

A combined Observation subject search for `Group/G1` and `Patient/A` could omit the default
partition needed for the Group reference. Separate queries do not exercise the combined query's
partition selection. R4 Observation permits Group subjects.
[HAPI #7631](https://github.com/hapifhir/hapi-fhir/issues/7631) ·
[R4 Observation](https://hl7.org/fhir/R4/observation.html)

[PR #7666](https://github.com/hapifhir/hapi-fhir/pull/7666) includes a regression assertion.
It was open and unmerged at review; it is not a released fix.

## Regression contract

Seed an authorized Group Observation in the default partition and a Patient Observation in its
patient partition. Run each subject search separately, then the supported combined OR query under
the same authorization context. Compare expected identities and retain selected partitions.

The report establishes an omission, not cross-patient exposure. Isolation requires a separate
unauthorized-resource fixture and negative assertion.

## Current coverage

[Scenario C and namespace tests](../../tests/test_integration.py) check consumer identity and
patient association. They do not implement HAPI partitioning or Group-subject retrieval.
The provider query matrix is proposed.
