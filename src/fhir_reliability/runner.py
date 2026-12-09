from __future__ import annotations

import asyncio
from pathlib import Path
from time import perf_counter
from typing import Protocol

from .invariants import DEFAULT_INVARIANTS, Invariant
from .models import Cycle, Report, Scenario, Snapshot, StandardsResult, SyncFact
from .provider import WireMockProvider


class TargetAdapter(Protocol):
    async def initialize(self, scenario: Scenario, provider_url: str) -> None: ...
    async def synchronize(self, cycle: Cycle) -> SyncFact: ...
    async def wait_for_completion(self, cycle: Cycle, timeout: float) -> None: ...  # noqa: ASYNC109
    async def snapshot(self, scenario: Scenario) -> Snapshot: ...
    async def reset(self) -> None: ...


class StandardsValidator(Protocol):
    async def validate(self, path: Path) -> StandardsResult: ...


class ScenarioRunner:
    def __init__(
        self,
        provider: WireMockProvider,
        *,
        validator: StandardsValidator | None = None,
        timeout: float = 15,
        recovery_attempts: int = 2,
    ) -> None:
        self.provider = provider
        self.validator = validator
        self.timeout = timeout
        self.recovery_attempts = recovery_attempts

    async def execute(
        self,
        scenario: Scenario,
        adapter: TargetAdapter,
        *,
        invariants: tuple[Invariant, ...] = DEFAULT_INVARIANTS,
        report_path: Path | None = None,
    ) -> Report:
        start = perf_counter()
        standards = []
        observed = None
        checks = []
        error = None
        try:
            if not scenario.expected:
                raise ValueError("independent expected downstream state is required")
            if self.validator:
                for fixture in scenario.clean_fixtures:
                    standards.append(await self.validator.validate(Path(fixture)))
                if any(s.status in {"failed", "error"} for s in standards):
                    raise ValueError("clean fixture failed standards validation")
            else:
                standards = [
                    StandardsResult(
                        status="not_run",
                        diagnostics={
                            "reason": "No official validator configured; "
                            "this is not a standards pass"
                        },
                    )
                ]
            await self.provider.configure(scenario)
            await adapter.initialize(scenario, self.provider.base_url)

            async def run_cycle(cycle: Cycle) -> None:
                for _ in range(self.recovery_attempts + 1):
                    fact = await adapter.synchronize(cycle)
                    if fact.status != "failed":
                        await adapter.wait_for_completion(cycle, self.timeout)
                        return
                raise RuntimeError(f"retrieval recovery exhausted for {cycle.id}")

            for group in sorted({c.group for c in scenario.cycles}):
                # Structured concurrency cancels siblings before any subsequent reset/inspection.
                async with asyncio.TaskGroup() as tasks:
                    for cycle in scenario.cycles:
                        if cycle.group == group:
                            tasks.create_task(run_cycle(cycle))
            observed = await adapter.snapshot(scenario)
            checks = [invariant.evaluate(scenario, observed) for invariant in invariants]
        except Exception as exc:
            error = repr(exc)
            try:
                observed = await adapter.snapshot(scenario)
            except Exception:
                pass
        report = Report(
            scenario_id=scenario.id,
            seed=scenario.seed,
            fingerprint=scenario.fingerprint(),
            input_metadata={"fixtures": scenario.clean_fixtures, "policies": scenario.policies},
            mutations=scenario.mutations,
            standards=standards,
            expected=scenario.expected,
            observed=observed,
            checks=checks,
            duration_seconds=perf_counter() - start,
            execution_error=error,
        )
        if report_path:
            report.write(report_path)
        return report
