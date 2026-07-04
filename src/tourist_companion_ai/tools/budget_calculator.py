"""Deterministic budget calculations; no LLM arithmetic required."""

from decimal import Decimal, ROUND_HALF_UP
from typing import Mapping

from tourist_companion_ai.schemas import BudgetDecision, BudgetStatus

MONEY = Decimal("0.01")


def _money(value: Decimal | int | str) -> Decimal:
    """Normalize a numeric value to two decimal places using commercial rounding."""
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def calculate_budget(
    total_budget: Decimal | int | str,
    already_spent: Decimal | int | str,
    proposed_costs: Mapping[str, Decimal | int | str],
    emergency_reserve: Decimal | int | str = 0,
    tight_threshold: Decimal | str = Decimal("0.10"),
) -> BudgetDecision:
    """Validate a proposal and classify the remaining usable budget.

    A plan is ``tight`` when it fits but leaves at most ``tight_threshold`` of
    the total budget after preserving the emergency reserve.
    """
    total = _money(total_budget)
    spent = _money(already_spent)
    reserve = _money(emergency_reserve)
    costs = {name: _money(value) for name, value in proposed_costs.items()}

    if total <= 0:
        raise ValueError("total_budget must be positive")
    if spent < 0 or reserve < 0 or any(value < 0 for value in costs.values()):
        raise ValueError("costs, spending, and reserve cannot be negative")
    if not Decimal("0") <= Decimal(str(tight_threshold)) <= Decimal("1"):
        raise ValueError("tight_threshold must be between 0 and 1")

    proposed = _money(sum(costs.values(), start=Decimal("0")))
    remaining = _money(total - spent - proposed)
    usable_left = remaining - reserve

    suggestions: list[str] = []
    if usable_left < 0:
        status = BudgetStatus.OVER_BUDGET
        shortfall = _money(abs(usable_left))
        suggestions.append(f"Reduce proposed costs by at least {shortfall}.")
        if costs:
            largest_name, largest_cost = max(costs.items(), key=lambda item: item[1])
            suggestions.append(f"Review {largest_name}, the largest proposed cost ({largest_cost}).")
    elif usable_left <= total * Decimal(str(tight_threshold)):
        status = BudgetStatus.TIGHT
        suggestions.append("Keep optional purchases low to protect the emergency reserve.")
    else:
        status = BudgetStatus.WITHIN_BUDGET

    return BudgetDecision(
        total_budget=total,
        already_spent=spent,
        remaining_budget=remaining,
        proposed_cost=proposed,
        emergency_reserve=reserve,
        status=status,
        trade_off_suggestions=suggestions,
    )


def calculate_safe_daily_budget(
    total_budget: Decimal | int | str,
    already_spent: Decimal | int | str,
    days_left: int,
    emergency_reserve: Decimal | int | str = 0,
) -> Decimal:
    """Return the spendable amount per remaining day, preserving a reserve."""
    if days_left <= 0:
        raise ValueError("days_left must be positive")
    spendable = _money(total_budget) - _money(already_spent) - _money(emergency_reserve)
    if spendable < 0:
        raise ValueError("no spendable budget remains after the emergency reserve")
    return (spendable / days_left).quantize(MONEY, rounding=ROUND_HALF_UP)
