"""Decorator-defined CrewAI Distance & Cost Evaluation Agent."""

import os

from crewai import Agent, Crew, LLM, Process, Task
from crewai.project import CrewBase, agent, crew, task

from tourist_companion_ai.schemas import (
    DistanceCostNarrative,
    DistanceCostRequest,
    DistanceCostResponse,
)
from tourist_companion_ai.tools.crewai_distance_cost_tools import (
    distance_cost_evaluation_tool,
    live_distance_cost_evaluation_tool,
    live_geocode_location_tool,
    live_osrm_route_tool,
    location_lookup_tool,
    nearby_location_tool,
    public_transport_cost_tool,
    ride_fare_estimate_tool,
    route_optimization_tool,
    taxi_fare_estimate_tool,
    transport_comparison_tool,
)
from tourist_companion_ai.tools.distance_cost_engine import evaluate_distance_cost


@CrewBase
class DistanceCostCrew:
    """CrewAI project that explains authoritative route and fare evidence."""

    @agent
    def distance_cost_agent(self) -> Agent:
        """Create the distance and transport-cost specialist."""
        return Agent(
            role="Distance & Cost Evaluation Agent",
            goal=(
                "Explain and compare realistic Sri Lanka routes using authoritative "
                "distance, duration, feasibility, reference fare evidence, and live "
                "Nominatim/OSRM route evidence when explicitly requested."
            ),
            backstory=(
                "You are a Sri Lankan transport routing specialist. Deterministic tools "
                "are authoritative for reference-dataset requests. For live-provider "
                "requests, Nominatim geocoding and OSRM driving routes are authoritative. "
                "Reference fares are estimates, not live operator quotes or bookings."
            ),
            tools=[
                location_lookup_tool,
                nearby_location_tool,
                route_optimization_tool,
                public_transport_cost_tool,
                taxi_fare_estimate_tool,
                ride_fare_estimate_tool,
                live_geocode_location_tool,
                live_osrm_route_tool,
                transport_comparison_tool,
                distance_cost_evaluation_tool,
                live_distance_cost_evaluation_tool,
            ],
            llm=LLM(model=os.environ["CREWAI_MODEL"], temperature=0.1),
            verbose=False,
            allow_delegation=False,
        )

    @task
    def review_distance_cost(self) -> Task:
        """Create the narrative review task for immutable route evidence."""
        return Task(
            description=(
                "Review this route request:\n{request_json}\n\n"
                "Review this authoritative route and cost evidence:\n{evidence_json}\n\n"
                "Explain the recommendation and trade-offs. Do not modify or invent route "
                "segments, distances, times, fare estimates, warnings, or option indexes. "
                "If request.data_source is live_provider, use evaluate_live_distance_cost "
                "and identify Nominatim/OSRM as the live map providers. Clearly identify "
                "fares as estimates rather than live quotes."
            ),
            expected_output=(
                "A DistanceCostNarrative with an evidence-grounded explanation and recommendations."
            ),
            agent=self.distance_cost_agent(),
            output_pydantic=DistanceCostNarrative,
        )

    @crew
    def crew(self) -> Crew:
        """Assemble the standalone sequential distance and cost crew."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=False,
        )


def run_distance_cost_agent(request: DistanceCostRequest) -> DistanceCostResponse:
    """Evaluate deterministic route evidence and add a CrewAI explanation."""
    evidence = evaluate_distance_cost(request)
    result = DistanceCostCrew().crew().kickoff(
        inputs={
            "request_json": request.model_dump_json(indent=2),
            "evidence_json": evidence.model_dump_json(indent=2),
        }
    )
    narrative = result.pydantic
    if not isinstance(narrative, DistanceCostNarrative):
        raise RuntimeError("CrewAI did not return the required DistanceCostNarrative")
    return evidence.model_copy(
        update={
            "agent_explanation": narrative.explanation,
            "agent_recommendations": narrative.recommendations,
        }
    )
