import argparse
import asyncio
import importlib
import json
from pathlib import Path
from typing import Any

from .models import Scenario
from .provider import WireMockProvider, wiremock_mappings
from .runner import ScenarioRunner
from .validation import HL7Validator


def main() -> None:
    parser = argparse.ArgumentParser(description="FHIR R4 integration reliability artifacts")
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export", help="export scenario and ordinary WireMock mappings")
    export.add_argument("scenario", type=Path)
    export.add_argument("--base-url", default="http://localhost:8089")
    export.add_argument("--output", type=Path, required=True)
    validate = commands.add_parser("validate", help="invoke pinned official HL7 validator")
    validate.add_argument("fixture", type=Path)
    validate.add_argument("--jar", type=Path, required=True)
    validate.add_argument("--java", default="java")
    validate.add_argument("--terminology", default="n/a")
    validate.add_argument("--output", type=Path, required=True)
    run = commands.add_parser(
        "run", help="run a scenario against an externally supplied adapter factory"
    )
    run.add_argument("scenario", type=Path)
    run.add_argument("--adapter", required=True, help="Python module:factory")
    run.add_argument(
        "--adapter-config", type=Path, help="JSON keyword arguments for adapter factory"
    )
    run.add_argument("--provider-url", default="http://localhost:8089")
    run.add_argument("--response-base-url", help="Provider URL reachable by the target application")
    run.add_argument("--report", type=Path, required=True)
    run.add_argument("--validator-jar", type=Path)
    run.add_argument("--java", default="java")
    args = parser.parse_args()
    if args.command == "validate":
        result = asyncio.run(
            HL7Validator(args.jar, java=args.java, terminology=args.terminology).validate(
                args.fixture
            )
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(result.model_dump_json(indent=2) + "\n")
        raise SystemExit(0 if result.status == "passed" else 1)
    scenario = Scenario.model_validate_json(args.scenario.read_text())
    if args.command == "export":
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "manifest.json").write_text(scenario.model_dump_json(indent=2) + "\n")
        mappings = args.output / "mappings"
        mappings.mkdir(exist_ok=True)
        for i, mapping in enumerate(wiremock_mappings(scenario, args.base_url)):
            (mappings / f"{i:04d}.json").write_text(json.dumps(mapping, indent=2) + "\n")
        print(f"Exported {scenario.id}: {scenario.fingerprint()}")
        return
    module, name = args.adapter.split(":", 1)
    config: dict[str, Any] = (
        json.loads(args.adapter_config.read_text()) if args.adapter_config else {}
    )
    adapter = getattr(importlib.import_module(module), name)(**config)
    validator = HL7Validator(args.validator_jar, java=args.java) if args.validator_jar else None
    report = asyncio.run(
        ScenarioRunner(
            WireMockProvider(args.provider_url, response_base_url=args.response_base_url),
            validator=validator,
        ).execute(scenario, adapter, report_path=args.report)
    )
    print(f"{scenario.id}: {'PASS' if report.passed else 'FAIL'}")
    raise SystemExit(0 if report.passed else 1)


if __name__ == "__main__":
    main()
