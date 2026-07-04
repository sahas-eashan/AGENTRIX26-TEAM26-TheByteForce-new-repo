"""Decorator-defined standalone CrewAI Budget Guardian crew."""

import os

from crewai import Agent, Crew, LLM, Process, Task
from crewai.project import CrewBase, agent, crew, task

from tourist_companion_ai.schemas import (
    BudgetGuardianNarrative,
    BudgetGuardianResponse,
    BudgetScenario,
)
from tourist_companion_ai.tools.budget_calculator import calculate_budget
from tourist_companion_ai.tools.crewai_budget_tools import (
    safe_daily_budget_tool,
    trade_off_simulation_tool,
    validate_budget_tool,
)
from tourist_companion_ai.tools.tradeoff_simulator import simulate_trade_offs

@CrewBase
class BudgetGuardianCrew:
    """CrewAI project containing the Budget Guardian agent and evaluation task."""

    @agent
    def budget_guardian(self) -> Agent:
        """Create the specialist agent with its deterministic budget tools."""
        configured_llm = LLM(
            model=os.environ["CREWAI_MODEL"],
            temperature=0.1,
        )
        return Agent(
            role="Budget Guardian",
            goal=(
                "Protect the tourist's total budget and emergency reserve while "
                "giving concrete, practical spending trade-offs."
            ),
            backstory=(
                "You are a careful Sri Lankan travel budget analyst. Python tools, "
                "not mental arithmetic, are the sole authority for every monetary "
                "total and status. You never invent costs or exchange rates."
            ),
            tools=[
                validate_budget_tool,
                safe_daily_budget_tool,
                trade_off_simulation_tool,
            ],
            llm=configured_llm,
            verbose=False,
            allow_delegation=False,
        )

    @task
    def evaluate_budget(self) -> Task:
        """Create the task that asks the agent for narrative budget guidance."""
        return Task(
            description=(
                "Evaluate this budget scenario:\n{scenario_json}\n\n"
                "You MUST call validate_budget. If days_left is present, also call "
                "calculate_safe_daily_budget. If trade_off_options are present, call "
                "simulate_budget_trade_offs. Use their results to explain whether the "
                "plan is safe, tight, or over budget. When over budget, recommend "
                "concrete options that protect the full emergency reserve. Return only "
                "the explanation and recommended actions; Python will attach all "
                "authoritative numeric results. Do not invent prices or rates."
            ),
            expected_output=(
                "A schema-valid BudgetGuardianNarrative containing a short explanation "
                "and practical recommended actions."
            ),
            agent=self.budget_guardian(),
            output_pydantic=BudgetGuardianNarrative,
        )

    @crew
    def crew(self) -> Crew:
        """Assemble the single-agent crew using sequential execution."""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=False,
        )


def run_budget_guardian(
    scenario: BudgetScenario,
) -> BudgetGuardianResponse:
    """Execute the crew and combine its narrative with authoritative calculations."""
    result = BudgetGuardianCrew().crew().kickoff(
        inputs={"scenario_json": scenario.model_dump_json(indent=2)}
    )

    narrative = result.pydantic
    if not isinstance(narrative, BudgetGuardianNarrative):
        raise RuntimeError("CrewAI did not return the required BudgetGuardianNarrative")
    return compose_budget_response(scenario, narrative)


def compose_budget_response(
    scenario: BudgetScenario,
    narrative: BudgetGuardianNarrative,
) -> BudgetGuardianResponse:
    """Combine LLM prose with authoritative deterministic financial results."""
    decision = calculate_budget(
        scenario.total_budget,
        scenario.already_spent,
        scenario.proposed_costs,
        scenario.emergency_reserve,
    )
    return BudgetGuardianResponse(
        decision=decision,
        explanation=narrative.explanation,
        recommended_actions=narrative.recommended_actions,
        compared_alternatives=simulate_trade_offs(scenario),
    )
