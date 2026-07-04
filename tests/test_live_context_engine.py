from tourist_companion_ai.agents.live_context_risk_agent import (
    run_live_context_risk_prompt,
)
from tourist_companion_ai.schemas import RiskDecision, RiskLevel
from tourist_companion_ai.tools.live_context_engine import (
    get_culture_etiquette,
    parse_live_context_prompt,
)


def test_prompt_parser_extracts_ella_hike_tomorrow() -> None:
    request = parse_live_context_prompt(
        "Is it safe to do a hike in Ella tomorrow if heavy rain is expected?"
    )

    assert request.location == "Ella"
    assert request.activity == "hike"
    assert request.attraction == "Little Adam's Peak"
    assert request.target_date == "2026-06-21"


def test_live_context_prompt_redacts_private_text_from_raw_request() -> None:
    request = parse_live_context_prompt(
        "Is Ella hike safe tomorrow? Contact traveller@example.com or +94 77 123 4567."
    )

    assert "[REDACTED_EMAIL]" in request.raw_request
    assert "[REDACTED_PHONE]" in request.raw_request
    assert "traveller@example.com" not in request.raw_request


def test_ella_hike_heavy_rain_should_be_replaced() -> None:
    response = run_live_context_risk_prompt(
        "Is it safe to do a hike in Ella tomorrow if heavy rain is expected?"
    )

    assert response.risk_report.risk_level == RiskLevel.HIGH
    assert response.decision == RiskDecision.REPLACE
    assert response.should_replan is True
    assert any("Replace the hike" in action for action in response.recommended_actions)


def test_kandy_temple_returns_etiquette_and_can_continue() -> None:
    response = run_live_context_risk_prompt(
        "I am visiting a temple in Kandy today. What should I wear and what rules should I follow?"
    )

    assert response.decision == RiskDecision.CONTINUE
    assert response.should_replan is False
    assert "Cover shoulders and knees." in response.risk_report.cultural_notes
    assert response.risk_report.weather_status == "partly cloudy"


def test_culture_etiquette_uses_rag_for_temple_rules() -> None:
    request = parse_live_context_prompt(
        "I am visiting a temple in Kandy today. What should I wear?"
    )

    finding = get_culture_etiquette(request)

    assert finding.status == "temple etiquette guidance"
    assert "Remove shoes and hats before entering shrine areas." in finding.notes


def test_mirissa_whale_watching_high_weather_risk_replaces_plan() -> None:
    response = run_live_context_risk_prompt(
        "My plan includes whale watching tomorrow. Check whether weather risk should affect the plan."
    )

    assert response.risk_report.risk_level == RiskLevel.HIGH
    assert response.decision == RiskDecision.REPLACE
    assert response.should_replan is True
    assert "rough sea" in response.risk_report.weather_status
