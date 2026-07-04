import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from tourist_companion_ai.schemas import (
    BudgetDecision,
    ItineraryDraft,
    ReplanProposal,
    RiskReport,
    TouristProfile,
)


DATA_DIR = Path(__file__).parents[1] / "data"


def test_sample_profiles_match_contract() -> None:
    profiles = json.loads((DATA_DIR / "sample_profiles.json").read_text(encoding="utf-8"))
    parsed = [TouristProfile.model_validate(profile) for profile in profiles]
    assert len(parsed) == 2
    assert parsed[0].currency == "LKR"


def test_profile_rejects_unknown_fields() -> None:
    profile = json.loads((DATA_DIR / "sample_profiles.json").read_text(encoding="utf-8"))[0]
    profile["budegt"] = 100
    with pytest.raises(ValidationError):
        TouristProfile.model_validate(profile)


def test_itinerary_draft_validates_day_and_currency() -> None:
    itinerary = ItineraryDraft.model_validate(
        {
            "day_number": 1,
            "city": "Ella",
            "activities": ["Nine Arches Bridge"],
            "estimated_cost": "4500.00",
            "currency": "LKR",
            "time_feasible": True,
        }
    )
    assert itinerary.day_number == 1
    with pytest.raises(ValidationError):
        ItineraryDraft.model_validate(
            {
                "day_number": 0,
                "city": "Ella",
                "activities": ["Hike"],
                "estimated_cost": 1000,
                "currency": "lkr",
                "time_feasible": True,
            }
        )


def test_budget_decision_rejects_negative_spending() -> None:
    with pytest.raises(ValidationError):
        BudgetDecision.model_validate(
            {
                "total_budget": 10000,
                "already_spent": -1,
                "remaining_budget": 10001,
                "proposed_cost": 0,
                "status": "within_budget",
            }
        )


def test_risk_report_rejects_unknown_risk_level() -> None:
    with pytest.raises(ValidationError):
        RiskReport.model_validate(
            {
                "weather_status": "Rain",
                "safety_status": "Check trail",
                "attraction_status": "Open",
                "risk_level": "extreme",
                "recommended_action": "Choose an indoor activity",
            }
        )


def test_replan_recommended_option_must_exist() -> None:
    with pytest.raises(ValidationError, match="must index"):
        ReplanProposal.model_validate(
            {
                "reason_for_replan": "Rain",
                "original_plan_problem": "Outdoor hike",
                "alternative_options": [{"description": "Tea museum", "cost_difference": "500.00"}],
                "recommended_option": 1,
            }
        )
