import argparse
import asyncio
import json
from pathlib import Path

from fhir_reliability.provider import WireMockProvider
from fhir_reliability.runner import ScenarioRunner
from fhir_reliability.validation import HL7Validator

from .adapter import ReferenceAdapter
from .scenarios import DEFECTS, corpus, with_defect


async def run(args: argparse.Namespace) -> int:
    results = []
    validator = HL7Validator(args.validator_jar, java=args.java) if args.validator_jar else None
    runner = ScenarioRunner(
        WireMockProvider(args.provider_url, response_base_url=args.app_provider_url),
        validator=validator,
    )
    for key, scenario in corpus(args.seed).items():
        for defective in [False, True] if args.benchmark else [False]:
            mode = "defective" if defective else "clean"
            case = with_defect(scenario, key) if defective else scenario
            adapter = ReferenceAdapter(
                args.app_url,
                provider_url=args.app_provider_url,
                defects=DEFECTS[key][0] if defective else None,
            )
            report = await runner.execute(
                case, adapter, report_path=args.output / f"{key}-{mode}.json"
            )
            detected = DEFECTS[key][1] in {c.name for c in report.checks if not c.passed}
            expected = (
                (not report.passed and detected and not report.execution_error)
                if defective
                else report.passed
            )
            results.append(
                {
                    "scenario": key,
                    "mode": mode,
                    "expected_outcome": expected,
                    "report_passed": report.passed,
                    "detected": detected,
                    "duration_seconds": report.duration_seconds,
                    "failed_checks": [c.name for c in report.checks if not c.passed],
                    "execution_error": report.execution_error,
                }
            )
            print(
                f"{key} {mode}: {'verified' if expected else 'UNEXPECTED'} "
                f"({report.duration_seconds:.2f}s)"
            )
    summary = {
        "seed": args.seed,
        "results": results,
        "standards_baseline": "run separately against clean source FHIR; "
        "application defects do not change it",
        "authoring_effort_comparison": "not measured",
        "standards_false_positive_rate": "not measured",
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "benchmark.json").write_text(json.dumps(summary, indent=2) + "\n")
    return 0 if all(r["expected_outcome"] for r in results) else 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-url", default="http://localhost:8000")
    parser.add_argument("--provider-url", default="http://localhost:8089")
    parser.add_argument("--app-provider-url", default="http://provider:8080")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=Path("reports"))
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--validator-jar", type=Path)
    parser.add_argument("--java", default="java")
    raise SystemExit(asyncio.run(run(parser.parse_args())))


if __name__ == "__main__":
    main()
