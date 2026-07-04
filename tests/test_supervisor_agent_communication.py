from datetime import date
from decimal import Decimal

import pytest
from crewai.flow.flow import Flow

from tourist_companion_ai.agents.budget_guardian import compose_budget_response
from tourist_companion_ai.agents.supervisor_agent import (
    AgentName,
    AgentRunners,
    BudgetContext,
    SupervisorFlowMode,
    create_supervisor_orchestrator_flow,
    build_distance_requests_from_plan,
    kickoff_proactive_replanning_flow,
    run_booking_budget_flow,
    run_feedback_learning_flow,
    run_initial_planning_flow,
    run_proactive_replanning_flow,
)
from tourist_companion_ai.commerce_schemas import (
    CommerceEvidence,
    CommerceNarrative,
    CommerceResponse,
    HotelOffer,
    HotelSearchRequest,
    SourceEvidence,
)
from tourist_companion_ai.schemas import (
    BudgetGuardianNarrative,
    BudgetScenario,
    CommunicationIntent,
    PlanningRequest,
    ReplanTrigger,
    TravellerType,
)
from tourist_companion_ai.commerce_schemas import utc_now
from tourist_companion_ai.tools.commerce_tools import compose_booking_proposal
from tourist_companion_ai.tools.communication_engine import compose_communication_response
from tourist_companion_ai.tools.distance_cost_engine import evaluate_distance_cost
from tourist_companion_ai.tools.live_context_engine import evaluate_live_context_risk
from tourist_companion_ai.tools.monitoring_replanning_engine import (
    evaluate_monitoring_replan,
    parse_monitoring_prompt,
)
from tourist_companion_ai.tools.planning_engine import (
    build_planning_response,
    parse_planning_prompt,
)


def deterministic_budget(scenario: BudgetScenario):
    return compose_budget_response(
        scenario,
        BudgetGuardianNarrative(
            explanation="Deterministic supervisor test budget check.",
            recommended_actions=["Use the explicit budget decision."],
        ),
    )


def deterministic_planning(request: PlanningRequest):
    return build_planning_response(request, budget_runner=deterministic_budget)


def deterministic_booking(request):
    offer = HotelOffer(
        offer_id="offer-ella-1",
        hotel_id="hotel-ella-1",
        hotel_name="Ella Evidence Guesthouse",
        available=True,
        check_in_date=request.check_in_date,
        check_out_date=request.check_out_date,
        nightly_rate=Decimal("10000.00"),
        total_price=Decimal("20000.00"),
        currency=request.currency,
        evidence=SourceEvidence(
            provider="test_provider",
            provider_id="offer-ella-1",
            source_url="https://provider.example/hotel",
            retrieved_at=utc_now(),
        ),
    )
    evidence = CommerceEvidence(
        request_id=request.request_id,
        hotel_offers=[offer],
    )
    narrative = CommerceNarrative(
        selected_provider_ids=["offer-ella-1"],
        explanation="Evidence-backed hotel proposal.",
    )
    return CommerceResponse(
        evidence=evidence,
        proposal=compose_booking_proposal(request, evidence, narrative),
        explanation=narrative.explanation,
        recommendations=["Validate budget before confirmation."],
    )


STRICT_RUNNERS = AgentRunners(
    planning=deterministic_planning,
    distance_cost=evaluate_distance_cost,
    budget=deterministic_budget,
    risk=evaluate_live_context_risk,
    booking=deterministic_booking,
    monitoring=evaluate_monitoring_replan,
    communication=compose_communication_response,
)


def test_initial_planning_flow_uses_readme_handoff_order() -> None:
    request = parse_planning_prompt(
        "Plan a 3-day low-budget trip for a local tourist from Colombo. "
        "Starting from Colombo. I like culture, beaches, and local food. "
        "My budget is LKR 60,000. Avoid expensive hotels and include public transport."
    )

    result = run_initial_planning_flow(
        request,
        start_date=date(2026, 6, 21),
        runners=STRICT_RUNNERS,
    )

    assert result.user_message.intent == CommunicationIntent.PRESENT_PLAN
    assert result.user_message.confirmation_required is True
    assert len(result.route_validations) == len(result.planning_response.route_legs)
    assert len(result.risk_checks) == len(result.planning_response.draft_itinerary)
    assert result.handoffs[0].from_agent == AgentName.COMMUNICATION
    assert result.handoffs[0].to_agent == AgentName.SUPERVISOR
    assert result.handoffs[-1].to_agent == AgentName.COMMUNICATION
    assert (
        AgentName.PLANNING,
        AgentName.DISTANCE_COST,
    ) in {(handoff.from_agent, handoff.to_agent) for handoff in result.handoffs}
    assert (
        AgentName.PLANNING,
        AgentName.BUDGET,
    ) in {(handoff.from_agent, handoff.to_agent) for handoff in result.handoffs}
    assert (
        AgentName.PLANNING,
        AgentName.LIVE_CONTEXT_RISK,
    ) in {(handoff.from_agent, handoff.to_agent) for handoff in result.handoffs}


def test_initial_planning_flow_rejects_unknown_transport_without_fallback() -> None:
    request = PlanningRequest(
        starting_point="Colombo",
        trip_days=1,
        budget=Decimal("50000.00"),
        currency="LKR",
        interests=["culture"],
        transport_preference="camel caravan",
    )
    response = deterministic_planning(request)

    with pytest.raises(ValueError, match="unsupported transport preference"):
        build_distance_requests_from_plan(request, response)


