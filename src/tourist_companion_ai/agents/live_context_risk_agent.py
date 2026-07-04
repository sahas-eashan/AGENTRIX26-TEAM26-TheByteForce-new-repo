"""Standalone CrewAI Live Context & Risk Agent."""

from __future__ import annotations

import os
from typing import Any

from crewai import Agent, LLM, Task

from tourist_companion_ai.schemas import (
    LiveContextRiskRequest,
    LiveContextRiskResponse,
)
from tourist_companion_ai.tools.crewai_live_context_tools import (
    AttractionStatusTool,
    CultureEtiquetteRAGTool,
    EventFestivalTool,
    LiveContextRiskEvaluationTool,
    SafetyAdvisoryTool,
    TransportDisruptionTool,
    WeatherTool,
)
from tourist_companion_ai.tools.live_context_engine import (
    evaluate_live_context_risk,
    parse_live_context_prompt,
)

DEFAULT_MODEL = "gemini/gemini-2.5-flash"


def create_live_context_risk_agent(llm: Any | None = None) -> Agent:
    configured_llm = llm or LLM(
        model=os.getenv("CREWAI_MODEL", DEFAULT_MODEL),
        temperature=0.1,
    )
    return Agent(
        role="Live Context & Risk Agent",
        goal=(
            "Identify weather, safety, attraction, transport, event, and cultural "
            "risks that affect a tourist plan, then decide whether the plan can "
            "continue, should be modified, or should be replaced."
        ),
        backstory=(
            "You are a cautious Sri Lankan travel risk analyst. You use tools for "
            "dynamic context and never give generic warnings without a concrete "
            "decision and action."
        ),
        tools=[
            WeatherTool(),
            SafetyAdvisoryTool(),
            AttractionStatusTool(),
            TransportDisruptionTool(),
            EventFestivalTool(),
            CultureEtiquetteRAGTool(),
            LiveContextRiskEvaluationTool(),
        ],
        llm=configured_llm,
        verbose=False,
        allow_delegation=False,
    )


def create_live_context_risk_task(agent: Agent) -> Task:
    return Task(
        description=(
            "Evaluate this live-context risk request:\n{request_json}\n\n"
            "You MUST call check_weather, check_safety_advisory, "
            "check_attraction_status, check_transport_disruption, "
            "check_event_festival, and retrieve_culture_etiquette. Then call "
            "evaluate_live_context_risk and copy its final risk_level, decision, "
            "should_replan value, recommended actions, and findings exactly. "
            "Do not give generic warnings; say whether the plan can continue, "
            "should be modified, or should be replaced."
        ),
        expected_output=(
            "A schema-valid LiveContextRiskResponse containing tool findings, "
            "RiskReport, decision, replan flag, and concrete recommended actions."
        ),
        agent=agent,
        output_pydantic=LiveContextRiskResponse,
    )


def run_live_context_risk_agent(
    request: LiveContextRiskRequest,
) -> LiveContextRiskResponse:
    """Run deterministic live-context risk evaluation over mock data."""
    return evaluate_live_context_risk(request)


def run_live_context_risk_prompt(prompt: str) -> LiveContextRiskResponse:
    request = parse_live_context_prompt(prompt)
    return run_live_context_risk_agent(request)
