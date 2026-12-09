# Identifier encoding in conditional create

**Evidence:** HAPI FHIR report and maintainer diagnosis, May 2021.
**Source review:** December 9, 2026.

## Observed behavior

Replaying a conditional-create transaction created Observations again while Patient and Device
were not duplicated. The Observation identifier ended in `444+0800`. The maintainer traced the
failed match to an unescaped plus in the conditional search: URL decoding changed it to a space,
while the resource JSON retained the literal plus.
[Report](https://github.com/hapifhir/hapi-fhir/issues/2653) ·
[Diagnosis](https://github.com/hapifhir/hapi-fhir/issues/2653#issuecomment-840514007)

The reporter identified `%2B` as the correction, then encountered duplicates from earlier uploads.
[Follow-up](https://github.com/hapifhir/hapi-fhir/issues/2653#issuecomment-840524694)

## Regression contract

Preserve the identifier through query serialization and decoding. Check both a clean fixture and
one containing multiple matches. FHIR R4 conditional create creates on no match, skips creation
on one match, and returns `412` on multiple matches. That status is the
[R4 contract](https://hl7.org/fhir/R4/http.html#ccreate), not a status established by the follow-up.

This locally checked Python illustration isolates decoding; it is not a FHIR transaction test:

```python
from urllib.parse import parse_qs, urlencode

value = "synthetic-result-444+0800"
assert parse_qs("identifier=" + value)["identifier"][0] == "synthetic-result-444 0800"
assert parse_qs(urlencode({"identifier": value}))["identifier"][0] == value
```

A provider test also needs its supported search syntax and the intended identifier system.
Correcting the query does not repair previously stored duplicates.

## Current coverage

[Scenario D](../../reference_app/scenarios.py) tests downstream replay and preservation of distinct
source Observations. Conditional writes and the original HAPI transaction are not implemented
or reproduced by the kit.
