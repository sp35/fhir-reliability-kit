# Patient create identity and matching policy

**Evidence:** Practitioner discussions from 2022 interpreted against FHIR R4.
**Source review:** December 9, 2026.

## Reported behavior

A reporter observed repeated Patient creation despite sending the same business identifier.
An ordinary POST does not become an upsert merely because the resource includes an identifier.
[Create discussion](https://stackoverflow.com/questions/72472074/avoid-duplicate-patient-on-resource-create)

[R4 conditional create](https://hl7.org/fhir/R4/http.html#ccreate) supplies an explicit
`If-None-Exist` search condition. No matches permits creation; one match skips creation and returns
`200`; multiple matches return `412`. Check that the provider supports this interaction.

## Regression contract

Define equivalence using the intended identifier system and value. Test no match, one match,
multiple matches, and concurrent requests before either finishes. Sequential replay alone does
not establish race behavior. A June 2022 comment about then-beta GCP non-atomic operations is
historical practitioner evidence, not a current cloud guarantee.
[Comment](https://stackoverflow.com/questions/72472074/avoid-duplicate-patient-on-resource-create/72472714#comment128042408_72472714)

A [separate matching discussion](https://stackoverflow.com/questions/71623352/fhir-search-for-duplicate-patients)
concerns locating existing people and merging records. Demographic matching needs an explicit
policy; a conditional identifier query does not establish that two records represent one person.

## Current coverage

[Scenario C and namespace tests](../../tests/test_integration.py) preserve explicit synthetic
Patient identity. Conditional creation, demographic matching, and merge are outside the adapter.
The provider create tests are proposed.
