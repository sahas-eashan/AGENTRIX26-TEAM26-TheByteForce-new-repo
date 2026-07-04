"""Strict agent-to-agent communication flows for the travel assistant.

The supervisor is the only module that coordinates multiple specialist agents.
It does not contain fallback behavior: every required handoff is built from a
typed object and every required agent runner is called directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any, Callable

from crewai.flow.flow import Flow, listen, router, start
from pydantic import ConfigDict, Field

from tourist_companion_ai.agents.booking_commerce import run_booking_commerce
from tourist_companion_ai.agents.budget_guardian import run_budget_guardian
from tourist_companion_ai.agents.communication_agent import run_communication_agent
from tourist_companion_ai.agents.distance_cost_agent import run_distance_cost_agent
from tourist_companion_ai.agents.live_context_risk_agent import run_live_context_risk_agent
from tourist_companion_ai.agents.monitoring_replanning_agent import (
    run_monitoring_replanning_agent,
)
from tourist_companion_ai.agents.planning_personalization import run_planning_agent
from tourist_companion_ai.commerce_schemas import CommerceRequest, CommerceResponse
from tourist_companion_ai.schemas import (
    BudgetGuardianResponse,
    BudgetScenario,
    BudgetStatusSnapshot,
    CommunicationIntent,
    CommunicationRequest,
    CommunicationResponse,
    ContractModel,
    DistanceCostRequest,
    DistanceCostResponse,
    ItineraryDraft,
    LiveContextRiskRequest,
    LiveContextRiskResponse,
    MonitoringReplanRequest,
    MonitoringReplanResponse,
    PlanningAgentResponse,
    PlanningRequest,
    RiskLevel,
    RouteLeg,
    RouteOptimization,
    TransportMode,
    TravellerType,
)


class AgentName(StrEnum):
    COMMUNICATION = "communication_agent"
    SUPERVISOR = "supervisor_agent"
    PLANNING = "planning_personalization_agent"
    DISTANCE_COST = "distance_cost_evaluation_agent"
    BUDGET = "budget_guardian_agent"
    LIVE_CONTEXT_RISK = "live_context_risk_agent"
    BOOKING_COMMERCE = "booking_commerce_agent"
    MONITORING_REPLANNING = "monitoring_replanning_agent"
    PREFERENCE_MEMORY = "preference_memory_tool"


class SupervisorFlowMode(StrEnum):
    INITIAL_PLANNING = "initial_planning"
    BOOKING_BUDGET = "booking_budget"
    PROACTIVE_REPLANNING = "proactive_replanning"
    FEEDBACK_LEARNING = "feedback_learning"


class AgentHandoff(ContractModel):
    from_agent: AgentName
    to_agent: AgentName
    payload_type: str
    purpose: str
    payload: dict[str, Any]


class BudgetContext(ContractModel):
    total_budget: Decimal
    already_spent: Decimal = Decimal("0.00")
    emergency_reserve: Decimal = Decimal("0.00")
    currency: str
    days_left: int | None = None


class InitialPlanningFlowResult(ContractModel):
    handoffs: list[AgentHandoff]
    planning_response: PlanningAgentResponse
    route_validations: list[DistanceCostResponse]
    budget_validation: BudgetGuardianResponse
    risk_checks: list[LiveContextRiskResponse]
    user_message: CommunicationResponse


class BookingFlowResult(ContractModel):
    handoffs: list[AgentHandoff]
    commerce_response: CommerceResponse
    budget_validation: BudgetGuardianResponse
    user_message: CommunicationResponse


class ProactiveReplanningFlowResult(ContractModel):
    handoffs: list[AgentHandoff]
    risk_validation: LiveContextRiskResponse | None
    monitoring_response: MonitoringReplanResponse
    route_validation: DistanceCostResponse | None
    budget_validation: BudgetGuardianResponse
    user_message: CommunicationResponse


class FeedbackLearningFlowResult(ContractModel):
    handoffs: list[AgentHandoff]
    feedback_prompt: CommunicationResponse
    monitoring_response: MonitoringReplanResponse


class SupervisorFlowState(ContractModel):
    mode: SupervisorFlowMode
    start_date: date | None = None
    planning_request: PlanningRequest | None = None
    commerce_request: CommerceRequest | None = None
    budget_context: BudgetContext | None = None
    monitoring_request: MonitoringReplanRequest | None = None
    audience: TravellerType | None = None
    result_type: str | None = None
    result: dict[str, Any] | None = None


PlanningRunner = Callable[[PlanningRequest], PlanningAgentResponse]
DistanceCostRunner = Callable[[DistanceCostRequest], DistanceCostResponse]
BudgetRunner = Callable[[BudgetScenario], BudgetGuardianResponse]
RiskRunner = Callable[[LiveContextRiskRequest], LiveContextRiskResponse]
BookingRunner = Callable[[CommerceRequest], CommerceResponse]
MonitoringRunner = Callable[[MonitoringReplanRequest], MonitoringReplanResponse]
CommunicationRunner = Callable[[CommunicationRequest], CommunicationResponse]


@dataclass(frozen=True)
class AgentRunners:
    planning: PlanningRunner = run_planning_agent
    distance_cost: DistanceCostRunner = run_distance_cost_agent
    budget: BudgetRunner = run_budget_guardian
    risk: RiskRunner = run_live_context_risk_agent
    booking: BookingRunner = run_booking_commerce
    monitoring: MonitoringRunner = run_monitoring_replanning_agent
    communication: CommunicationRunner = run_communication_agent


DEFAULT_RUNNERS = AgentRunners()


class SupervisorOrchestratorFlow(Flow[SupervisorFlowState]):
    """Real CrewAI Flow runtime for supervisor-level agent communication.

    The Flow router chooses one explicit workflow. Each branch calls the same
    strict typed handoff functions used by tests and API code. Missing required
    state raises immediately; there is no fallback routing.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    runners: AgentRunners = Field(default_factory=lambda: DEFAULT_RUNNERS)

    @start()
    def validate_request(self) -> SupervisorFlowMode:
        self._validate_mode_inputs()
        return self.state.mode

    @router(
        validate_request,
        emit=[
            SupervisorFlowMode.INITIAL_PLANNING.value,
            SupervisorFlowMode.BOOKING_BUDGET.value,
            SupervisorFlowMode.PROACTIVE_REPLANNING.value,
            SupervisorFlowMode.FEEDBACK_LEARNING.value,
        ],
    )
    def route_to_workflow(self, mode: SupervisorFlowMode) -> str:
        return mode.value

    @listen(SupervisorFlowMode.INITIAL_PLANNING.value)
    def execute_initial_planning(self) -> InitialPlanningFlowResult:
        result = run_initial_planning_flow(
            _require_state_value(self.state.planning_request, "planning_request"),
            start_date=_require_state_value(self.state.start_date, "start_date"),
            runners=self.runners,
        )
        self._store_result(result)
        return result

    @listen(SupervisorFlowMode.BOOKING_BUDGET.value)
    def execute_booking_budget(self) -> BookingFlowResult:
        result = run_booking_budget_flow(
            _require_state_value(self.state.commerce_request, "commerce_request"),
            _require_state_value(self.state.budget_context, "budget_context"),
            audience=_require_state_value(self.state.audience, "audience"),
            runners=self.runners,
        )
        self._store_result(result)
        return result

    @listen(SupervisorFlowMode.PROACTIVE_REPLANNING.value)
    def execute_proactive_replanning(self) -> ProactiveReplanningFlowResult:
        result = run_proactive_replanning_flow(
            _require_state_value(self.state.monitoring_request, "monitoring_request"),
            audience=_require_state_value(self.state.audience, "audience"),
            runners=self.runners,
        )
        self._store_result(result)
        return result

    @listen(SupervisorFlowMode.FEEDBACK_LEARNING.value)
    def execute_feedback_learning(self) -> FeedbackLearningFlowResult:
        result = run_feedback_learning_flow(
            _require_state_value(self.state.monitoring_request, "monitoring_request"),
            runners=self.runners,
        )
        self._store_result(result)
        return result

    def _validate_mode_inputs(self) -> None:
        if self.state.mode == SupervisorFlowMode.INITIAL_PLANNING:
            _require_state_value(self.state.planning_request, "planning_request")
            _require_state_value(self.state.start_date, "start_date")
        elif self.state.mode == SupervisorFlowMode.BOOKING_BUDGET:
            _require_state_value(self.state.commerce_request, "commerce_request")
            _require_state_value(self.state.budget_context, "budget_context")
            _require_state_value(self.state.audience, "audience")
        elif self.state.mode == SupervisorFlowMode.PROACTIVE_REPLANNING:
            _require_state_value(self.state.monitoring_request, "monitoring_request")
            _require_state_value(self.state.audience, "audience")
        elif self.state.mode == SupervisorFlowMode.FEEDBACK_LEARNING:
            _require_state_value(self.state.monitoring_request, "monitoring_request")
        else:
            raise ValueError(f"unsupported supervisor flow mode: {self.state.mode}")

    def _store_result(
        self,
        result: InitialPlanningFlowResult
        | BookingFlowResult
        | ProactiveReplanningFlowResult
        | FeedbackLearningFlowResult,
    ) -> None:
        self.state.result_type = type(result).__name__
        self.state.result = result.model_dump(mode="json")


