# Durable staging versus synchronization completion

**Evidence:** Implemented synthetic reference-app case and recorded local tests.
**Recorded run:** December 8, 2026. **Implementation review:** December 9, 2026.

## Controlled failure

The reference app retrieves pages, stages events in PostgreSQL, publishes through Redis Streams,
and processes them in a separate worker. Stopping that worker can leave retrieval finished but
staged events unprocessed. Advancing a retrieval cursor does not prove downstream completion.

## Implemented contract

The page outbox and retrieval cursor commit together. Completion requires every staged event to
reach a supported or quarantined terminal disposition. Processing failure remains visible and
cannot produce a successful completion checkpoint.
[Storage](../../reference_app/storage.py) · [Recovery contracts](../architecture.md#synchronization-queue-and-recovery)

Publication can repeat after XADD but before publisher acknowledgement. Processing can repeat
after SQL commit but before Redis ACK. The locked event ledger makes those deliveries idempotent;
canonical rows also have unique `(source namespace, resource type, logical id)` identities.

## Executed checks

[Integration tests](../../tests/test_integration.py) exercise stopped-worker completion gating,
API restart after staging, repeated publication, pending-message reclamation, and SQL commit
before Redis ACK. [Scenario A](../../reference_app/scenarios.py) checks interrupted retrieval
and resume with an independent expected dataset.

The [recorded run](../validation-results.md) passed 22 cases, including 13 integration cases with
real dependency containers and separate API/worker processes.

## Limit

These are controlled reference-app results, not production detection rates or upstream incident
reproductions. Recovery after a lost Redis dataset requires explicitly republishing unsettled
outbox rows and is outside the demonstrated scenarios.
