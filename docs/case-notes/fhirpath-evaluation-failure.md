# FHIRPath evaluation failure versus an evaluated result

**Evidence:** Version-specific reproducer reported for validator 6.9.12 on OpenJDK 25.
**Source review:** December 9, 2026.

## Reported behavior

The following expressions threw `NullPointerException` after a nullable Boolean from quantity
equivalence was unboxed:

```fhirpath
1 year ~ 1 'a'
1 month ~ 1 'mo'
```

The issue was closed in October 2026; the reviewed record does not identify a first fixed release.
[HL7 core #2532](https://github.com/hapifhir/org.hl7.fhir.core/issues/2532)

[FHIRPath quantity rules](https://hl7.org/fhirpath/N1/#quantity) distinguish calendar durations
from definite UCUM durations and equality from equivalence. Substituting `=` for `~` changes
the expected semantics.

## Regression contract

Distinguish evaluated false, empty output, and evaluation failure. Preserve the expression,
engine version, input identity, and diagnostics. A wrapper must not report an exception as an
ordinary false predicate or a validation pass.

## Current coverage

The kit pins validator 6.5.26 and does not run these duration regressions. Its
[wrapper](../../src/fhir_reliability/validation.py) separately checks process execution and
OperationOutcome severities: local fixture validation produced errors despite a zero exit status.
[Wrapper tests](../../tests/test_validation.py) cover that output interpretation, not this crash.
