"""Standalone CrewAI Communication Agent."""

from __future__ import annotations

import os
from typing import Any

from crewai import Agent, LLM, Task

from tourist_companion_ai.schemas import CommunicationRequest, CommunicationResponse
from tourist_companion_ai.tools.communication_engine import (
    compose_communication_response,
    parse_communication_prompt,
)
from tourist_companion_ai.tools.crewai_communication_tools import (
    AlertMessageTool,
    ChatTool,
    CommunicationEvaluationTool,
    FeedbackFormTool,
    QuickQuestionTool,
    TranslationTool,
    VoiceTool,
)

DEFAULT_MODEL = "gemini/gemini-2.5-flash"


def create_communication_agent(llm: Any | None = None) -> Agent:
    configured_llm = llm or LLM(
        model=os.getenv("CREWAI_MODEL", DEFAULT_MODEL),
        temperature=0.1,
    )
    return Agent(
        role="Communication Agent",
        goal=(
            "Convert internal agent outputs into simple traveller-facing messages, "
            "short questions, translations, alerts, and feedback prompts without "
            "making planning decisions."
        ),
        backstory=(
            "You are the final user-facing layer of the travel assistant. You do "
            "not change routes, budgets, or risks; you present decisions clearly "
            "and ask for confirmation when a plan change is needed."
        ),
        tools=[
            ChatTool(),
            VoiceTool(),
            TranslationTool(),
            QuickQuestionTool(),
            AlertMessageTool(),
            FeedbackFormTool(),
            CommunicationEvaluationTool(),
        ],
        llm=configured_llm,
        verbose=False,
        allow_delegation=False,
    )


def create_communication_task(agent: Agent) -> Task:
    return Task(
        description=(
            "Format this communication request:\n{request_json}\n\n"
            "You MUST call compose_chat_message for chat output. Use "
            "ask_quick_questions for feedback requests, translate_message when a "
            "non-English language is requested, format_alert_message for alerts, "
            "and compose_communication_response for the final structured output. "
            "Do not make itinerary, budget, or risk decisions."
        ),
        expected_output=(
            "A schema-valid CommunicationResponse with a clear message, optional "
            "short questions, confirmation flag, alert level, and language."
        ),
        agent=agent,
        output_pydantic=CommunicationResponse,
    )


def run_communication_agent(request: CommunicationRequest) -> CommunicationResponse:
    """Run deterministic user-facing communication formatting."""
    return compose_communication_response(request)


def run_communication_prompt(
    prompt: str,
    source_payload: dict[str, Any] | None = None,
) -> CommunicationResponse:
    request = parse_communication_prompt(prompt, source_payload)
    return run_communication_agent(request)
