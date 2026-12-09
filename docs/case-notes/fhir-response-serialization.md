# FHIR representation and request identity

**Evidence:** Public OpenELIS QA record for a development instance, May 2026.
**Source review:** December 9, 2026.

## Observed behavior and correction

Observation retrieval returned HTTP 200 with a 151,149-byte internal HAPI Java-model representation,
including `formatCommentsPre` and recursive `idElement` structures. Adjacent findings included
metadata retrieval errors associated with a double slash in a proxy URL and `406` for FHIR JSON
Accept requests. The QA record marks OGC-739, OGC-740, and OGC-741 fixed after May 23 revalidation.
[OpenELIS QA changelog](https://github.com/DIGI-UW/OpenELIS-QA/blob/main/CHANGELOG.md)

The same record retracts an initial Patient synchronization finding: the lookup used an application
primary key instead of the FHIR logical id. Lookup with the correct guid worked. That correction
must remain attached to the findings.

## Regression contract

Send the production client's exact request and Accept header, parse the body as the expected FHIR
resource, and check independently known contents. Preserve status, headers, raw body, and parsing
diagnostics. JSON parseability and body size are not FHIR acceptance criteria.
[R4 representation media types](https://hl7.org/fhir/R4/http.html#mime-type)

Identify whether a lookup supplies a logical id, business identifier, or application key.
A `404` from the wrong lookup is not evidence of missing synchronization.

## Current coverage

The kit retains raw resources and validates clean fixtures. It does not emit this internal-model
response or reproduce the OpenELIS probes. The representation regression is proposed.
