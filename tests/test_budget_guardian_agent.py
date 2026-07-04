from tourist_companion_ai.agents.budget_guardian import (
    BudgetGuardianCrew,
    compose_budget_response,
)
from tourist_companion_ai.schemas import (
    BudgetGuardianNarrative,
    BudgetScenario,
    BudgetStatus,
)


TEST_LLM = "gemini/gemini-2.5-flash"


def test_agent_has_all_deterministic_tools(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_MODEL", TEST_LLM)
    agent = BudgetGuardianCrew().budget_guardian()
    assert {tool.name for tool in agent.tools} == {
        "validate_budget",
        "calculate_safe_daily_budget",
        "simulate_budget_trade_offs",
    }


def test_task_requires_structured_response(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_MODEL", TEST_LLM)
    task = BudgetGuardianCrew().evaluate_budget()
    assert task.output_pydantic is BudgetGuardianNarrative


def test_python_composes_authoritative_financial_results() -> None:
    scenario = BudgetScenario.model_validate(
        {
            "total_budget": 150_000,
            "proposed_costs": {"hotel": 145_000},
            "emergency_reserve": 10_000,
            "currency": "LKR",
            "trade_off_options": [
                {"name": "Guesthouse", "adjustments": {"hotel": -10_000}}
            ],
        }
    )
    response = compose_budget_response(
        scenario,
        BudgetGuardianNarrative(
            explanation="The plan needs a lower-cost hotel.",
            recommended_actions=["Choose the guesthouse."],
        ),
    )
    assert response.decision.status == BudgetStatus.OVER_BUDGET
    assert response.decision.remaining_budget == 5_000
    assert response.compared_alternatives[0].decision.status == BudgetStatus.TIGHT
