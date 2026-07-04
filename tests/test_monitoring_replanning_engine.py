from tourist_companion_ai.agents.monitoring_replanning_agent import (
    run_monitoring_replanning_prompt,
)
from tourist_companion_ai.schemas import (
    BudgetStatus,
    MonitoringReplanRequest,
    ReplanTrigger,
    RiskLevel,
    UserFeedbackSignal,
)
from tourist_companion_ai.tools.monitoring_replanning_engine import (
    evaluate_monitoring_replan,
    parse_monitoring_prompt,
)


def test_monitoring_prompt_parser_extracts_weather_replan() -> None:
    request = parse_monitoring_prompt(
        "The user planned to visit Little Adam's Peak tomorrow, but heavy rain is expected. Replan the day."
    )

    assert request.trigger == ReplanTrigger.WEATHER
    assert request.location == "Ella"
    assert request.activity == "Little Adam's Peak"
    assert request.target_date == "2026-06-21"


def test_monitoring_prompt_redacts_private_text_from_raw_request() -> None:
    request = parse_monitoring_prompt(
        "The user planned Little Adam's Peak tomorrow, but heavy rain is expected. "
        "Email traveller@example.com and token=secret."
    )

    assert "[REDACTED_EMAIL]" in request.raw_request
    assert "token=[REDACTED_SECRET]" in request.raw_request
    assert "traveller@example.com" not in request.raw_request


def test_weather_replan_explains_risk_and_updates_day() -> None:
    response = run_monitoring_replanning_prompt(
        "The user planned to visit Little Adam's Peak tomorrow, but heavy rain is expected. Replan the day."
    )

    assert response.trigger == ReplanTrigger.WEATHER
    assert response.should_replan is True
    assert response.risk_report is not None
    assert response.risk_report.risk_level == RiskLevel.HIGH
    assert "Weather risk" in response.reason_for_replan
    assert response.itinerary_update.affected_days == [3]
    assert "Tea factory visit" in response.itinerary_update.updated_days[0].activities
    assert response.notification.requires_user_confirmation is True


def test_feedback_replan_personalizes_next_two_days() -> None:
    response = run_monitoring_replanning_prompt(
        "The user rated Sigiriya as bad because it was too crowded. Adjust the next two days."
    )

    assert response.trigger == ReplanTrigger.FEEDBACK
    assert response.itinerary_update.affected_days == [4, 5]
    assert "too crowded" in response.reason_for_replan
    assert any(
        "Quiet" in activity or "Early" in activity
        for activity in response.itinerary_update.updated_days[0].activities
    )


def test_star_feedback_changes_next_activities_toward_liked_categories() -> None:
    request = parse_monitoring_prompt(
        "The user rated Sigiriya 1 out of 5 because it was too crowded. "
        "They rated local food 5 out of 5. Adjust the next two days."
    )

    assert request.feedback is not None
    assert request.feedback.star_rating == 1
    assert request.activity_feedback[0].activity_or_location == "Local Food"
    assert request.activity_feedback[0].star_rating == 5

    response = evaluate_monitoring_replan(request)

    activities = response.itinerary_update.updated_days[0].activities
    assert response.replan_proposal.recommended_option == 1
    assert "Village food experience" in activities
    assert "Peradeniya Botanical Garden" in activities
    assert any("1-5 star feedback" in note for note in response.itinerary_update.updated_days[0].risk_notes)


def test_structured_activity_feedback_list_controls_next_activity_mix() -> None:
    request = MonitoringReplanRequest(
        trip_id="demo-trip-sigiriya",
        trigger=ReplanTrigger.FEEDBACK,
        location="Sigiriya",
        activity="Sigiriya",
        feedback=UserFeedbackSignal(
            activity_or_location="Sigiriya",
            rating="1",
            star_rating=1,
            reason="too crowded",
            sentiment="negative",
        ),
        activity_feedback=[
            UserFeedbackSignal(
                activity_or_location="Peradeniya Botanical Garden",
                rating="5",
                star_rating=5,
                reason="calm nature",
                sentiment="positive",
            )
        ],
    )

    response = evaluate_monitoring_replan(request)

    activities = response.itinerary_update.updated_days[0].activities
    assert "Peradeniya Botanical Garden" in activities
    assert all("Sigiriya" not in activity for activity in activities)
    assert "high rated Peradeniya Botanical Garden 5/5" in response.reason_for_replan


def test_budget_replan_consults_budget_agent() -> None:
    response = run_monitoring_replanning_prompt(
        "The user spent LKR 20,000 more than expected today. Replan the remaining trip to stay within budget."
    )

    assert response.trigger == ReplanTrigger.BUDGET
    assert response.budget_decision.status in {
        BudgetStatus.TIGHT,
        BudgetStatus.OVER_BUDGET,
    }
    assert response.budget_decision.proposed_cost == response.itinerary_update.updated_days[0].estimated_cost
    assert "Cancel paid whale watching" in response.replan_proposal.alternative_options[0].description
    assert "Budget monitoring" in response.reason_for_replan
