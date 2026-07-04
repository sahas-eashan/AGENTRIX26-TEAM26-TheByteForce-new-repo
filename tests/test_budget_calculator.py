from decimal import Decimal

import pytest

from tourist_companion_ai.schemas import BudgetStatus
from tourist_companion_ai.tools import calculate_budget, calculate_safe_daily_budget


def test_readme_budget_example_is_over_budget() -> None:
    decision = calculate_budget(
        150_000,
        0,
        {"hotel": 60_000, "transport": 40_000, "food": 25_000, "activities": 20_000},
        emergency_reserve=10_000,
    )
    assert decision.proposed_cost == Decimal("145000.00")
    assert decision.remaining_budget == Decimal("5000.00")
    assert decision.status == BudgetStatus.OVER_BUDGET
    assert decision.trade_off_suggestions


def test_plan_with_healthy_margin_is_within_budget() -> None:
    decision = calculate_budget(150_000, 20_000, {"hotel": 40_000, "food": 20_000}, 10_000)
    assert decision.status == BudgetStatus.WITHIN_BUDGET


def test_safe_daily_budget_preserves_reserve() -> None:
    result = calculate_safe_daily_budget(160_000, 90_000, 4, 20_000)
    assert result == Decimal("12500.00")


def test_negative_cost_is_rejected() -> None:
    with pytest.raises(ValueError, match="cannot be negative"):
        calculate_budget(100_000, 0, {"hotel": -1})


def test_days_left_must_be_positive() -> None:
    with pytest.raises(ValueError, match="days_left"):
        calculate_safe_daily_budget(100_000, 0, 0)

