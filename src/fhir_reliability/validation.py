"""Invoke the official HL7 validator. Pydantic models here are NOT FHIR validation."""

import asyncio
import json
import tempfile
from pathlib import Path
from typing import Any

from .models import StandardsResult


class HL7Validator:
    VERSION = "6.5.26"

    def __init__(
        self, jar: Path, *, java: str = "java", terminology: str = "n/a", timeout: float = 180
    ) -> None:
        self.jar = jar.resolve()
        self.java = java
        self.terminology = terminology
        self.timeout = timeout

    async def validate(self, path: Path) -> StandardsResult:
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "outcome.json"
            process = await asyncio.create_subprocess_exec(
                self.java,
                "-Xmx1g",
                "-jar",
                str(self.jar),
                str(path.resolve()),
                "-version",
                "4.0.1",
                "-tx",
                self.terminology,
                "-output",
                str(output),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            try:
                stdout, _ = await asyncio.wait_for(process.communicate(), self.timeout)
            except BaseException as exc:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                if isinstance(exc, TimeoutError):
                    return StandardsResult(
                        status="error", diagnostics={"reason": "validator timed out"}
                    )
                raise
            log = stdout.decode(errors="replace")
            outcomes: list[dict[str, Any]] = []
            if output.exists():
                data = json.loads(output.read_text())
                outcomes = (
                    [data]
                    if data.get("resourceType") == "OperationOutcome"
                    else [
                        e["resource"]
                        for e in data.get("entry", [])
                        if e.get("resource", {}).get("resourceType") == "OperationOutcome"
                    ]
                )
            issues = [issue for outcome in outcomes for issue in outcome.get("issue", [])]
            failed = any(i.get("severity") in {"fatal", "error"} for i in issues)
            status = "failed" if failed else "passed"
            if not outcomes or process.returncode != 0:
                status = "failed" if failed else "error"
            if f"Version {self.VERSION} " not in log:
                status = "error"
            return StandardsResult(
                status=status,
                terminology="disabled (-tx n/a); terminology conformance not established"
                if self.terminology == "n/a"
                else self.terminology,
                diagnostics={
                    "fixture": str(path),
                    "pinned_engine_version": self.VERSION,
                    "exit_code": process.returncode,
                    "issues": issues,
                    "log": log[-12000:],
                },
            )
