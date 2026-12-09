"""Pure transformations: no wall clock, randomness, I/O or mutation of input scenarios."""

from dataclasses import dataclass

from .models import Classification, MutationManifest, RetrievalFault, Scenario


@dataclass(frozen=True)
class InterruptedRetrieval:
    cycle_id: str
    page: int = 2
    attempts: int = 2

    def apply(self, scenario: Scenario) -> Scenario:
        result = scenario.model_copy(deep=True)
        cycle = next(c for c in result.cycles if c.id == self.cycle_id)
        if len(cycle.resources) <= (self.page - 1) * cycle.page_size:
            raise ValueError("fault page must exist")
        cycle.fault = RetrievalFault(page=self.page, attempts=self.attempts)
        result.mutations.append(
            MutationManifest(
                name="interrupted-retrieval",
                seed=scenario.seed,
                description="Transient HTTP 503 after at least one durably staged page",
                preconditions="Paginated Observation search with fault page present",
                expected_effect="Retry budget exhausted; same synchronization resumes from cursor",
                classification=Classification.TRANSPORT,
                evidence=["https://hl7.org/fhir/R4/http.html"],
                parameters={"cycle": self.cycle_id, "page": self.page, "attempts": self.attempts},
            )
        )
        return result


@dataclass(frozen=True)
class DuplicateReplay:
    cycle_id: str

    def apply(self, scenario: Scenario) -> Scenario:
        result = scenario.model_copy(deep=True)
        original = next(c for c in result.cycles if c.id == self.cycle_id)
        replay = original.model_copy(deep=True)
        replay.id += "-replay"
        replay.group = max(c.group for c in result.cycles) + 1
        replay.fault = None
        result.cycles.append(replay)
        # Reject repeated application rather than create ambiguous provider routes.
        Scenario.model_validate(result.model_dump())
        result.mutations.append(
            MutationManifest(
                name="duplicate-replay",
                seed=scenario.seed,
                description="Replay identical logical source resources in a subsequent sync",
                preconditions="Source cycle exists; replay id is unused",
                expected_effect="No additional canonical rows; distinct logical ids stay distinct",
                classification=Classification.APPLICATION,
                evidence=["https://github.com/hapifhir/hapi-fhir/issues/2653"],
                parameters={"cycle": self.cycle_id},
            )
        )
        return result


@dataclass(frozen=True)
class DelayedVersion:
    older_cycle_id: str

    def apply(self, scenario: Scenario) -> Scenario:
        result = DuplicateReplay(self.older_cycle_id).apply(scenario)
        result.cycles[-1].id = self.older_cycle_id + "-delayed"
        result.mutations[-1] = MutationManifest(
            name="delayed-version",
            seed=scenario.seed,
            description="Deliver older opaque version after the explicit authoritative update",
            preconditions="Older cycle and later authoritative source sequence exist",
            expected_effect="History retained; delayed older event cannot replace current state",
            classification=Classification.APPLICATION,
            evidence=["https://github.com/openemr/openemr/issues/12378"],
            parameters={"older_cycle": self.older_cycle_id},
        )
        if not any(
            c.authority_sequence > result.cycles[-1].authority_sequence for c in scenario.cycles
        ):
            raise ValueError("an authoritative newer source sequence is required")
        return result
