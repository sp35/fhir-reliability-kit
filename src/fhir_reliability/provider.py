"""Emit ordinary WireMock mappings; no custom HTTP mock server."""

import hashlib
from urllib.parse import urlencode

import httpx

from .models import Cycle, Resource, Scenario


def first_url(base_url: str, cycle: Cycle) -> str:
    return (
        base_url.rstrip("/")
        + "/fhir/Observation?"
        + urlencode({"patient": cycle.patient_id, "_count": cycle.page_size})
    )


def wiremock_mappings(scenario: Scenario, base_url: str) -> list[Resource]:
    mappings: list[Resource] = []
    for patient in scenario.patients:
        mappings.append(
            {
                "request": {
                    "method": "GET",
                    "url": f"/fhir/Patient/{patient.resource['id']}",
                    "headers": {"X-FRK-Source": {"equalTo": patient.source}},
                },
                "response": {
                    "status": 200,
                    "jsonBody": patient.resource,
                    "headers": {"Content-Type": "application/fhir+json"},
                },
            }
        )
    for cycle in scenario.cycles:
        pages = [
            cycle.resources[i : i + cycle.page_size]
            for i in range(0, len(cycle.resources), cycle.page_size)
        ] or [[]]
        token = hashlib.sha256(f"{scenario.seed}:{cycle.id}".encode()).hexdigest()[:20]
        paths = [first_url("", cycle)] + [
            f"/fhir/pages/{token}-{i}" for i in range(2, len(pages) + 1)
        ]
        for page, resources in enumerate(pages, start=1):
            path = paths[page - 1]
            request = {
                "method": "GET",
                "url": path,
                "headers": {"X-FRK-Cycle": {"equalTo": cycle.id}},
            }
            bundle: Resource = {
                "resourceType": "Bundle",
                "type": "searchset",
                "total": len(cycle.resources),
                "link": [{"relation": "self", "url": base_url + path}],
                "entry": [
                    {
                        "fullUrl": f"{base_url}/fhir/{r['resourceType']}/{r['id']}",
                        "resource": r,
                        "search": {"mode": "match"},
                    }
                    for r in resources
                ],
            }
            if page < len(pages):
                bundle["link"].append({"relation": "next", "url": base_url + paths[page]})
            response = {
                "status": 200,
                "jsonBody": bundle,
                "headers": {
                    "Content-Type": "application/fhir+json",
                    "X-FRK-Authority-Sequence": str(cycle.authority_sequence),
                },
            }
            mapping: Resource = {"request": request, "response": response}
            fault = cycle.fault
            if fault and fault.page == page:
                state_name = f"{cycle.id}-page-{page}"
                for attempt in range(fault.attempts):
                    mappings.append(
                        {
                            "scenarioName": state_name,
                            "requiredScenarioState": "Started" if attempt == 0 else str(attempt),
                            "newScenarioState": str(attempt + 1),
                            "request": request,
                            "response": {
                                "status": fault.status,
                                "fixedDelayMilliseconds": fault.delay_ms,
                            },
                        }
                    )
                mapping.update(
                    {"scenarioName": state_name, "requiredScenarioState": str(fault.attempts)}
                )
            mappings.append(mapping)
    return mappings


class WireMockProvider:
    def __init__(self, base_url: str, *, response_base_url: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.response_base_url = (response_base_url or base_url).rstrip("/")

    async def configure(self, scenario: Scenario) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            (await client.post(self.base_url + "/__admin/reset")).raise_for_status()
            for mapping in wiremock_mappings(scenario, self.response_base_url):
                (
                    await client.post(self.base_url + "/__admin/mappings", json=mapping)
                ).raise_for_status()
