# Unsupported quantity conversion as a capability boundary

**Evidence:** Pathling enhancement issue and maintainer release statement.
**Source review:** December 9, 2026.

## Documented capability

The issue describes exact unit matching in `toQuantity(unit)` and `convertsToQuantity(unit)`
without conversion between different units. A quantity using `mg` could match `mg`; converting
to `g` returned empty. The issue treats this as permitted behavior and requests fuller UCUM
conversion. [Pathling #2504](https://github.com/aehrc/pathling/issues/2504)

The maintainer identifies v9.1.0 as the first release containing the enhancement.
[Release statement](https://github.com/aehrc/pathling/issues/2504#issuecomment-7371060542)

## Regression contract

[FHIRPath permits unsupported conversions to return empty](https://hl7.org/fhirpath/N1/#quantity).
An application requiring normalized quantities still needs a defined unsupported outcome.
Preserve the source measurement rather than treating empty conversion output as missing data.

Test same-unit, required cross-unit, and unsupported cases against independently specified values.
Check original quantities and normalized results or quarantine. Expected values must not be
computed by the converter under test.

## Current coverage

[Scenario E](../../reference_app/scenarios.py) uses independent
[golden values](../../fixtures/golden-quantities.json) for configured g/kg normalization and
quarantines an unsupported unit. Its deliberately incorrect gram factor is a synthetic application
defect, not a reproduction of Pathling or evidence that permitted empty output violates FHIRPath.
