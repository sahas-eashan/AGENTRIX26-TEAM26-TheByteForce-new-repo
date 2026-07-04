from decimal import Decimal

from starlette.testclient import TestClient

from tourist_companion_ai import api
from tourist_companion_ai.api import PlannerApiRequest, app, run_api, _planning_request
from tourist_companion_ai.agents.console_chat import ConsoleTurnDecision
from tourist_companion_ai.schemas import CommunicationIntent, CommunicationResponse
from tourist_companion_ai.tools.monitoring_replanning_engine import evaluate_monitoring_replan


def test_frontend_planner_contract_maps_to_strict_agent_request() -> None:
    request = PlannerApiRequest(
        startingLocation="Colombo / Bandaranaike International Airport",
        startDate="2026-07-15",
        endDate="2026-07-17",
        days=3,
        budget="600000",
        currency="LKR",
        travellers=2,
        interests=["Wildlife", "Beaches"],
        transport="Private car with scenic rail segments",
        accommodationLevel="Boutique mid-range",
        foodPreferences=["Seafood"],
        mobilityRequirements=[],
        pace="balanced",
        avoid=["Long drives"],
    )

    planning = _planning_request(request)

    assert planning.starting_point == "Colombo"
    assert planning.budget == Decimal("600000.00")
    assert planning.currency == "LKR"
    assert planning.transport_preference == "mixed"
    assert planning.interests == ["wildlife", "beaches"]
    assert planning.avoid_tiring_activities is True


def test_ai_provider_quota_error_returns_clear_429(monkeypatch) -> None:
    class QuotaError(Exception):
        status_code = 429

    def fail_planning(*args, **kwargs):
        raise QuotaError("429 RESOURCE_EXHAUSTED quota exceeded")

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("CREWAI_MODEL", "gemini/gemini-2.5-flash")
    monkeypatch.setattr(api, "kickoff_initial_planning_flow", fail_planning)

    payload = {
        "startingLocation": "Colombo / Bandaranaike International Airport",
        "startDate": "2026-07-15",
        "endDate": "2026-07-17",
        "days": 3,
        "budget": "600000",
        "currency": "LKR",
        "travellers": 2,
        "interests": ["Wildlife", "Beaches"],
        "transport": "Private car",
        "accommodationLevel": "Boutique mid-range",
        "foodPreferences": ["Seafood"],
        "mobilityRequirements": [],
        "pace": "balanced",
        "avoid": ["Long drives"],
    }

    response = TestClient(api.app, raise_server_exceptions=False).post(
        "/api/ai/trip-plan", json=payload
    )

    assert response.status_code == 429
    assert "Gemini quota" in response.json()["detail"]


def test_planner_chat_endpoint_returns_conversational_turn(monkeypatch) -> None:
    def fake_route_turn(*args, **kwargs):
        return ConsoleTurnDecision(
            kind="conversation",
            message="How many days will you travel?",
        )

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("CREWAI_MODEL", "gemini/gemini-2.5-flash")
    monkeypatch.setattr(api, "route_console_turn", fake_route_turn)

    response = TestClient(api.app, raise_server_exceptions=False).post(
        "/api/ai/planner-chat",
        json={
            "message": "I want a Sri Lanka trip",
            "history": [],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["kind"] == "conversation"
    assert payload["message"] == "How many days will you travel?"


def test_risk_check_endpoint_returns_frontend_contract() -> None:
    client = TestClient(app)

    response = client.post(
        "/api/ai/risk-check",
        json={
            "destinationIds": ["ella"],
            "dateRange": {
                "startDate": "2026-07-16",
                "endDate": "2026-07-17",
            },
            "activityIds": ["little-adams-peak-hike"],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "backend"
    assert payload["level"] in {"low", "watch", "high"}
    assert payload["recommendedActions"]


def test_api_script_entrypoint_is_available() -> None:
    assert callable(run_api)


def test_feedback_learning_endpoint_accepts_star_feedback(monkeypatch) -> None:
    captured = {}

    class FeedbackResult:
        def __init__(self, request):
            self.monitoring_response = evaluate_monitoring_replan(request)
            self.feedback_prompt = CommunicationResponse(
                intent=CommunicationIntent.ASK_FEEDBACK,
                message="Feedback accepted.",
                questions=["What should we adjust next?"],
                confirmation_required=False,
            )
            self.handoffs = []

    def fake_feedback_flow(request):
        captured["request"] = request
        return FeedbackResult(request)

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("CREWAI_MODEL", "gemini/gemini-2.5-flash")
    monkeypatch.setattr(api, "kickoff_feedback_learning_flow", fake_feedback_flow)

    response = TestClient(api.app, raise_server_exceptions=False).post(
        "/api/ai/feedback-learning",
        json={
            "tripId": "demo-trip-sigiriya",
            "currentDay": 3,
            "location": "Sigiriya",
            "activity": "Sigiriya",
            "completedActivities": ["Sigiriya"],
            "upcomingActivities": ["Dambulla cave temple"],
            "remainingDays": 2,
            "trigger": "feedback",
            "reason": "User rated Sigiriya 1/5 because too crowded. api_key=secret",
            "feedback": {
                "activityOrLocation": "Sigiriya traveller@example.com",
                "rating": "1",
                "starRating": 1,
                "reason": "too crowded, call +94 77 123 4567",
                "sentiment": "negative",
            },
            "totalBudget": "160000.00",
            "spentToDate": "85000.00",
            "plannedRemainingCost": "42000.00",
            "currency": "LKR",
            "emergencyReserve": "15000.00",
        },
    )

    assert response.status_code == 200
    assert captured["request"].feedback.star_rating == 1
    assert captured["request"].feedback.activity_or_location == "Sigiriya [REDACTED_EMAIL]"
    assert captured["request"].feedback.reason == "too crowded, call [REDACTED_PHONE]"
    assert "[REDACTED_SECRET]" in captured["request"].raw_request
    assert response.json()["feedbackQuestions"] == ["What should we adjust next?"]