def create_supervisor_orchestrator_flow(
    *,
    mode: SupervisorFlowMode,
    start_date: date | None = None,
    planning_request: PlanningRequest | None = None,
    commerce_request: CommerceRequest | None = None,
    budget_context: BudgetContext | None = None,
    monitoring_request: MonitoringReplanRequest | None = None,
    audience: TravellerType | None = None,
    runners: AgentRunners = DEFAULT_RUNNERS,
    suppress_flow_events: bool = True,
    tracing: bool | None = False,
) -> SupervisorOrchestratorFlow:
    """Create a CrewAI Flow with explicit typed state and no fallback routing."""
    return SupervisorOrchestratorFlow(
        initial_state=SupervisorFlowState(
            mode=mode,
            start_date=start_date,
            planning_request=planning_request,
            commerce_request=commerce_request,
            budget_context=budget_context,
            monitoring_request=monitoring_request,
            audience=audience,
        ),
        runners=runners,
        suppress_flow_events=suppress_flow_events,
        tracing=tracing,
    )


def kickoff_initial_planning_flow(
    request: PlanningRequest,
    *,
    start_date: date,
    runners: AgentRunners = DEFAULT_RUNNERS,
) -> InitialPlanningFlowResult:
    result = create_supervisor_orchestrator_flow(
        mode=SupervisorFlowMode.INITIAL_PLANNING,
        planning_request=request,
        start_date=start_date,
        runners=runners,
    ).kickoff()
    if not isinstance(result, InitialPlanningFlowResult):
        raise RuntimeError("CrewAI Flow did not return InitialPlanningFlowResult")
    return result


