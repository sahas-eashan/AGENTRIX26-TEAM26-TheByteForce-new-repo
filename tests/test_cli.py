from pathlib import Path

import pytest

from tourist_companion_ai.agents.budget_guardian import compose_budget_response
from tourist_companion_ai.cli import (
    _detect_workflow,
    _gemini_error_message,
    _natural_commerce_request,
    _read_commerce_request,
    _read_scenario,
    _readable,
    _require_commerce_configuration,
    _run_chat,
    _parser,
    main,
)
from tourist_companion_ai.commerce_schemas import HotelSearchRequest
from tourist_companion_ai.schemas import BudgetGuardianNarrative


def test_cli_reads_example_scenario() -> None:
    path = Path(__file__).parents[1] / "examples" / "budget_scenario.json"
    scenario = _read_scenario(path)
    assert scenario.currency == "LKR"
    assert scenario.total_budget == 150_000


def test_cli_renders_deterministic_response() -> None:
    path = Path(__file__).parents[1] / "examples" / "budget_scenario.json"
    scenario = _read_scenario(path)
    response = compose_budget_response(
        scenario,
        BudgetGuardianNarrative(
            explanation="The reserve is not protected.",
            recommended_actions=["Reduce costs."],
        ),
    )
    output = _readable(response, scenario.currency)
    assert "Status: over_budget" in output
    assert "LKR 5000.00" in output


def test_cli_rejects_missing_input_file(capsys, tmp_path) -> None:
    result = main(["budget", "--input", str(tmp_path / "missing.json")])
    assert result == 2
    assert "does not exist" in capsys.readouterr().err


def test_cli_requires_api_key(monkeypatch, capsys) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    path = Path(__file__).parents[1] / "examples" / "budget_scenario.json"
    assert main(["budget", "--input", str(path)]) == 2
    assert "GEMINI_API_KEY is missing" in capsys.readouterr().err


def test_cli_requires_model_configuration(monkeypatch, capsys) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "configured-for-validation")
    monkeypatch.setenv("CREWAI_MODEL", "")
    path = Path(__file__).parents[1] / "examples" / "budget_scenario.json"
    assert main(["budget", "--input", str(path)]) == 2
    assert "CREWAI_MODEL is missing" in capsys.readouterr().err


def test_cli_reads_hotel_commerce_request() -> None:
    path = Path(__file__).parents[1] / "examples" / "hotel_search.json"
    request = _read_commerce_request(path)
    assert isinstance(request, HotelSearchRequest)
    assert request.destination == "Ella, Sri Lanka"


def test_commerce_configuration_is_explicit(monkeypatch) -> None:
    for name in (
        "GEMINI_API_KEY",
        "CREWAI_MODEL",
        "GEOAPIFY_API_KEY",
        "SCRAPER_USER_AGENT",
    ):
        monkeypatch.delenv(name, raising=False)
    request = _read_commerce_request(
        Path(__file__).parents[1] / "examples" / "hotel_search.json"
    )
    with pytest.raises(RuntimeError, match="GEOAPIFY_API_KEY"):
        _require_commerce_configuration(request)


def test_natural_prompt_routes_to_initial_planning() -> None:
    assert (
        _detect_workflow(
            "Plan a 6-day wildlife and beach trip starting from Colombo "
            "with an LKR 180,000 budget"
        )
        == "initial_planning"
    )


def test_natural_star_rating_prompt_routes_to_feedback_learning() -> None:
    assert (
        _detect_workflow(
            "The user rated Sigiriya 1 out of 5 and local food 5 out of 5."
        )
        == "feedback_learning"
    )


def test_natural_hotel_prompt_requires_dates() -> None:
    with pytest.raises(ValueError, match="--check-in and --check-out"):
        _natural_commerce_request(
            "Find a hotel in Ella under LKR 12,000 for 2 people",
            check_in=None,
            check_out=None,
        )


def test_gemini_quota_error_is_rendered_concisely() -> None:
    class ProviderError(Exception):
        code = 429

    assert "quota is exhausted" in _gemini_error_message(ProviderError())
    assert "No fallback" in _gemini_error_message(ProviderError())


def test_chat_console_stays_open_until_quit(capsys, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "configured-for-console-exit-test")
    monkeypatch.setenv("CREWAI_MODEL", "gemini/test-model")
    args = _parser().parse_args(["chat"])
    entries = iter(["/quit"])

    result = _run_chat(args, input_fn=lambda _: next(entries))

    output = capsys.readouterr().out
    assert result == 0
    assert "TripLoop terminal chat" in output
    assert "Goodbye" in output


def test_console_conversation_cannot_carry_a_workflow_route() -> None:
    from tourist_companion_ai.agents.console_chat import ConsoleTurnDecision

    decision = ConsoleTurnDecision(
        kind="conversation",
        workflow="initial_planning",
        resolved_request="Plan a trip",
        message="LLM-authored greeting",
    )

    assert decision.workflow is None


def test_console_distance_route_requires_session_resolved_locations() -> None:
    from tourist_companion_ai.agents.console_chat import ConsoleTurnDecision

    decision = ConsoleTurnDecision(
        kind="workflow",
        workflow="distance_cost",
        resolved_request="Find the best route from Colombo to Kandy",
        origin="Colombo",
        destination="Kandy",
        message="I will evaluate that route.",
    )

    assert decision.origin == "Colombo"
    assert decision.destination == "Kandy"
