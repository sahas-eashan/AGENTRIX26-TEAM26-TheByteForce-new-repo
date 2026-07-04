from decimal import Decimal

import pytest

from tourist_companion_ai.schemas import BudgetGuardianResponse, PlanningRequest
from tourist_companion_ai.tools.budget_calculator import calculate_budget
from tourist_companion_ai.tools.planning_engine import (
    build_planning_response,
    check_itinerary_feasibility,
    estimate_route_leg,
    parse_planning_prompt,
    retrieve_destinations,
)
from tourist_companion_ai.tools.currency_conversion import CurrencyConversion


def _run_prompt(prompt: str, budget_runner):
    return build_planning_response(
        parse_planning_prompt(prompt),
        budget_runner=budget_runner,
    )


def run_deterministic_budget_validation(scenario) -> BudgetGuardianResponse:
    """Return the real calculator decision in the Budget Guardian response contract."""
    decision = calculate_budget(
        scenario.total_budget,
        scenario.already_spent,
        scenario.proposed_costs,
        scenario.emergency_reserve,
    )
    return BudgetGuardianResponse(
        decision=decision,
        explanation="Deterministic budget validation for planning-engine tests.",
        recommended_actions=decision.trade_off_suggestions,
    )


def test_prompt_parser_reads_sample_budget_and_preferences() -> None:
    request = parse_planning_prompt(
        "Plan a 5-day Sri Lanka trip starting from Colombo. "
        "I like beaches, wildlife, and local food. My budget is LKR 150,000."
    )

    assert request.trip_days == 5
    assert request.starting_point == "Colombo"
    assert request.budget == Decimal("150000.00")
    assert {"beaches", "wildlife", "local food"} <= set(request.interests)


def test_prompt_parser_accepts_compact_natural_language_command() -> None:
    request = parse_planning_prompt(
        "Plan a 6-day wildlife and beach trip starting from Colombo "
        "with an LKR 180,000 budget"
    )

    assert request.starting_point == "Colombo"
    assert request.trip_days == 6
    assert request.budget == Decimal("180000.00")


def test_prompt_parser_accepts_chat_style_from_starting_point() -> None:
    request = parse_planning_prompt(
        "Plan a 3-day wildlife and beach trip from Colombo with a $2000 budget",
        currency_converter=lambda amount, base, target: CurrencyConversion(
            base_currency=base,
            target_currency=target,
            original_amount=amount,
            converted_amount=Decimal("667577.72"),
            exchange_rate=Decimal("333.788859"),
            provider="ExchangeRate-API",
            source_url="https://open.er-api.com/v6/latest/USD",
            provider_updated_at="2026-06-20T00:02:31Z",
            retrieved_at="2026-06-21T10:00:00Z",
        ),
    )

    assert request.starting_point == "Colombo"
    assert request.trip_days == 3
    assert request.budget == Decimal("667577.72")


def test_prompt_parser_redacts_private_text_from_raw_request() -> None:
    request = parse_planning_prompt(
        "Plan a 3-day wildlife trip starting from Colombo with an LKR 180,000 budget. "
        "Email traveller@example.com and api_key=secret."
    )

    assert "[REDACTED_EMAIL]" in request.raw_request
    assert "api_key=[REDACTED_SECRET]" in request.raw_request
    assert "traveller@example.com" not in request.raw_request
    assert "secret" not in request.raw_request


def test_prompt_parser_rejects_missing_required_trip_facts() -> None:
    with pytest.raises(ValueError, match="explicit currency and budget"):
        parse_planning_prompt(
            "Plan a 5-day Sri Lanka trip starting from Colombo. I like beaches."
        )