def kickoff_booking_budget_flow(
    request: CommerceRequest,
    budget_context: BudgetContext,
    *,
    audience: TravellerType,
    runners: AgentRunners = DEFAULT_RUNNERS,
) -> BookingFlowResult:
    result = create_supervisor_orchestrator_flow(
        mode=SupervisorFlowMode.BOOKING_BUDGET,
        commerce_request=request,
        budget_context=budget_context,
        audience=audience,
        runners=runners,
    ).kickoff()
    if not isinstance(result, BookingFlowResult):
        raise RuntimeError("CrewAI Flow did not return BookingFlowResult")
    return result


def kickoff_proactive_replanning_flow(
    request: MonitoringReplanRequest,
    *,
    audience: TravellerType,
    runners: AgentRunners = DEFAULT_RUNNERS,
) -> ProactiveReplanningFlowResult:
    result = create_supervisor_orchestrator_flow(
        mode=SupervisorFlowMode.PROACTIVE_REPLANNING,
        monitoring_request=request,
        audience=audience,
        runners=runners,
    ).kickoff()
    if not isinstance(result, ProactiveReplanningFlowResult):
        raise RuntimeError("CrewAI Flow did not return ProactiveReplanningFlowResult")
    return result


def kickoff_feedback_learning_flow(
    request: MonitoringReplanRequest,
    *,
    runners: AgentRunners = DEFAULT_RUNNERS,
) -> FeedbackLearningFlowResult:
    result = create_supervisor_orchestrator_flow(
        mode=SupervisorFlowMode.FEEDBACK_LEARNING,
        monitoring_request=request,
        runners=runners,
    ).kickoff()
    if not isinstance(result, FeedbackLearningFlowResult):
        raise RuntimeError("CrewAI Flow did not return FeedbackLearningFlowResult")
    return result


