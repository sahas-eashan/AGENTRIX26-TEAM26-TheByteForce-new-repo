from tourist_companion_ai.agents.live_context_risk_agent import (
    create_live_context_risk_agent,
    create_live_context_risk_task,
)
from tourist_companion_ai.schemas import LiveContextRiskResponse


TEST_LLM = "gemini/gemini-2.5-flash"


def test_live_context_agent_has_required_tools() -> None:
    agent = create_live_context_risk_agent(llm=TEST_LLM)

    assert {tool.name for tool in agent.tools} == {
        "check_weather",
        "check_safety_advisory",
        "check_attraction_status",
        "check_transport_disruption",
        "check_event_festival",
        "retrieve_culture_etiquette",
        "evaluate_live_context_risk",
    }


def test_live_context_task_requires_structured_response() -> None:
    task = create_live_context_risk_task(create_live_context_risk_agent(llm=TEST_LLM))

    assert task.output_pydantic is LiveContextRiskResponse
