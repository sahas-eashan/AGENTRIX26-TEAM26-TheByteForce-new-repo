"""LLM-backed conversational boundary for the temporary terminal interface."""

from __future__ import annotations

import json
import os
from typing import Literal

from crewai import Agent, Crew, LLM, Process, Task
from crewai.project import CrewBase, agent, crew, task
from pydantic import Field, model_validator

from tourist_companion_ai.schemas import ContractModel

WorkflowName = Literal[
    "initial_planning",
    "booking_budget",
    "proactive_replanning",
    "feedback_learning",
    "distance_cost",
]


class ConsoleTurnDecision(ContractModel):
    """Structured LLM decision for one interactive console turn."""

    kind: Literal["conversation", "workflow", "confirm", "reject"]
    workflow: WorkflowName | None = None
    resolved_request: str | None = None
    origin: str | None = None
    destination: str | None = None
    message: str = Field(min_length=1)

    @model_validator(mode="after")
    def workflow_matches_kind(self) -> "ConsoleTurnDecision":
        """Require a workflow only when the turn starts specialist work."""
        if self.kind == "workflow" and self.workflow is None:
            raise ValueError("workflow is required for a workflow turn")
        if self.kind == "workflow" and not self.resolved_request:
            raise ValueError("resolved_request is required for a workflow turn")
        if self.workflow == "distance_cost" and (not self.origin or not self.destination):
            raise ValueError("distance_cost requires origin and destination")
        if self.kind != "workflow" and self.workflow is not None:
            # Gemini structured output may populate an irrelevant enum field even
            # for conversational turns. It has no routing authority in that case.
            self.workflow = None
            self.resolved_request = None
            self.origin = None
            self.destination = None
        return self


class ConsolePresentation(ContractModel):
    """LLM-authored user-facing presentation of an authoritative workflow result."""

    message: str = Field(min_length=1)
    questions: list[str] = Field(default_factory=list)


@CrewBase
class ConsoleTurnCrew:
    """CrewAI console agent that handles conversation and workflow intent routing."""

    @agent
    def console_agent(self) -> Agent:
        """Create the conversational user-boundary agent."""
        return Agent(
            role="TripLoop Console Communication Agent",
            goal=(
                "Respond naturally to the traveller and route actionable requests to "
                "one exact supervisor workflow without making specialist decisions."
            ),
            backstory=(
                "You are the conversational front door for a Sri Lanka travel assistant. "
                "You are warm and concise. Specialist agents, not you, decide routes, "
                "budgets, risks, or booking proposals."
            ),
            llm=LLM(model=os.environ["CREWAI_MODEL"], temperature=0.2),
            verbose=False,
            allow_delegation=False,
        )

    @task
    def route_turn(self) -> Task:
        """Classify and answer one console turn with structured output."""
        return Task(
            description=(
                "Conversation history:\n{history_json}\n\n"
                "Latest structured workflow result in this console session:\n"
                "{session_context_json}\n\n"
                "A proposal is awaiting confirmation: {pending_confirmation}\n"
                "The latest draft was accepted in this console session: {accepted_in_session}\n"
                "User message:\n{user_message}\n\n"
                "Use the conversation history as active session memory. A short answer such "
                "as '2', 'yes', or a place name may answer the immediately preceding agent "
                "question; combine it with earlier user details instead of treating it as an "
                "unrelated message. Return kind=conversation for greetings, questions, truly "
                "incomplete requests, or general discussion and write the natural reply in "
                "message. Return "
                "kind=confirm or kind=reject only when a proposal is pending and the user "
                "clearly accepts or rejects it. Confirmation records acceptance only in "
                "this running console process. Never say a plan is active, applied, saved, "
                "or persisted. State that it does not create an external booking or payment. "
                "Use the latest structured workflow result to answer follow-up questions "
                "about the draft. Return kind=workflow for a complete "
                "actionable request and choose exactly one workflow: initial_planning for a "
                "new itinerary, distance_cost for direct questions about the best transport "
                "or route between an origin and destination, booking_budget for hotel/restaurant proposals, "
                "proactive_replanning for disruptions or changed plans, and "
                "feedback_learning for completed-trip feedback. Do not perform calculations "
                "or invent travel facts. For every workflow turn, set resolved_request to a "
                "complete standalone request reconstructed from the entire conversation. For "
                "distance_cost also extract origin and destination exactly as the user named them."
                " An initial_planning request is complete only when the conversation gives "
                "trip days, a Sri Lanka starting point, at least one travel interest, and an "
                "explicit budget with its currency. Never return kind=workflow for incomplete "
                "planning input. Return kind=conversation and ask for all missing planning "
                "details together in one concise question."
            ),
            expected_output="A schema-valid ConsoleTurnDecision.",
            agent=self.console_agent(),
            output_pydantic=ConsoleTurnDecision,
        )

    @crew
    def crew(self) -> Crew:
        """Assemble the single-agent console routing crew."""
        return Crew(agents=self.agents, tasks=self.tasks, process=Process.sequential, verbose=False)


