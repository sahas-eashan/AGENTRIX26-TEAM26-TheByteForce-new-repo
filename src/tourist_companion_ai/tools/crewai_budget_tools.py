"""Decorator-defined CrewAI tools backed by deterministic budget functions."""

from decimal import Decimal

from crewai.tools import tool

from tourist_companion_ai.schemas import BudgetScenario, TradeOffOption
from tourist_companion_ai.tools.budget_calculator import (
    calculate_budget,
    calculate_safe_daily_budget as calculate_safe_daily_budget_value,
)
from tourist_companion_ai.tools.tradeoff_simulator import simulate_trade_offs


@tool("validate_budget")
def validate_budget_tool(
    total_budget: Decimal,
    already_spent: Decimal,
    proposed_costs: dict[str, Decimal],
    emergency_reserve: Decimal = Decimal("0"),
) -> str:
    """Total categorized costs and classify the plan while preserving its reserve."""
    return calculate_budget(
        total_budget,
        already_spent,
        proposed_costs,
        emergency_reserve,
    ).model_dump_json()


@tool("calculate_safe_daily_budget")
def safe_daily_budget_tool(
    total_budget: Decimal,
    already_spent: Decimal,
    days_left: int,
    emergency_reserve: Decimal = Decimal("0"),
) -> str:
    """Calculate the exact daily allowance after protecting an emergency reserve."""
    value = calculate_safe_daily_budget_value(
        total_budget,
        already_spent,
        days_left,
        emergency_reserve,
    )
    return f'{{"safe_daily_budget":"{value}"}}'


@tool("simulate_budget_trade_offs")
def trade_off_simulation_tool(
    total_budget: Decimal,
    already_spent: Decimal,
    proposed_costs: dict[str, Decimal],
    currency: str,
    trade_off_options: list[TradeOffOption],
    emergency_reserve: Decimal = Decimal("0"),
) -> str:
    """Apply named cost changes and rank alternatives by deterministic budget safety."""
    scenario = BudgetScenario(
        total_budget=total_budget,
        already_spent=already_spent,
        proposed_costs=proposed_costs,
        emergency_reserve=emergency_reserve,
        currency=currency,
        trade_off_options=trade_off_options,
    )
    evaluations = simulate_trade_offs(scenario)
    return "[" + ",".join(item.model_dump_json() for item in evaluations) + "]"