def run_initial_planning_flow(
    request: PlanningRequest,
    *,
    start_date: date,
    runners: AgentRunners = DEFAULT_RUNNERS,
) -> InitialPlanningFlowResult:
    handoffs: list[AgentHandoff] = [
        _handoff(
            AgentName.COMMUNICATION,
            AgentName.SUPERVISOR,
            request,
            "Normalized planning request received from the user boundary.",
        )
    ]

    handoffs.append(
        _handoff(
            AgentName.SUPERVISOR,
            AgentName.PLANNING,
            request,
            "Create a personalized draft itinerary.",
        )
    )
    planning_response = runners.planning(request)

    distance_requests = build_distance_requests_from_plan(request, planning_response)
    if not distance_requests:
        raise ValueError("initial planning requires at least one route validation")

    route_validations: list[DistanceCostResponse] = []
    for distance_request in distance_requests:
        handoffs.append(
            _handoff(
                AgentName.PLANNING,
                AgentName.DISTANCE_COST,
                distance_request,
                "Validate travel distance, time, route feasibility, and transport cost.",
            )
        )
        route_response = runners.distance_cost(distance_request)
        route_validations.append(route_response)
        handoffs.append(
            _handoff(
                AgentName.DISTANCE_COST,
                AgentName.PLANNING,
                route_response,
                "Return route validation evidence to the planning agent.",
            )
        )

    budget_request = build_budget_scenario_from_plan(request, planning_response)
    handoffs.append(
        _handoff(
            AgentName.PLANNING,
            AgentName.BUDGET,
            budget_request,
            "Validate the full draft itinerary cost.",
        )
    )
    budget_validation = runners.budget(budget_request)
    handoffs.append(
        _handoff(
            AgentName.BUDGET,
            AgentName.PLANNING,
            budget_validation,
            "Return authoritative budget status and trade-off guidance.",
        )
    )

    risk_requests = build_risk_requests_from_plan(request, planning_response, start_date)
    if not risk_requests:
        raise ValueError("initial planning requires at least one live-context risk check")

    risk_checks: list[LiveContextRiskResponse] = []
    for risk_request in risk_requests:
        handoffs.append(
            _handoff(
                AgentName.PLANNING,
                AgentName.LIVE_CONTEXT_RISK,
                risk_request,
                "Check weather, safety, attraction status, culture, and suitability.",
            )
        )
        risk_response = runners.risk(risk_request)
        risk_checks.append(risk_response)
        handoffs.append(
            _handoff(
                AgentName.LIVE_CONTEXT_RISK,
                AgentName.PLANNING,
                risk_response,
                "Return whether the draft plan can continue, be modified, or be replaced.",
            )
        )

    communication_request = CommunicationRequest(
        intent=CommunicationIntent.PRESENT_PLAN,
        audience=request.traveller_type,
        source_payload={
            "planning_response": planning_response.model_dump(mode="json"),
            "route_validations": [
                response.model_dump(mode="json") for response in route_validations
            ],
            "budget_validation": budget_validation.model_dump(mode="json"),
            "risk_checks": [response.model_dump(mode="json") for response in risk_checks],
        },
        language="en",
    )
    handoffs.append(
        _handoff(
            AgentName.SUPERVISOR,
            AgentName.COMMUNICATION,
            communication_request,
            "Present the draft plan clearly and ask for confirmation.",
        )
    )
    user_message = runners.communication(communication_request)

    return InitialPlanningFlowResult(
        handoffs=handoffs,
        planning_response=planning_response,
        route_validations=route_validations,
        budget_validation=budget_validation,
        risk_checks=risk_checks,
        user_message=user_message,
    )


def run_booking_budget_flow(
    request: CommerceRequest,
    budget_context: BudgetContext,
    *,
    audience: TravellerType,
    runners: AgentRunners = DEFAULT_RUNNERS,
) -> BookingFlowResult:
    handoffs = [
        _handoff(
            AgentName.COMMUNICATION,
            AgentName.SUPERVISOR,
            request,
            "Normalized booking or commerce request received from the user boundary.",
        ),
        _handoff(
            AgentName.SUPERVISOR,
            AgentName.BOOKING_COMMERCE,
            request,
            "Create a proposal-only booking or commerce option.",
        ),
    ]
    commerce_response = runners.booking(request)
    handoffs.append(
        _handoff(
            AgentName.BOOKING_COMMERCE,
            AgentName.BUDGET,
            commerce_response.proposal,
            "Validate proposal costs before any user confirmation.",
        )
    )
    budget_request = build_budget_scenario_from_booking(
        commerce_response,
        budget_context,
    )
    budget_validation = runners.budget(budget_request)
    handoffs.append(
        _handoff(
            AgentName.BUDGET,
            AgentName.BOOKING_COMMERCE,
            budget_validation,
            "Return affordability status for the booking proposal.",
        )
    )

    communication_request = CommunicationRequest(
        intent=CommunicationIntent.EXPLAIN_BUDGET,
        audience=audience,
        source_payload={
            "commerce_response": commerce_response.model_dump(mode="json"),
            "budget_decision": budget_validation.decision.model_dump(mode="json"),
        },
    )
    handoffs.append(
        _handoff(
            AgentName.SUPERVISOR,
            AgentName.COMMUNICATION,
            communication_request,
            "Explain the booking budget trade-off and ask for confirmation.",
        )
    )
    user_message = runners.communication(communication_request)
    return BookingFlowResult(
        handoffs=handoffs,
        commerce_response=commerce_response,
        budget_validation=budget_validation,
        user_message=user_message,
    )