@CrewBase
class ConsolePresentationCrew:
    """CrewAI agent that presents immutable supervisor evidence conversationally."""

    @agent
    def presentation_agent(self) -> Agent:
        """Create the evidence-preserving presentation agent."""
        return Agent(
            role="TripLoop Result Communication Agent",
            goal="Present verified supervisor results clearly without changing any decision.",
            backstory=(
                "You translate structured multi-agent output into useful traveller-facing "
                "language. All supplied prices, statuses, routes, risks, and policies are "
                "immutable evidence."
            ),
            llm=LLM(model=os.environ["CREWAI_MODEL"], temperature=0.2),
            verbose=False,
            allow_delegation=False,
        )

    @task
    def present_result(self) -> Task:
        """Create an LLM response grounded only in the supplied workflow context."""
        return Task(
            description=(
                "The user asked:\n{user_message}\n\n"
                "Authoritative workflow context:\n{context_json}\n\n"
                "Write a concise, natural response grounded only in this context. Preserve "
                "all numeric values and decisions exactly. Never invent a price, route, "
                "availability claim, policy, risk, or booking confirmation. Put any useful "
                "follow-up questions in questions. If this is InitialPlanningFlowResult, "
                "show the actual day-by-day draft rather than only summarizing it. For every "
                "day include city, activities, transport, hotel area when present, meal "
                "suggestions when present, estimated cost, and important risk notes. Then "
                "state the validated budget status and ask for confirmation. Explicitly say "
                "the draft is held only in this console session and is not yet persisted or active."
            ),
            expected_output="A schema-valid ConsolePresentation.",
            agent=self.presentation_agent(),
            output_pydantic=ConsolePresentation,
        )

    @crew
    def crew(self) -> Crew:
        """Assemble the single-agent result-presentation crew."""
        return Crew(agents=self.agents, tasks=self.tasks, process=Process.sequential, verbose=False)


def route_console_turn(
    message: str,
    *,
    pending_confirmation: bool,
    accepted_in_session: bool,
    history: list[dict[str, str]],
    session_context: dict | None,
) -> ConsoleTurnDecision:
    """Run the LLM console agent for every interactive user message."""
    result = ConsoleTurnCrew().crew().kickoff(
        inputs={
            "user_message": message,
            "pending_confirmation": str(pending_confirmation).lower(),
            "accepted_in_session": str(accepted_in_session).lower(),
            "history_json": json.dumps(history[-10:], ensure_ascii=False, indent=2),
            "session_context_json": json.dumps(
                session_context or {}, ensure_ascii=False, indent=2, default=str
            ),
        }
    )
    decision = result.pydantic
    if not isinstance(decision, ConsoleTurnDecision):
        raise RuntimeError("CrewAI did not return ConsoleTurnDecision")
    return decision


def present_console_result(message: str, context: dict) -> ConsolePresentation:
    """Run the LLM presentation agent over immutable workflow or validation context."""
    result = ConsolePresentationCrew().crew().kickoff(
        inputs={
            "user_message": message,
            "context_json": json.dumps(context, ensure_ascii=False, indent=2, default=str),
        }
    )
    presentation = result.pydantic
    if not isinstance(presentation, ConsolePresentation):
        raise RuntimeError("CrewAI did not return ConsolePresentation")
    return presentation
