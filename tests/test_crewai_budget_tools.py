import json
from decimal import Decimal

from tourist_companion_ai.schemas import BudgetStatus
from tourist_companion_ai.tools.crewai_budget_tools import (
    safe_daily_budget_tool,
    trade_off_simulation_tool,
    validate_budget_tool,
)


def test_budget_validation_tool_uses_deterministic_calculator() -> None:
    output = json.loads(
        validate_budget_tool.run(
            total_budget=Decimal("150000"),
            already_spent=Decimal("0"),
            proposed_costs={"hotel": Decimal("145000")},
            emergency_reserve=Decimal("10000"),
        )
    )
    assert output["status"] == BudgetStatus.OVER_BUDGET
    assert output["remaining_budget"] == "5000.00"


def test_safe_daily_budget_tool() -> None:
    output = json.loads(
        safe_daily_budget_tool.run(
            total_budget=Decimal("160000"),
            already_spent=Decimal("90000"),
            days_left=4,
            emergency_reserve=Decimal("20000"),
        )
    )
    assert output["safe_daily_budget"] == "12500.00"


def test_trade_off_tool_returns_ranked_results() -> None:
    output = json.loads(
        trade_off_simulation_tool.run(
            total_budget=Decimal("100000"),
            already_spent=Decimal("20000"),
            proposed_costs={"hotel": Decimal("50000"), "transport": Decimal("25000")},
            emergency_reserve=Decimal("10000"),
            currency="LKR",
            trade_off_options=[
                {"name": "Guesthouse", "adjustments": {"hotel": "-20000"}},
                {"name": "Upgrade", "adjustments": {"hotel": "5000"}},
            ],
        )
    )
    assert output[0]["name"] == "Guesthouse"
