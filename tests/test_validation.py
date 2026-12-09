import sys

import pytest

from fhir_reliability.validation import HL7Validator


@pytest.mark.asyncio(loop_scope="session")
@pytest.mark.parametrize("severity,expected", [("error", "failed"), ("warning", "passed")])
async def test_operation_outcome_severity_overrides_zero_exit_status(tmp_path, severity, expected):
    # This simulates CLI process output to test the wrapper. It is not fixture validation.
    fake_java = tmp_path / "java"
    fake_java.write_text(
        f"#!{sys.executable}\n"
        "import json,sys\n"
        "from pathlib import Path\n"
        "print('FHIR Validation tool Version 6.5.26 test-process')\n"
        "destination=Path(sys.argv[sys.argv.index('-output')+1])\n"
        f"destination.write_text(json.dumps({{'resourceType':'OperationOutcome',"
        f"'issue':[{{'severity':'{severity}','code':'invalid'}}]}}))\n"
    )
    fake_java.chmod(0o755)
    result = await HL7Validator(tmp_path / "unused.jar", java=str(fake_java)).validate(
        tmp_path / "input.json"
    )
    assert result.status == expected
    assert result.diagnostics["exit_code"] == 0


@pytest.mark.asyncio(loop_scope="session")
async def test_missing_validator_output_is_an_error(tmp_path):
    fake_java = tmp_path / "java"
    fake_java.write_text(f"#!{sys.executable}\nprint('FHIR Validation tool Version 6.5.26 test')\n")
    fake_java.chmod(0o755)
    result = await HL7Validator(tmp_path / "unused.jar", java=str(fake_java)).validate(
        tmp_path / "input.json"
    )
    assert result.status == "error"
