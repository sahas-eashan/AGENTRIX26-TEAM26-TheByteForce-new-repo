from tourist_companion_ai.agents.distance_cost_agent import DistanceCostCrew
from tourist_companion_ai.schemas import DistanceCostNarrative


TEST_LLM = "gemini/gemini-2.5-flash"


def test_distance_cost_agent_has_required_decorator_tools(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_MODEL", TEST_LLM)
    agent = DistanceCostCrew().distance_cost_agent()
    assert {tool.name for tool in agent.tools} == {
        "lookup_locations",
        "find_nearby_locations",
        "optimize_route",
        "estimate_public_transport_cost",
        "estimate_taxi_fare",
        "estimate_ride_fare",
        "geocode_live_location",
        "fetch_live_osrm_route",
        "compare_transport_options",
        "evaluate_distance_cost",
        "evaluate_live_distance_cost",
    }


def test_distance_cost_task_requires_narrative_schema(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_MODEL", TEST_LLM)
    task = DistanceCostCrew().review_distance_cost()
    assert task.output_pydantic is DistanceCostNarrative
