from tourist_companion_ai.agents.communication_agent import run_communication_agent
from tourist_companion_ai.agents.monitoring_replanning_agent import (
    run_monitoring_replanning_prompt,
)
from tourist_companion_ai.schemas import (
    CommunicationIntent,
    CommunicationRequest,
    RiskLevel,
)


def test_communication_presents_internal_replan_without_deciding() -> None:
    replan = run_monitoring_replanning_prompt(
        "The user planned to visit Little Adam's Peak tomorrow, but heavy rain is expected. Replan the day."
    )
    response = run_communication_agent(
        CommunicationRequest(
            intent=CommunicationIntent.PRESENT_REPLAN,
            source_payload=replan.model_dump(mode="json"),
        )
    )

    assert response.confirmation_required is True
    assert response.alert_level == RiskLevel.HIGH
    assert "Recommended change" in response.message
    assert "Please confirm" in response.message
    assert len(response.questions) == 1


def test_communication_asks_only_two_feedback_questions() -> None:
    response = run_communication_agent(
        CommunicationRequest(
            intent=CommunicationIntent.ASK_FEEDBACK,
            source_payload={"activity": "Sigiriya"},
            max_questions=2,
        )
    )

    assert response.confirmation_required is False
    assert len(response.questions) == 2
    assert response.questions[0] == "How many stars out of 5 would you give Sigiriya?"


def test_communication_explains_budget_tradeoff_simply() -> None:
    response = run_communication_agent(
        CommunicationRequest(
            intent=CommunicationIntent.EXPLAIN_BUDGET,
            source_payload={
                "budget_decision": {
                    "status": "tight",
                    "remaining_budget": "11000.00",
                    "proposed_cost": "7000.00",
                    "trade_off_suggestions": [
                        "Keep optional purchases low to protect the emergency reserve."
                    ],
                }
            },
        )
    )

    assert response.confirmation_required is True
    assert "budget is tight" in response.message
    assert "Best trade-off" in response.message
    assert "will not change the plan without confirmation" in response.message
