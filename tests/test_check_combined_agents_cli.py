from check.combined_agents_cli import main


def test_check_cli_planning_flow_prints_handoffs(monkeypatch, capsys) -> None:
    monkeypatch.setenv("CREWAI_DISABLE_TELEMETRY", "true")

    result = main(
        [
            "--runtime",
            "deterministic",
            "planning",
            "--start-date",
            "2026-06-21",
            "--prompt",
            (
                "Plan a 3-day low-budget trip for a local tourist from Colombo. "
                "Starting from Colombo. I like culture, beaches, and local food. "
                "My budget is LKR 60,000. Avoid expensive hotels and include public transport."
            ),
        ]
    )

    output = capsys.readouterr().out
    assert result == 0
    assert "Flow result: InitialPlanningFlowResult" in output
    assert "planning_personalization_agent -> distance_cost_evaluation_agent" in output
    assert "planning_personalization_agent -> budget_guardian_agent" in output
    assert "supervisor_agent -> communication_agent" in output


def test_check_cli_crewai_runtime_requires_configuration(monkeypatch, capsys) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CREWAI_MODEL", raising=False)

    result = main(
        [
            "--runtime",
            "crewai",
            "replanning",
            "--audience",
            "foreign",
            "--prompt",
            (
                "The user planned to visit Little Adam's Peak tomorrow, "
                "but heavy rain is expected. Replan the day."
            ),
        ]
    )

    assert result == 2
    assert "Missing required CrewAI configuration" in capsys.readouterr().err


def test_check_cli_live_distance_requires_user_agent(monkeypatch, capsys) -> None:
    monkeypatch.delenv("OSM_USER_AGENT", raising=False)

    result = main(
        [
            "--runtime",
            "deterministic",
            "distance-live",
            "--origin",
            "Colombo",
            "--destination",
            "Ella",
            "--mode",
            "taxi",
        ]
    )

    assert result == 2
    assert "OSM_USER_AGENT" in capsys.readouterr().err
