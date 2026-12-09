"""Export one reference scenario for the toolkit CLI, from a repository checkout."""

import argparse
from pathlib import Path

from reference_app.scenarios import corpus


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=list("ABCDE"), default="B")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, default=Path("reports/scenario.json"))
    args = parser.parse_args()
    scenario = corpus(args.seed)[args.case]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(scenario.model_dump_json(indent=2) + "\n")
    print(f"{scenario.id}: {args.output} (fingerprint {scenario.fingerprint()})")


if __name__ == "__main__":
    main()
