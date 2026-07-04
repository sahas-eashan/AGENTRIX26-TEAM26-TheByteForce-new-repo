from tourist_companion_ai.agents.monitoring_replanning_agent import (
    create_monitoring_replanning_agent,
    create_monitoring_replanning_task,
)
from tourist_companion_ai.schemas import MonitoringReplanResponse


TEST_LLM = "gemini/gemini-2.5-flash"


def test_monitoring_replanning_agent_has_required_tools() -> None:
    agent = create_monitoring_replanning_agent(llm=TEST_LLM)

    assert {tool.name for tool in agent.tools} == {
        "get_trip_progress",
        "record_feedback_signal",
        "get_budget_status",
        "propose_replan",
        "create_replan_notification",
        "build_itinerary_update",
        "evaluate_monitoring_replan",
    }


def test_monitoring_replanning_task_requires_structured_response() -> None:
    task = create_monitoring_replanning_task(
        create_monitoring_replanning_agent(llm=TEST_LLM)
    )

    assert task.output_pydantic is MonitoringReplanResponse
