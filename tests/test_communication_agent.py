from tourist_companion_ai.agents.communication_agent import (
    create_communication_agent,
    create_communication_task,
)
from tourist_companion_ai.schemas import CommunicationResponse


TEST_LLM = "gemini/gemini-2.5-flash"


def test_communication_agent_has_required_tools() -> None:
    agent = create_communication_agent(llm=TEST_LLM)

    assert {tool.name for tool in agent.tools} == {
        "compose_chat_message",
        "prepare_voice_script",
        "translate_message",
        "ask_quick_questions",
        "format_alert_message",
        "build_feedback_form",
        "compose_communication_response",
    }


def test_communication_task_requires_structured_response() -> None:
    task = create_communication_task(create_communication_agent(llm=TEST_LLM))

    assert task.output_pydantic is CommunicationResponse
