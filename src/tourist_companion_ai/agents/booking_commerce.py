"""CrewAI Booking & Commerce Agent for non-binding hotel and restaurant proposals."""

import os

from crewai import Agent, Crew, LLM, Process, Task
from crewai.project import CrewBase, agent, crew, task

from tourist_companion_ai.commerce_schemas import (
    CommerceNarrative,
    CommerceRequest,
    CommerceResponse,
)
from tourist_companion_ai.tools.commerce_tools import (
    collect_commerce_evidence,
    compose_booking_proposal,
)


@CrewBase
class BookingCommerceCrew:
    """Single specialist that ranks immutable commerce provider evidence."""

    @agent
    def booking_commerce_agent(self) -> Agent:
        """Create the proposal-only booking and commerce specialist."""
        return Agent(
            role="Booking and Commerce Proposal Specialist",
            goal=(
                "Rank live hotel or restaurant evidence and explain useful options "
                "without creating reservations, orders, payments, or confirmations."
            ),
            backstory=(
                "You work only from supplied provider evidence. You never invent prices, "
                "availability, policies, images, menus, or identifiers. Every result is "
                "a proposal awaiting separate budget validation and user confirmation."
            ),
            llm=LLM(model=os.environ["CREWAI_MODEL"], temperature=0.1),
            verbose=False,
            allow_delegation=False,
        )

    @task
    def rank_commerce_options(self) -> Task:
        """Ask the specialist to select provider IDs and write concise guidance."""
        return Task(
            description=(
                "Review this validated request:\n{request_json}\n\n"
                "Review this immutable provider evidence:\n{evidence_json}\n\n"
                "Return only provider IDs that occur in the evidence. Select at most one "
                "hotel offer, or up to three restaurants. Do not rewrite external fields. "
                "Do not claim restaurant affordability unless explicit menu price evidence "
                "supports it. State clearly that this is a proposal pending budget validation."
            ),
            expected_output=(
                "A CommerceNarrative containing selected provider IDs, an evidence-grounded "
                "explanation, and proposal-only recommendations."
            ),
            agent=self.booking_commerce_agent(),
            output_pydantic=CommerceNarrative,
        )

    @crew
    def crew(self) -> Crew:
        """Assemble the standalone sequential commerce crew."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=False,
        )


def run_booking_commerce(request: CommerceRequest) -> CommerceResponse:
    """Collect provider facts, run CrewAI ranking, and compose an immutable proposal."""
    evidence = collect_commerce_evidence(request)
    result = BookingCommerceCrew().crew().kickoff(
        inputs={
            "request_json": request.model_dump_json(indent=2),
            "evidence_json": evidence.model_dump_json(indent=2),
        }
    )
    narrative = result.pydantic
    if not isinstance(narrative, CommerceNarrative):
        raise RuntimeError("CrewAI did not return the required CommerceNarrative")
    proposal = compose_booking_proposal(request, evidence, narrative)
    return CommerceResponse(
        evidence=evidence,
        proposal=proposal,
        explanation=narrative.explanation,
        recommendations=narrative.recommendations,
    )