def test_prompt_parser_converts_usd_budget_with_provider_evidence() -> None:
    def converter(amount, base, target):
        return CurrencyConversion(
            base_currency=base,
            target_currency=target,
            original_amount=amount,
            converted_amount=Decimal("667577.72"),
            exchange_rate=Decimal("333.788859"),
            provider="ExchangeRate-API",
            source_url="https://open.er-api.com/v6/latest/USD",
            provider_updated_at="2026-06-20T00:02:31Z",
            retrieved_at="2026-06-21T10:00:00Z",
        )

    request = parse_planning_prompt(
        "Plan a 3-day wildlife trip starting from Colombo with a $2000 budget",
        currency_converter=converter,
    )

    assert request.budget == Decimal("667577.72")
    assert request.original_budget == Decimal("2000.00")
    assert request.original_currency == "USD"
    assert request.exchange_rate_source.endswith("/USD")


def test_planning_response_is_draft_feasible_and_budget_checked() -> None:
    calls = []

    def fake_budget_runner(scenario) -> BudgetGuardianResponse:
        calls.append(scenario)
        return run_deterministic_budget_validation(scenario)

    response = _run_prompt(
        "Plan a 5-day Sri Lanka trip starting from Colombo. "
        "I like beaches, wildlife, and local food. My budget is LKR 150,000.",
        budget_runner=fake_budget_runner,
    )

    assert calls
    assert response.is_final_confirmation is False
    assert len(response.draft_itinerary) == 5
    assert {day.city for day in response.draft_itinerary} >= {"Galle", "Mirissa", "Tissamaharama"}
    assert all(day.time_feasible for day in response.draft_itinerary)
    assert max(leg.travel_hours for leg in response.route_legs) <= Decimal("6.00")
    assert response.budget_decision == calculate_budget(
        calls[-1].total_budget,
        calls[-1].already_spent,
        calls[-1].proposed_costs,
        calls[-1].emergency_reserve,
    )


def test_low_budget_prompt_uses_public_transport() -> None:
    response = _run_prompt(
        "Plan a 3-day low-budget trip for a local tourist from Colombo. "
        "Starting from Colombo. I like culture, beaches, and local food. "
        "My budget is LKR 60,000. Avoid expensive hotels and include public transport.",
        budget_runner=run_deterministic_budget_validation,
    )

    assert len(response.draft_itinerary) == 3
    assert "Travel style: budget; transport: public transport." in response.personalization_notes
    assert all(
        leg.transport_mode in {"public transport", "local transfer"}
        for leg in response.route_legs
    )


def test_avoid_tiring_prompt_keeps_transfers_short() -> None:
    response = _run_prompt(
        "Plan a 7-day trip for a foreign tourist who likes culture, tea estates, "
        "scenic trains, and beaches, starting from Colombo. My budget is LKR 500,000. "
        "Avoid very tiring activities.",
        budget_runner=run_deterministic_budget_validation,
    )

    assert len(response.draft_itinerary) == 7
    assert {"Kandy", "Nuwara Eliya", "Ella", "Tangalle", "Galle"} <= {
        day.city for day in response.draft_itinerary
    }
    assert max(leg.travel_hours for leg in response.route_legs) <= Decimal("4.50")
    assert not response.feasibility_warnings


def test_destination_rag_influences_reference_ranking() -> None:
    request = PlanningRequest(
        starting_point="Colombo",
        trip_days=4,
        budget=Decimal("200000.00"),
        currency="LKR",
        interests=["tea estates", "scenic trains"],
        avoid_tiring_activities=True,
    )

    destinations = retrieve_destinations(request)

    assert destinations[0]["name"] in {"Ella", "Nuwara Eliya"}
    assert {"Ella", "Nuwara Eliya"} <= {destination["name"] for destination in destinations[:3]}


def test_impossible_same_day_route_is_flagged() -> None:
    request = PlanningRequest(
        starting_point="Colombo",
        trip_days=1,
        budget=Decimal("100000.00"),
        currency="LKR",
        interests=["culture", "tea estates", "beaches"],
    )
    route_legs = [
        estimate_route_leg(1, "Colombo", "Sigiriya", request),
        estimate_route_leg(1, "Sigiriya", "Ella", request),
        estimate_route_leg(1, "Ella", "Mirissa", request),
    ]

    warnings = check_itinerary_feasibility(route_legs)

    assert warnings
    assert any("multiple inter-city transfers" in warning for warning in warnings)
