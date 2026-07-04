from tourist_companion_ai.agents.planning_personalization import (
    PlanningPersonalizationCrew,
)
from tourist_companion_ai.schemas import PlanningNarrative


TEST_LLM = "gemini/gemini-2.5-flash"


def test_planning_agent_has_required_decorator_tools(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_MODEL", TEST_LLM)
    agent = PlanningPersonalizationCrew().planning_personalization_agent()
    assert {tool.name for tool in agent.tools} == {
        "read_user_context",
        "read_profile_db",
        "merge_preference_memory",
        "retrieve_destinations",
        "estimate_map_distance",
        "check_itinerary_feasibility",
        "schedule_itinerary_time",
    }


def test_planning_task_requires_narrative_schema(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_MODEL", TEST_LLM)
    task = PlanningPersonalizationCrew().review_itinerary()
    assert task.output_pydantic is PlanningNarrative