def test_proactive_replanning_flow_verifies_risk_budget_and_notification() -> None:
    request = parse_monitoring_prompt(
        "The user planned to visit Little Adam's Peak tomorrow, but heavy rain is expected. Replan the day."
    )

    result = run_proactive_replanning_flow(
        request,
        audience=TravellerType.FOREIGN,
        runners=STRICT_RUNNERS,
    )

    assert result.risk_validation is not None
    assert result.monitoring_response.trigger == ReplanTrigger.WEATHER
    assert result.monitoring_response.should_replan is True
    assert result.budget_validation.decision.proposed_cost == Decimal("9500.00")
    assert result.user_message.intent == CommunicationIntent.PRESENT_REPLAN
    assert result.user_message.confirmation_required is True
    communication_payload = result.handoffs[-1].payload["source_payload"]
    assert "budget_validation" in communication_payload
    assert "risk_validation" in communication_payload
    assert "budget_decision" in communication_payload
    assert communication_payload["budget_decision"]["proposed_cost"] == "9500.00"
    assert (
        AgentName.MONITORING_REPLANNING,
        AgentName.LIVE_CONTEXT_RISK,
    ) in {(handoff.from_agent, handoff.to_agent) for handoff in result.handoffs}
    assert (
        AgentName.MONITORING_REPLANNING,
        AgentName.BUDGET,
    ) in {(handoff.from_agent, handoff.to_agent) for handoff in result.handoffs}


def test_booking_flow_requires_budget_validation_before_user_message() -> None:
    request = HotelSearchRequest(
        request_id="hotel-ella-test",
        destination="Ella",
        check_in_date=date(2026, 8, 10),
        check_out_date=date(2026, 8, 12),
        adults=2,
        rooms=1,
        currency="LKR",
    )

    result = run_booking_budget_flow(
        request,
        BudgetContext(
            total_budget=Decimal("150000.00"),
            already_spent=Decimal("50000.00"),
            emergency_reserve=Decimal("10000.00"),
            currency="LKR",
            days_left=3,
        ),
        audience=TravellerType.FOREIGN,
        runners=STRICT_RUNNERS,
    )

    assert result.commerce_response.proposal.external_booking_created is False
    assert result.budget_validation.decision.proposed_cost == Decimal("20000.00")
    assert result.user_message.intent == CommunicationIntent.EXPLAIN_BUDGET
    assert result.user_message.confirmation_required is True
    assert result.handoffs[-1].to_agent == AgentName.COMMUNICATION


def test_feedback_learning_flow_routes_feedback_to_monitoring_and_memory() -> None:
    request = parse_monitoring_prompt(
        "The user rated Sigiriya as bad because it was too crowded. Adjust the next two days."
    )

    result = run_feedback_learning_flow(request, runners=STRICT_RUNNERS)

    assert result.feedback_prompt.intent == CommunicationIntent.ASK_FEEDBACK
    assert len(result.feedback_prompt.questions) == 2
    assert result.monitoring_response.trigger == ReplanTrigger.FEEDBACK
    assert result.handoffs[-1].to_agent == AgentName.PREFERENCE_MEMORY


def test_crewai_supervisor_flow_kickoff_runs_initial_planning(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_DISABLE_TELEMETRY", "true")
    request = parse_planning_prompt(
        "Plan a 3-day low-budget trip for a local tourist from Colombo. "
        "Starting from Colombo. I like culture, beaches, and local food. "
        "My budget is LKR 60,000. Avoid expensive hotels and include public transport."
    )
    flow = create_supervisor_orchestrator_flow(
        mode=SupervisorFlowMode.INITIAL_PLANNING,
        planning_request=request,
        start_date=date(2026, 6, 21),
        runners=STRICT_RUNNERS,
    )

    result = flow.kickoff()

    assert isinstance(flow, Flow)
    assert result.user_message.intent == CommunicationIntent.PRESENT_PLAN
    assert flow.state.result_type == "InitialPlanningFlowResult"
    assert flow.state.result is not None
    assert flow.state.result["handoffs"][-1]["to_agent"] == AgentName.COMMUNICATION


def test_crewai_supervisor_flow_requires_exact_state_without_fallback(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_DISABLE_TELEMETRY", "true")
    flow = create_supervisor_orchestrator_flow(
        mode=SupervisorFlowMode.INITIAL_PLANNING,
        runners=STRICT_RUNNERS,
    )

    with pytest.raises(ValueError, match="planning_request"):
        flow.kickoff()


def test_crewai_supervisor_flow_wrapper_runs_replanning(monkeypatch) -> None:
    monkeypatch.setenv("CREWAI_DISABLE_TELEMETRY", "true")
    request = parse_monitoring_prompt(
        "The user planned to visit Little Adam's Peak tomorrow, but heavy rain is expected. Replan the day."
    )

    result = kickoff_proactive_replanning_flow(
        request,
        audience=TravellerType.FOREIGN,
        runners=STRICT_RUNNERS,
    )

    assert result.monitoring_response.trigger == ReplanTrigger.WEATHER
    assert result.user_message.confirmation_required is True
