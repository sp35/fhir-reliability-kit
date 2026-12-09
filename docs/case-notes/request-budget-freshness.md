# Request budgets and patient-state freshness

**Evidence:** Vendor guidance plus a hypothetical capacity model.
**Source review:** December 9, 2026.

## Documented constraints

Oracle Health documents enforced limits varying by customer agreement, `429` when exceeded,
and bounded progressive backoff guidance.
[Oracle FAQ](https://docs.oracle.com/en/industries/health/millennium-platform-apis/fhir-faqs-common-issues/)

Epic discourages repeated polling, recommends suitable event-driven synchronization interfaces,
and asks applications to support lower request frequency where needed. It also describes targeted
individual-patient FHIR retrieval in real time.
[Epic efficiency guidance](https://fhir.epic.com/Documentation?docId=designing_an_efficient_application)

Neither source establishes a universal numerical Epic/Cerner quota or that current patient state
is impossible for every integration.

## Capacity model

For repeated full-cohort sweeps, let N be patients, q average requests per refresh including
pagination, and r the effective sustained requests/second available to this workload. Ignoring
retries and processing cost:

```text
minimum average full-sweep time >= N * q / r
```

Hypothetical values of 10,000 patients, six requests per refresh, and ten requests/second yield
6,000 seconds, or 100 minutes. These are not vendor quotas. Burst allowance can shorten one sweep
without increasing sustained average capacity.

## Proposed regression

Record when a synthetic change becomes source-visible and when it becomes downstream-visible.
Apply the quota scope, inject `429` during a burst, and include large charts needing many pages.
Check the freshness deadline, backlog drainage, and starvation of other patients. Clinical effective
time is a different clock from source-visible change time.

Incremental queries or event feeds can change request demand only where the integration supports
and exposes them. Native and post-filters can have different source-load effects. An aggregator
may not provide the originating hospital's change interfaces.

## Current coverage

The kit checks eventual integrity and durable checkpoints. It has no sustained quota model,
freshness invariant, scheduler-fairness suite, or vendor quota benchmark.
