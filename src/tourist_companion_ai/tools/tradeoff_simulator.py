"""Deterministic comparison of proposed budget trade-offs."""

from decimal import Decimal

from tourist_companion_ai.schemas import (
    BudgetScenario,
    BudgetStatus,
    TradeOffEvaluation,
)
from tourist_companion_ai.tools.budget_calculator import calculate_budget


_STATUS_ORDER = {
    BudgetStatus.WITHIN_BUDGET: 0,
    BudgetStatus.TIGHT: 1,
    BudgetStatus.OVER_BUDGET: 2,
}


def simulate_trade_offs(scenario: BudgetScenario) -> list[TradeOffEvaluation]:
    """Apply and rank named category adjustments without mutating the scenario."""
    evaluations: list[TradeOffEvaluation] = []
    for option in scenario.trade_off_options:
        adjusted = dict(scenario.proposed_costs)
        for category, change in option.adjustments.items():
            new_cost = adjusted.get(category, Decimal("0")) + change
            if new_cost < 0:
                raise ValueError(
                    f"trade-off '{option.name}' makes '{category}' cost negative"
                )
            adjusted[category] = new_cost

        decision = calculate_budget(
            total_budget=scenario.total_budget,
            already_spent=scenario.already_spent,
            proposed_costs=adjusted,
            emergency_reserve=scenario.emergency_reserve,
        )
        evaluations.append(
            TradeOffEvaluation(
                name=option.name,
                adjusted_costs=adjusted,
                decision=decision,
            )
        )

    return sorted(
        evaluations,
        key=lambda item: (
            _STATUS_ORDER[item.decision.status],
            -item.decision.remaining_budget,
            item.name,
        ),
    )