def run_proactive_replanning_flow(
    request: MonitoringReplanRequest,
    *,
    audience: TravellerType,
    runners: AgentRunners = DEFAULT_RUNNERS,
) -> ProactiveReplanningFlowResult:
    handoffs = [
        _handoff(
            AgentName.MONITORING_REPLANNING,
            AgentName.SUPERVISOR,
            request,
            "Monitoring detected a possible trip change.",
        )
    ]

    risk_request = build_risk_request_from_monitoring(request)
    risk_validation: LiveContextRiskResponse | None = None
    if risk_request is not None:
        handoffs.append(
            _handoff(
                AgentName.MONITORING_REPLANNING,
                AgentName.LIVE_CONTEXT_RISK,
                risk_request,
                "Verify the external risk before replanning.",
            )
        )
        risk_validation = runners.risk(risk_request)
        handoffs.append(
            _handoff(
                AgentName.LIVE_CONTEXT_RISK,
                AgentName.MONITORING_REPLANNING,
                risk_validation,
                "Return risk decision for proactive replanning.",
            )
        )

    handoffs.append(
        _handoff(
            AgentName.SUPERVISOR,
            AgentName.MONITORING_REPLANNING,
            request,
            "Generate alternatives and an updated itinerary draft.",
        )
    )
    monitoring_response = runners.monitoring(request)

    route_request = build_distance_request_from_replan(monitoring_response)
    route_validation: DistanceCostResponse | None = None
    if route_request is not None:
        handoffs.append(
            _handoff(
                AgentName.MONITORING_REPLANNING,
                AgentName.DISTANCE_COST,
                route_request,
                "Validate transport feasibility for the itinerary update.",
            )
        )
        route_validation = runners.distance_cost(route_request)
        handoffs.append(
            _handoff(
                AgentName.DISTANCE_COST,
                AgentName.MONITORING_REPLANNING,
                route_validation,
                "Return route impact for the itinerary update.",
            )
        )

    budget_request = build_budget_scenario_from_replan(monitoring_response)
    handoffs.append(
        _handoff(
            AgentName.MONITORING_REPLANNING,
            AgentName.BUDGET,
            budget_request,
            "Validate the cost of the recommended replan.",
        )
    )
    budget_validation = runners.budget(budget_request)
    handoffs.append(
        _handoff(
            AgentName.BUDGET,
            AgentName.MONITORING_REPLANNING,
            budget_validation,
            "Return budget status for the replan.",
        )
    )

    communication_payload = monitoring_response.model_dump(mode="json")
    communication_payload["budget_decision"] = budget_validation.decision.model_dump(
        mode="json"
    )
    communication_payload["budget_validation"] = budget_validation.model_dump(mode="json")
    if risk_validation is not None:
        communication_payload["risk_validation"] = risk_validation.model_dump(mode="json")
    if route_validation is not None:
        communication_payload["route_validation"] = route_validation.model_dump(mode="json")

    communication_request = CommunicationRequest(
        intent=CommunicationIntent.PRESENT_REPLAN,
        audience=audience,
        source_payload=communication_payload,
    )
    handoffs.append(
        _handoff(
            AgentName.SUPERVISOR,
            AgentName.COMMUNICATION,
            communication_request,
            "Alert the user and ask for confirmation before applying the replan.",
        )
    )
    user_message = runners.communication(communication_request)

    return ProactiveReplanningFlowResult(
        handoffs=handoffs,
        risk_validation=risk_validation,
        monitoring_response=monitoring_response,
        route_validation=route_validation,
        budget_validation=budget_validation,
        user_message=user_message,
    )


