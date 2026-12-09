# Synthetic corpus provenance

These JSON resources were authored for this repository. They contain no real patient records,
vendor sandbox captures, Synthea-derived copyrighted fixtures, or production traffic.

`synthetic-patients.json` contains two Patients with overlapping business identifier values in
distinct namespaces and six body-weight Observations. `corrected-observation.json` contains one
Patient and an authoritative corrected version. Both are FHIR R4 collection Bundles, not simulated
search responses; the provider exporter generates searchset Bundles from them.

The opaque Observation versions are `z9` and `a1`. The application source sequence defines their
authority. `golden-quantities.json` is independently authored mathematical ground truth, not FHIR.

The official validator checks base R4 and automatically required body-weight constraints. The
checked-in category is required by that profile. Grams, kilograms and `[lb_av]` are allowed by the
profile; the reference app deliberately supports only the first two conversions. Validation with
`-tx n/a` leaves explicit terminology warnings and does not establish terminology conformance.
