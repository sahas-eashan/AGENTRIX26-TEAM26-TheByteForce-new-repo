"""Standalone CrewAI Monitoring & Replanning Agent."""

from __future__ import annotations

import os
from typing import Any

from crewai import Agent, LLM, Task

from tourist_companion_ai.schemas import MonitoringReplanRequest, MonitoringReplanResponse
from tourist_companion_ai.tools.crewai_monitoring_replanning_tools import (
    BudgetStatusTool,
    FeedbackTool,
    ItineraryUpdateTool,
    MonitoringReplanEvaluationTool,
    NotificationTool,
    ReplanningTool,
    TripProgressTool,
)
from tourist_companion_ai.tools.monitoring_replanning_engine import (
    evaluate_monitoring_replan,
    parse_monitoring_prompt,
)

DEFAULT_MODEL = "gemini/gemini-2.5-flash"


def create_monitoring_replanning_agent(llm: Any | None = None) -> Agent:
    configured_llm = llm or LLM(
        model=os.getenv("CREWAI_MODEL", DEFAULT_MODEL),
        temperature=0.1,
    )
    return Agent(
        role="Monitoring & Replanning Agent",
        goal=(
            "Monitor trip progress, user feedback, budget status, and external "
            "changes, then trigger proactive itinerary replanning when needed."
        ),
        backstory=(
            "You are a proactive Sri Lankan travel operations agent. You explain "
            "why replanning is needed, generate safe alternatives, consult the "
            "budget check, and return an updated draft plan for user confirmation."
        ),
        tools=[
            TripProgressTool(),
            FeedbackTool(),
            BudgetStatusTool(),
            ReplanningTool(),
            NotificationTool(),
            ItineraryUpdateTool(),
            MonitoringReplanEvaluationTool(),
        ],
        llm=configured_llm,
        verbose=False,
        allow_delegation=False,
    )


def create_monitoring_replanning_task(agent: Agent) -> Task:
    return Task(
        description=(
            "Evaluate this monitoring/replanning request:\n{request_json}\n\n"
            "You MUST call get_trip_progress, get_budget_status, propose_replan, "
            "build_itinerary_update, create_replan_notification, and "
            "evaluate_monitoring_replan. If feedback is present, call "
            "record_feedback_signal. Copy the deterministic final output exactly. "
            "Always explain why replanning is needed, include alternatives, include "
            "the budget decision, and produce an updated draft plan."
        ),
        expected_output=(
            "A schema-valid MonitoringReplanResponse with the trigger, reason, "
            "budget decision, alternatives, updated itinerary, and notification."
        ),
        agent=agent,
        output_pydantic=MonitoringReplanResponse,
    )


def run_monitoring_replanning_agent(
    request: MonitoringReplanRequest,
) -> MonitoringReplanResponse:
    """Run deterministic monitoring and replanning over mock data."""
    return evaluate_monitoring_replan(request)


def run_monitoring_replanning_prompt(prompt: str) -> MonitoringReplanResponse:
    request = parse_monitoring_prompt(prompt)
    return run_monitoring_replanning_agent(request)
