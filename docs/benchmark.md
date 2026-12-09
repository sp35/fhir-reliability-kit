# Benchmark contract

Run `uv run python -m reference_app.demo --benchmark` against the Compose stack, or run the
Testcontainers integration suite. Ground truth is the checked-in scenario, independent golden
quantities, source-to-patient mapping, opaque version expectations, and opt-in reference defect.

The five positive cases assert complete expected source identities, uniqueness, patient isolation,
authority and history, lineage, configured checkpoints, original quantities, and downstream values.
The five defective cases enable only the defect identified in `reference_app.scenarios.DEFECTS`.
They must fail the intended named check, not merely raise an exception or time out.

JSON records every failed check, scenario fingerprint, seed, metadata, expected and observed facts,
mutation manifest and execution time. pytest emits ordinary JUnit XML. Negative reports are expected
to fail; the benchmark wrapper succeeds only when the failure is the intended detected defect.

Two additional integration cases exercise durable resume and queue crash boundaries with real
processes. Runtime timestamps and message scheduling can differ; input and mutation fingerprints,
final canonical state and expected assertion outcomes must remain reproducible.

This is a small seeded-defect experiment. The source resources are unchanged between the clean
and defective pipeline runs; the switches alter application processing. Source validation and
downstream assertions therefore observe different boundaries. The experiment measures whether
the expected application failure is detected, not production incident frequency or clinical safety.

The first implementation measures clean passes, intended defect detection and scenario runtime.
`benchmark.json` marks authoring-effort comparison and standards false-positive rate as unmeasured.
A comparison with handwritten pytest needs the same fixtures, policies, and expected outcomes.
Cold setup, maintenance effort, and detection on a broader corpus remain separate measurements.
