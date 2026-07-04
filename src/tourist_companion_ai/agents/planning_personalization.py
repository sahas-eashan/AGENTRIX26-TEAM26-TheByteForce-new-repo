"""Decorator-defined CrewAI Planning & Personalization Agent."""

import os

from crewai import Agent, Crew, LLM, Process, Task
from crewai.project import CrewBase, agent, crew, task

from tourist_companion_ai.agents.budget_guardian import run_budget_guardian
from tourist_companion_ai.schemas import (
    PlanningAgentResponse,
    PlanningNarrative,
    PlanningRequest,
)
from tourist_companion_ai.tools.crewai_planning_tools import (
    destination_rag_tool,
    itinerary_feasibility_tool,
    map_distance_tool,
    preference_memory_tool,
    read_profile_db_tool,
    read_user_context_tool,
    time_scheduling_tool,
)
from tourist_companion_ai.tools.planning_engine import (
    build_planning_response,
    parse_planning_prompt,
)


@CrewBase
class PlanningPersonalizationCrew:
    """CrewAI project that reviews an authoritative personalized itinerary draft."""

    @agent
    def planning_personalization_agent(self) -> Agent:
        """Create the Sri Lanka planning specialist with decorator-defined tools."""
        return Agent(
            role="Planning & Personalization Agent",
            goal=(
                "Review geographically realistic Sri Lanka itinerary drafts and explain "
                "how they match preferences, constraints, timing, and validated budget."
            ),
            backstory=(
                "You are a Sri Lanka travel planner. Deterministic tools and supplied "
                "evidence are authoritative for destinations, travel time, costs, and "
                "feasibility. You never finalize or book an itinerary."
            ),
            tools=[
                read_profile_db_tool,
                read_user_context_tool,
                preference_memory_tool,
                destination_rag_tool,
                map_distance_tool,
                itinerary_feasibility_tool,
                time_scheduling_tool,
            ],
            llm=LLM(model=os.environ["CREWAI_MODEL"], temperature=0.2),
            verbose=False,
            allow_delegation=False,
        )

    @task
    def review_itinerary(self) -> Task:
        """Create the narrative review task for an immutable itinerary draft."""
        return Task(
            description=(
                "Review this validated request:\n{request_json}\n\n"
                "Review this authoritative draft:\n{authoritative_json}\n\n"
                "Explain how the draft reflects user preferences and identify practical "
                "improvements. Do not change cities, times, costs, route legs, feasibility, "
                "or the Budget Guardian decision. State that this is a draft, not a final "
                "confirmation or booking."
            ),
            expected_output=(
                "A PlanningNarrative with an evidence-grounded explanation and recommendations."
            ),
            agent=self.planning_personalization_agent(),
            output_pydantic=PlanningNarrative,
        )

    @crew
    def crew(self) -> Crew:
        """Assemble the standalone sequential planning crew."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=False,
        )


def run_planning_agent(request: PlanningRequest) -> PlanningAgentResponse:
    """Build an authoritative draft, validate its budget, and add a CrewAI review."""
    authoritative = build_planning_response(request, budget_runner=run_budget_guardian)
    result = PlanningPersonalizationCrew().crew().kickoff(
        inputs={
            "request_json": request.model_dump_json(indent=2),
            "authoritative_json": authoritative.model_dump_json(indent=2),
        }
    )
    narrative = result.pydantic
    if not isinstance(narrative, PlanningNarrative):
        raise RuntimeError("CrewAI did not return the required PlanningNarrative")
    return authoritative.model_copy(
        update={
            "planning_explanation": narrative.explanation,
            "planning_recommendations": narrative.recommendations,
            "is_final_confirmation": False,
        }
    )


def run_planning_prompt(prompt: str, user_id: str | None = None) -> PlanningAgentResponse:
    """Parse a standalone natural-language planning prompt and run the planning crew."""
    return run_planning_agent(parse_planning_prompt(prompt, user_id=user_id))
