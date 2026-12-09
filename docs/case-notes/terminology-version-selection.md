# Terminology imports and CodeSystem version selection

**Evidence:** Snowstorm 10.2.1 report, maintainer reproduction, and confirmed workaround.
**Source review:** December 9, 2026.

## Observed behavior

LOINC operations stopped resolving after an HL7 terminology-package import. The existing content
had been imported from LOINC 2.77, but its stored CodeSystem version was unset. The package added
an empty CodeSystem using `http://loinc.org` and version `3.0.0`. The maintainer reproduced the
behavior and diagnosed selection of that empty version over the populated import.
[Snowstorm #609](https://github.com/IHTSDO/snowstorm/issues/609) ·
[Diagnosis](https://github.com/IHTSDO/snowstorm/issues/609#issuecomment-2260637957)

Removing the empty CodeSystem restored operations for the maintainer and reporter. Another user
reported the same issue in 2025. Existing concepts had not been deleted.
[Confirmed workaround](https://github.com/IHTSDO/snowstorm/issues/609#issuecomment-2262701124)

## Regression contract

Run known lookups before and after package import. Record candidate CodeSystem URLs and stored
versions, and compare version-qualified and unqualified requests where supported. Verify the
selected content, not just the total concept count.

The input package label is not necessarily the stored CodeSystem version. An expectation that
this populated import must store `2.77` would contradict the diagnosed setup.

## Current coverage

The kit has no terminology-import or Snowstorm adapter. These tests are proposed; the historical
configuration does not establish behavior in every current release.
