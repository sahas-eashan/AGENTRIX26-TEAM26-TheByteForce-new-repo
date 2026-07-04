from decimal import Decimal

import pytest

from tourist_companion_ai.schemas import BudgetScenario, BudgetStatus, TradeOffOption
from tourist_companion_ai.tools import simulate_trade_offs


def scenario() -> BudgetScenario:
    return BudgetScenario.model_validate(
        {
            "total_budget": 100_000,
            "already_spent": 20_000,
            "proposed_costs": {"hotel": 50_000, "transport": 25_000},
            "emergency_reserve": 10_000,
            "currency": "LKR",
            "trade_off_options": [
                {"name": "Small transport saving", "adjustments": {"transport": -5_000}},
                {"name": "Guesthouse", "adjustments": {"hotel": -20_000}},
                {"name": "Hotel upgrade", "adjustments": {"hotel": 5_000}},
            ],
        }
    )


def test_trade_offs_are_ranked_by_budget_safety() -> None:
    results = simulate_trade_offs(scenario())
    assert [item.name for item in results] == [
        "Guesthouse",
        "Small transport saving",
        "Hotel upgrade",
    ]
    assert results[0].decision.status == BudgetStatus.WITHIN_BUDGET
    assert results[1].decision.status == BudgetStatus.TIGHT
    assert results[2].decision.status == BudgetStatus.OVER_BUDGET


def test_trade_off_does_not_mutate_original_costs() -> None:
    original = scenario()
    simulate_trade_offs(original)
    assert original.proposed_costs["hotel"] == Decimal("50000")


def test_trade_off_cannot_make_category_negative() -> None:
    invalid = scenario().model_copy(
        update={
            "trade_off_options": [
                TradeOffOption(name="Impossible saving", adjustments={"hotel": -60_000})
            ]
        }
    )
    with pytest.raises(ValueError, match="cost negative"):
        simulate_trade_offs(invalid)