def run_feedback_learning_flow(
    request: MonitoringReplanRequest,
    *,
    runners: AgentRunners = DEFAULT_RUNNERS,
) -> FeedbackLearningFlowResult:
    feedback = request.feedback or next(iter(request.activity_feedback), None)
    if feedback is None:
        raise ValueError(
            "feedback learning requires MonitoringReplanRequest.feedback or activity_feedback"
        )

    feedback_question_request = CommunicationRequest(
        intent=CommunicationIntent.ASK_FEEDBACK,
        source_payload={"activity": feedback.activity_or_location},
        max_questions=2,
    )
    handoffs = [
        _handoff(
            AgentName.SUPERVISOR,
            AgentName.COMMUNICATION,
            feedback_question_request,
            "Ask short feedback questions at the user boundary.",
        )
    ]
    feedback_prompt = runners.communication(feedback_question_request)
    handoffs.append(
        _handoff(
            AgentName.COMMUNICATION,
            AgentName.MONITORING_REPLANNING,
            request,
            "Send structured feedback signal for monitoring and personalization.",
        )
    )
    monitoring_response = runners.monitoring(request)
    handoffs.append(
        _handoff(
            AgentName.MONITORING_REPLANNING,
            AgentName.PREFERENCE_MEMORY,
            feedback,
            "Record preference signal for future Planning Agent personalization.",
        )
    )
    return FeedbackLearningFlowResult(
        handoffs=handoffs,
        feedback_prompt=feedback_prompt,
        monitoring_response=monitoring_response,
    )


def build_distance_requests_from_plan(
    request: PlanningRequest,
    response: PlanningAgentResponse,
) -> list[DistanceCostRequest]:
    transport_preference = _transport_preference(request.transport_preference)
    distance_requests: list[DistanceCostRequest] = []
    for leg in response.route_legs:
        origin = _canonical_distance_location(leg.origin)
        destination = _canonical_distance_location(leg.destination)
        if origin.strip().lower() == destination.strip().lower():
            continue
        distance_requests.append(
            DistanceCostRequest(
                origin=origin,
                destination=destination,
                interests=request.interests,
                traveller_type=request.traveller_type,
                transport_preference=transport_preference,
                optimization=RouteOptimization.BALANCED,
                max_budget=request.budget,
                max_travel_hours=Decimal("4.50")
                if request.avoid_tiring_activities
                else None,
                avoid_tiring_route=request.avoid_tiring_activities,
                currency=request.currency,
            )
        )
    return distance_requests


def build_budget_scenario_from_plan(
    request: PlanningRequest,
    response: PlanningAgentResponse,
) -> BudgetScenario:
    proposed_cost = sum(
        (day.estimated_cost for day in response.draft_itinerary),
        start=Decimal("0.00"),
    )
    if proposed_cost <= 0:
        raise ValueError("planning budget handoff requires a positive proposed cost")
    return BudgetScenario(
        total_budget=request.budget,
        already_spent=Decimal("0.00"),
        proposed_costs={"draft_itinerary_total": proposed_cost},
        emergency_reserve=(request.budget * Decimal("0.10")).quantize(Decimal("0.01")),
        currency=request.currency,
        days_left=request.trip_days,
    )


def build_risk_requests_from_plan(
    request: PlanningRequest,
    response: PlanningAgentResponse,
    start_date: date,
) -> list[LiveContextRiskRequest]:
    return [
        LiveContextRiskRequest(
            location=day.city,
            activity=_activity_for_risk(day),
            attraction=_attraction_for_risk(day),
            target_date=(start_date + timedelta(days=day.day_number - 1)).isoformat(),
            traveller_type=request.traveller_type,
            mobility_constraints=request.mobility_constraints,
            risk_tolerance=RiskLevel.MEDIUM,
            raw_request=request.raw_request,
        )
        for day in response.draft_itinerary
    ]


def build_budget_scenario_from_booking(
    response: CommerceResponse,
    budget_context: BudgetContext,
) -> BudgetScenario:
    proposed_costs = response.proposal.proposed_costs
    if not proposed_costs:
        raise ValueError("booking budget handoff requires explicit proposed costs")
    return BudgetScenario(
        total_budget=budget_context.total_budget,
        already_spent=budget_context.already_spent,
        proposed_costs=proposed_costs,
        emergency_reserve=budget_context.emergency_reserve,
        currency=budget_context.currency,
        days_left=budget_context.days_left,
    )


