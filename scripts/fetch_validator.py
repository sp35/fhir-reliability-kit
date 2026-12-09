"""Fetch exact upstream release and verify its checked-in digest."""

import hashlib
import subprocess
from pathlib import Path

VERSION = "6.5.26"
SHA256 = "3a63b27b228c64aca670d57bcbf11f92440f4a51dbcb8ed27320241bdfde143e"
destination = Path(".cache/validator_cli.jar")
destination.parent.mkdir(exist_ok=True)
if not destination.exists():
    subprocess.run(
        [
            "curl",
            "--fail",
            "--location",
            "--retry",
            "2",
            "--output",
            str(destination),
            f"https://github.com/hapifhir/org.hl7.fhir.core/releases/download/{VERSION}/validator_cli.jar",
        ],
        check=True,
    )
if hashlib.sha256(destination.read_bytes()).hexdigest() != SHA256:
    raise SystemExit("HL7 Validator digest mismatch; refusing to use artifact")
print(destination.resolve())