def build_risk_request_from_monitoring(
    request: MonitoringReplanRequest,
) -> LiveContextRiskRequest | None:
    if request.trigger.value not in {"weather", "transport"}:
        return None
    if not request.location:
        raise ValueError("risk verification requires MonitoringReplanRequest.location")
    if not request.target_date:
        raise ValueError("risk verification requires MonitoringReplanRequest.target_date")
    activity = request.activity or "planned activity"
    return LiveContextRiskRequest(
        location=request.location,
        activity=_monitoring_activity_for_risk(activity),
        attraction=activity if "peak" in activity.lower() else None,
        target_date=request.target_date,
        raw_request=request.raw_request,
    )


def build_distance_request_from_replan(
    response: MonitoringReplanResponse,
) -> DistanceCostRequest | None:
    updated_day = response.itinerary_update.updated_days[0]
    origin = response.trip_progress.location
    destination = updated_day.city
    if origin.strip().lower() == destination.strip().lower():
        return None
    return DistanceCostRequest(
        origin=_canonical_distance_location(origin),
        destination=_canonical_distance_location(destination),
        optimization=RouteOptimization.BALANCED,
        max_budget=response.budget_decision.remaining_budget,
        currency=updated_day.currency,
    )


def build_budget_scenario_from_replan(
    response: MonitoringReplanResponse,
) -> BudgetScenario:
    return BudgetScenario(
        total_budget=response.budget_decision.total_budget,
        already_spent=response.budget_decision.already_spent,
        proposed_costs={
            "recommended_replan": response.itinerary_update.updated_days[
                0
            ].estimated_cost
        },
        emergency_reserve=response.budget_decision.emergency_reserve,
        currency=response.itinerary_update.updated_days[0].currency,
    )


def _handoff(
    from_agent: AgentName,
    to_agent: AgentName,
    payload: ContractModel | CommerceResponse | CommerceRequest,
    purpose: str,
) -> AgentHandoff:
    payload_type = type(payload).__name__
    if hasattr(payload, "model_dump"):
        dumped = payload.model_dump(mode="json")
    else:
        raise TypeError(f"handoff payload must be a structured model: {payload_type}")
    return AgentHandoff(
        from_agent=from_agent,
        to_agent=to_agent,
        payload_type=payload_type,
        purpose=purpose,
        payload=dumped,
    )


def _transport_preference(value: str | None) -> TransportMode | None:
    if value is None:
        return None
    normalized = value.strip().lower().replace("-", "_").replace(" ", "_")
    mapping = {
        "public_transport": TransportMode.PUBLIC_TRANSPORT,
        "public": TransportMode.PUBLIC_TRANSPORT,
        "train": TransportMode.TRAIN,
        "bus": TransportMode.BUS,
        "taxi": TransportMode.TAXI,
        "tuk_tuk": TransportMode.TUK_TUK,
        "private_car": TransportMode.PRIVATE_CAR,
        "mixed": TransportMode.MIXED,
    }
    if normalized not in mapping:
        raise ValueError(f"unsupported transport preference: {value}")
    return mapping[normalized]


def _canonical_distance_location(value: str) -> str:
    aliases = {
        "galle": "Galle Fort",
        "yala": "Yala National Park",
    }
    normalized = value.strip().lower()
    return aliases.get(normalized, value)


def _activity_for_risk(day: ItineraryDraft) -> str:
    text = " ".join(day.activities).lower()
    if "whale" in text:
        return "whale watching"
    if "hike" in text or "little adam" in text or "peak" in text:
        return "hike"
    if "temple" in text:
        return "temple visit"
    return day.activities[0]


def _attraction_for_risk(day: ItineraryDraft) -> str | None:
    text = " ".join(day.activities).lower()
    if "little adam" in text or "peak" in text:
        return "Little Adam's Peak"
    if "temple" in text and day.city.lower() == "kandy":
        return "Temple of the Tooth"
    return None


def _monitoring_activity_for_risk(activity: str) -> str:
    normalized = activity.lower()
    if "little adam" in normalized or "peak" in normalized or "hike" in normalized:
        return "hike"
    if "whale" in normalized:
        return "whale watching"
    return activity


def _require_state_value(value: Any, field_name: str) -> Any:
    if value is None:
        raise ValueError(f"SupervisorOrchestratorFlow requires {field_name}")
    return value
