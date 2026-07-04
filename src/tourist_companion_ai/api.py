"""HTTP boundary exposing validated multi-agent workflows to the frontend."""

from __future__ import annotations

import os
import re
import asyncio
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from tourist_companion_ai.agents.supervisor_agent import (
    kickoff_feedback_learning_flow,
    kickoff_initial_planning_flow,
    kickoff_proactive_replanning_flow,
)
from tourist_companion_ai.agents.console_chat import (
    present_console_result,
    route_console_turn,
)
from tourist_companion_ai.schemas import (
    BudgetStatusSnapshot,
    LiveContextRiskRequest,
    LiveContextRiskResponse,
    MonitoringReplanRequest,
    PlanningRequest,
    ReplanTrigger,
    RiskLevel,
    TravellerType,
    TripProgressSnapshot,
    UserFeedbackSignal,
)
from tourist_companion_ai.security import redact_text
from tourist_companion_ai.tools.budget_calculator import calculate_budget
from tourist_companion_ai.tools.currency_conversion import convert_currency
from tourist_companion_ai.tools.live_context_engine import evaluate_live_context_risk
from tourist_companion_ai.tools.planning_engine import parse_planning_prompt

load_dotenv()

logger = logging.getLogger(__name__)

class PlannerApiRequest(BaseModel):
    """Validated structured planning form accepted by the supervisor workflow.

    The UI and planner chat both eventually normalize into this shape before a
    trip draft can be created. Keeping this contract strict prevents the LLM
    from inventing dates, traveller counts, currencies, or other fields that the
    planning agents rely on for deterministic validation.
    """

    model_config = ConfigDict(extra="forbid")

    startingLocation: str = Field(min_length=2, max_length=120)
    startDate: date
    endDate: date | None = None
    days: int = Field(ge=1, le=30)
    budget: Decimal = Field(gt=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    travellers: int = Field(ge=1, le=20)
    interests: list[str] = Field(min_length=1, max_length=12)
    transport: str = Field(min_length=2, max_length=80)
    accommodationLevel: str = Field(min_length=2, max_length=80)
    foodPreferences: list[str] = Field(default_factory=list, max_length=12)
    mobilityRequirements: list[str] = Field(default_factory=list, max_length=12)
    pace: Literal["relaxed", "balanced", "packed"]
    avoid: list[str] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def dates_are_consistent(self) -> "PlannerApiRequest":
        """Reject impossible date ranges before any agent work starts."""
        if self.endDate is not None and self.endDate < self.startDate:
            raise ValueError("endDate must not be before startDate")
        return self


class PlannerChatHistoryItem(BaseModel):
    """One sanitized frontend planner-chat message used as conversation memory."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    message: str = Field(min_length=1, max_length=4_000)


class PlannerChatApiRequest(BaseModel):
    """Natural-language planner-chat request accepted by the CrewAI router.

    The current structured form is optional context, not a source of hidden
    authority. Chat messages must still be routed, parsed, validated, and run
    through the same supervisor flow as the guided form.
    """

    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4_000)
    history: list[PlannerChatHistoryItem] = Field(default_factory=list, max_length=20)
    currentForm: PlannerApiRequest | None = None


class RiskDateRange(BaseModel):
    """Frontend risk-check date range."""

    model_config = ConfigDict(extra="forbid")

    startDate: date
    endDate: date

    @model_validator(mode="after")
    def dates_are_consistent(self) -> "RiskDateRange":
        if self.endDate < self.startDate:
            raise ValueError("endDate must not be before startDate")
        return self


class RiskCheckApiRequest(BaseModel):
    """Frontend risk-check request accepted by the multi-agent backend."""

    model_config = ConfigDict(extra="forbid")

    destinationIds: list[str] = Field(min_length=1, max_length=12)
    dateRange: RiskDateRange | None = None
    activityIds: list[str] = Field(default_factory=list, max_length=24)


class FeedbackSignalApiRequest(BaseModel):
    """One UI feedback signal mapped into backend learning fields."""

    model_config = ConfigDict(extra="forbid")

    activityOrLocation: str = Field(min_length=1, max_length=200)
    rating: str = Field(min_length=1, max_length=40)
    starRating: int = Field(ge=1, le=5)
    reason: str = Field(min_length=1, max_length=500)
    sentiment: Literal["positive", "neutral", "negative"]


class ProactiveReplanApiRequest(BaseModel):
    """Active-trip evidence used by the proactive replanning supervisor flow."""

    model_config = ConfigDict(extra="forbid")

    tripId: str = Field(min_length=3, max_length=120)
    currentDay: int = Field(ge=1, le=30)
    location: str = Field(min_length=2, max_length=120)
    activity: str = Field(min_length=2, max_length=200)
    targetDate: date | None = None
    completedActivities: list[str] = Field(default_factory=list, max_length=100)
    upcomingActivities: list[str] = Field(default_factory=list, max_length=100)
    remainingDays: int = Field(ge=0, le=30)
    trigger: Literal["weather", "manual", "feedback", "budget", "transport"] = "weather"
    reason: str = Field(default="Proactive monitoring check requested.", min_length=1)
    feedback: FeedbackSignalApiRequest | None = None
    activityFeedback: list[FeedbackSignalApiRequest] = Field(default_factory=list)
    totalBudget: Decimal = Field(gt=0)
    spentToDate: Decimal = Field(ge=0)
    plannedRemainingCost: Decimal = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    emergencyReserve: Decimal = Field(ge=0)


INTEREST_MAP = {
    "culture": "culture",
    "wildlife": "wildlife",
    "beaches": "beaches",
    "beach": "beaches",
    "hill country": "tea estates",
    "food": "local food",
    "rail": "scenic trains",
    "surf": "beaches",
    "wellness": "culture",
}


def _planning_request(value: PlannerApiRequest) -> PlanningRequest:
    """Translate the UI contract into the strict shared planning contract."""
    original_budget = None
    original_currency = None
    exchange_rate = None
    exchange_rate_source = None
    exchange_rate_updated_at = None
    budget_lkr = value.budget.quantize(Decimal("0.01"))
    if value.currency != "LKR":
        conversion = convert_currency(value.budget, value.currency, "LKR")
        budget_lkr = conversion.converted_amount
        original_budget = conversion.original_amount
        original_currency = conversion.base_currency
        exchange_rate = conversion.exchange_rate
        exchange_rate_source = conversion.source_url
        exchange_rate_updated_at = conversion.provider_updated_at

    interests = list(
        dict.fromkeys(
            INTEREST_MAP.get(item.strip().lower(), redact_text(item.strip().lower()))
            for item in value.interests
        )
    )
    starting_point = _canonical_starting_point(redact_text(value.startingLocation))
    transport = _transport_preference(value.transport)
    avoid_lower = [item.lower() for item in value.avoid]
    return PlanningRequest(
        raw_request=(
            f"UI planner request for {value.days} days from {starting_point}; "
            f"interests: {', '.join(interests)}."
        ),
        starting_point=starting_point,
        trip_days=value.days,
        budget=budget_lkr,
        currency="LKR",
        interests=interests,
        traveller_type=TravellerType.FOREIGN,
        travel_style=value.pace,
        disliked_activities=[redact_text(item) for item in value.avoid],
        food_preferences=[redact_text(item) for item in value.foodPreferences],
        mobility_constraints=[redact_text(item) for item in value.mobilityRequirements],
        transport_preference=redact_text(transport),
        avoid_expensive_hotels="expensive hotels" in avoid_lower,
        avoid_tiring_activities=any(
            item in {"long hikes", "long drives", "very early starts"}
            for item in avoid_lower
        ),
        original_budget=original_budget,
        original_currency=original_currency,
        exchange_rate=exchange_rate,
        exchange_rate_source=exchange_rate_source,
        exchange_rate_updated_at=exchange_rate_updated_at,
    )


def _chat_planning_request(
    *,
    planning_request: PlanningRequest,
    current_form: PlannerApiRequest | None,
) -> PlanningRequest:
    """Merge chat planning intent with explicit form-side defaults.

    The natural-language request remains the authority for budget, days,
    starting point, and interests. The form only fills secondary preferences
    such as food, mobility, transport, and avoid-list constraints so the chat
    tab can share the same state as the guided form without guessing.
    """
    if current_form is None:
        return planning_request

    avoid_lower = [item.lower() for item in current_form.avoid]
    updates: dict[str, object] = {}
    if not planning_request.food_preferences:
        updates["food_preferences"] = [
            redact_text(item) for item in current_form.foodPreferences
        ]
    if not planning_request.mobility_constraints:
        updates["mobility_constraints"] = [
            redact_text(item) for item in current_form.mobilityRequirements
        ]
    if not planning_request.disliked_activities:
        updates["disliked_activities"] = [redact_text(item) for item in current_form.avoid]
    if planning_request.transport_preference is None:
        updates["transport_preference"] = _transport_preference(current_form.transport)
    if planning_request.travel_style == "balanced" and current_form.pace != "balanced":
        updates["travel_style"] = current_form.pace
    updates["avoid_expensive_hotels"] = planning_request.avoid_expensive_hotels or (
        "expensive hotels" in avoid_lower
    )
    updates["avoid_tiring_activities"] = planning_request.avoid_tiring_activities or any(
        item in {"long hikes", "long drives", "very early starts"}
        for item in avoid_lower
    )
    return planning_request.model_copy(update=updates)


def _planner_api_request_from_chat(
    *,
    planning_request: PlanningRequest,
    current_form: PlannerApiRequest | None,
) -> PlannerApiRequest:
    """Map parsed chat intent back into the stable UI planner request shape.

    Returning this request lets the frontend update the form after a successful
    chat run, so the user can inspect or edit the same data that produced the
    generated itinerary preview.
    """
    start_date = current_form.startDate if current_form is not None else date.today()
    end_date = start_date + timedelta(days=max(0, planning_request.trip_days - 1))
    source_budget = planning_request.original_budget or planning_request.budget
    source_currency = planning_request.original_currency or planning_request.currency
    pace = planning_request.travel_style
    if pace not in {"relaxed", "balanced", "packed"}:
        pace = current_form.pace if current_form is not None else "balanced"

    return PlannerApiRequest(
        startingLocation=planning_request.starting_point,
        startDate=start_date,
        endDate=end_date,
        days=planning_request.trip_days,
        budget=source_budget,
        currency=source_currency,
        travellers=current_form.travellers if current_form is not None else 1,
        interests=planning_request.interests,
        transport=planning_request.transport_preference
        or (current_form.transport if current_form is not None else "Private car"),
        accommodationLevel=current_form.accommodationLevel
        if current_form is not None
        else "Mid-range stay",
        foodPreferences=planning_request.food_preferences,
        mobilityRequirements=planning_request.mobility_constraints,
        pace=pace,
        avoid=planning_request.disliked_activities,
    )


def _canonical_starting_point(value: str) -> str:
    """Resolve explicit UI aliases into locations supported by planning evidence."""
    normalized = re.sub(r"\s+", " ", value.strip().lower())
    if "colombo" in normalized or "bandaranaike" in normalized:
        return "Colombo"
    return value.strip().title()


def _transport_preference(value: str) -> str:
    """Map free-form UI transport choices to supported specialist modes."""
    normalized = value.lower()
    if "public" in normalized:
        return "public transport"
    if ("rail" in normalized or "train" in normalized) and any(
        item in normalized for item in ("car", "taxi", "private")
    ):
        return "mixed"
    if "rail" in normalized or "train" in normalized:
        return "train"
    if "tuk" in normalized:
        return "tuk_tuk"
    if "taxi" in normalized:
        return "taxi"
    return "private_car"


def _planner_response(result, request: PlannerApiRequest) -> dict:
    """Map the strict supervisor result into the stable frontend planner contract."""
    planning = result.planning_response
    estimated_cost = sum(
        (day.estimated_cost for day in planning.draft_itinerary), Decimal("0.00")
    )
    days = []
    for index, day in enumerate(planning.draft_itinerary):
        risk = result.risk_checks[index] if index < len(result.risk_checks) else None
        risk_notes = list(day.risk_notes)
        if risk is not None:
            risk_notes.extend(risk.recommended_actions)
        days.append(
            {
                "dayNumber": day.day_number,
                "title": day.city,
                "destinations": [day.city],
                "activities": day.activities,
                "transport": day.transport,
                "hotelArea": day.hotel_area,
                "mealSuggestions": day.meal_suggestions,
                "estimatedCost": {
                    "amount": float(day.estimated_cost),
                    "currency": day.currency,
                },
                "riskNotes": list(dict.fromkeys(risk_notes)),
                "timeFeasible": day.time_feasible,
            }
        )
    events = [
        {
            "id": f"handoff-{index}",
            "fromAgent": handoff.from_agent.value,
            "toAgent": handoff.to_agent.value,
            "label": handoff.purpose,
            "status": "completed",
        }
        for index, handoff in enumerate(result.handoffs, start=1)
    ]
    return {
        "id": f"agent-plan-{datetime.now().timestamp():.0f}",
        "mode": "backend",
        "summary": planning.request_summary,
        "estimatedCost": {"amount": float(estimated_cost), "currency": "LKR"},
        "days": days,
        "riskNotes": list(
            dict.fromkeys(
                note
                for response in result.risk_checks
                for note in response.recommended_actions
            )
        ),
        "budgetStatus": result.budget_validation.decision.status.value,
        "requiresConfirmation": result.user_message.confirmation_required,
        "workflowEvents": events,
        "sourceRequest": {
            "amount": float(request.budget),
            "currency": request.currency,
        },
    }


def _risk_requests(value: RiskCheckApiRequest) -> list[LiveContextRiskRequest]:
    """Translate frontend risk-check inputs into strict risk-agent requests."""
    target_date = (
        value.dateRange.startDate if value.dateRange is not None else date.today()
    )
    activity = _display_label(value.activityIds[0]) if value.activityIds else None
    return [
        LiveContextRiskRequest(
            location=_display_label(destination),
            activity=activity,
            attraction=activity,
            target_date=target_date.isoformat(),
            traveller_type=TravellerType.FOREIGN,
            risk_tolerance=RiskLevel.MEDIUM,
        )
        for destination in value.destinationIds
    ]


def _risk_response(responses: list[LiveContextRiskResponse]) -> dict:
    """Map risk-agent responses into the stable frontend risk-check contract."""
    risk_level = max(
        (response.risk_report.risk_level for response in responses),
        key=_risk_rank,
    )
    notes = list(
        dict.fromkeys(
            [
                note
                for response in responses
                for finding in response.findings
                for note in finding.notes
            ]
            + [response.risk_report.recommended_action for response in responses]
        )
    )
    actions = list(
        dict.fromkeys(
            action
            for response in responses
            for action in response.recommended_actions
        )
    )
    return {
        "mode": "backend",
        "level": _frontend_risk_level(risk_level),
        "notes": notes,
        "recommendedActions": actions,
    }


def _display_label(value: str) -> str:
    """Turn frontend slugs into readable Sri Lanka location/activity labels."""
    return value.replace("-", " ").replace("_", " ").strip().title()


def _risk_rank(value: RiskLevel) -> int:
    return {
        RiskLevel.LOW: 0,
        RiskLevel.MEDIUM: 1,
        RiskLevel.HIGH: 2,
        RiskLevel.CRITICAL: 3,
    }[value]


def _frontend_risk_level(value: RiskLevel) -> str:
    if value in {RiskLevel.HIGH, RiskLevel.CRITICAL}:
        return "high"
    if value == RiskLevel.MEDIUM:
        return "watch"
    return "low"


async def health(_: Request) -> JSONResponse:
    """Report whether required LLM configuration is present."""
    configured = bool(os.getenv("GEMINI_API_KEY") and os.getenv("CREWAI_MODEL"))
    return JSONResponse({"status": "ok" if configured else "configuration_required"})


async def create_trip_plan(http_request: Request) -> JSONResponse:
    """Run the real initial-planning supervisor and return its validated evidence."""
    if not os.getenv("GEMINI_API_KEY") or not os.getenv("CREWAI_MODEL"):
        return JSONResponse({"detail": "Gemini configuration is missing"}, status_code=503)
    try:
        request = PlannerApiRequest.model_validate(await http_request.json())
        planning_request = _planning_request(request)
        result = await asyncio.to_thread(
            kickoff_initial_planning_flow,
            planning_request,
            start_date=request.startDate,
        )
        return JSONResponse(_planner_response(result, request))
    except (ValidationError, ValueError, RuntimeError) as exc:
        return JSONResponse({"detail": str(exc)}, status_code=422)
    except Exception as exc:  # pragma: no cover - exercised through provider SDKs
        status_code = _provider_error_status(exc)
        if status_code is not None:
            return JSONResponse(
                {"detail": _provider_error_detail(exc, status_code)},
                status_code=status_code,
            )
        logger.exception("Unexpected AI planning backend failure")
        return JSONResponse(
            {"detail": "AI planning backend failed unexpectedly; check backend logs"},
            status_code=500,
        )


async def create_planner_chat(http_request: Request) -> JSONResponse:
    """Handle one AI Planner chat turn without bypassing validation.

    Flow:
    1. CrewAI classifies whether the message is conversation or a planning task.
    2. Complete planning tasks are parsed into the strict PlanningRequest.
    3. The normal initial-planning supervisor produces the authoritative plan.
    4. A presentation agent explains the immutable supervisor evidence.
    """
    if not os.getenv("GEMINI_API_KEY") or not os.getenv("CREWAI_MODEL"):
        return JSONResponse({"detail": "Gemini configuration is missing"}, status_code=503)
    try:
        request = PlannerChatApiRequest.model_validate(await http_request.json())
        history = [item.model_dump() for item in request.history]
        # The router decides intent only. It does not calculate routes, costs,
        # risks, or booking facts; specialist flows do that after validation.
        decision = await asyncio.to_thread(
            route_console_turn,
            request.message,
            pending_confirmation=False,
            accepted_in_session=False,
            history=history,
            session_context=(
                {"current_form": request.currentForm.model_dump(mode="json")}
                if request.currentForm is not None
                else None
            ),
        )

        if decision.kind != "workflow":
            return JSONResponse(
                {
                    "mode": "backend",
                    "kind": "conversation",
                    "message": decision.message,
                    "questions": [],
                }
            )
        if decision.workflow != "initial_planning":
            return JSONResponse(
                {
                    "mode": "backend",
                    "kind": "conversation",
                    "message": (
                        decision.message
                        or "I can help with trip planning here. For booking, live-trip, "
                        "or feedback flows, open the matching app section."
                    ),
                    "questions": [],
                }
            )

        workflow_prompt = decision.resolved_request or request.message
        try:
            # Keep the parser strict: incomplete prompts become follow-up
            # questions instead of silently inheriting critical trip facts.
            planning_request = parse_planning_prompt(workflow_prompt)
        except ValueError as exc:
            return JSONResponse(
                {
                    "mode": "backend",
                    "kind": "conversation",
                    "message": _planner_chat_missing_detail_message(str(exc)),
                    "questions": [_planner_chat_missing_detail_question(str(exc))],
                }
            )

        planning_request = _chat_planning_request(
            planning_request=planning_request,
            current_form=request.currentForm,
        )
        planner_request = _planner_api_request_from_chat(
            planning_request=planning_request,
            current_form=request.currentForm,
        )
        result = await asyncio.to_thread(
            kickoff_initial_planning_flow,
            planning_request,
            start_date=planner_request.startDate,
        )
        plan_payload = _planner_response(result, planner_request)
        # Presentation may change wording only; the JSON plan payload above is
        # composed from supervisor evidence and remains authoritative.
        presentation = await asyncio.to_thread(
            present_console_result,
            workflow_prompt,
            result.model_dump(mode="json"),
        )
        return JSONResponse(
            {
                "mode": "backend",
                "kind": "workflow",
                "message": presentation.message,
                "questions": presentation.questions,
                "request": planner_request.model_dump(mode="json"),
                "plan": plan_payload,
            }
        )
    except ValidationError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=422)
    except Exception as exc:  # pragma: no cover - exercised through provider SDKs
        status_code = _provider_error_status(exc)
        if status_code is not None:
            return JSONResponse(
                {"detail": _provider_error_detail(exc, status_code)},
                status_code=status_code,
            )
        logger.exception("Unexpected planner chat backend failure")
        return JSONResponse(
            {"detail": "AI planner chat backend failed unexpectedly; check backend logs"},
            status_code=500,
        )


def _planner_chat_missing_detail_message(error: str) -> str:
    """Turn strict prompt-parse failures into a natural chat prompt."""
    return (
        "I can plan that, but I need one more detail before the planning agents run: "
        f"{error}."
    )


def _planner_chat_missing_detail_question(error: str) -> str:
    """Return the shortest useful follow-up question for incomplete planner chat."""
    text = error.lower()
    if "number of trip days" in text:
        return "How many days will you travel?"
    if "currency and budget" in text:
        return "What is your budget, including the currency?"
    if "starting point" in text:
        return "Where in Sri Lanka should the trip start?"
    if "supported interest" in text:
        return "What interests should I plan around, such as wildlife, beaches, culture, food, tea estates, hiking, or scenic trains?"
    return "Could you add the missing trip detail?"


async def create_proactive_replan(http_request: Request) -> JSONResponse:
    """Run monitoring, risk, budget, replanning, and communication handoffs."""
    if not os.getenv("GEMINI_API_KEY") or not os.getenv("CREWAI_MODEL"):
        return JSONResponse({"detail": "Gemini configuration is missing"}, status_code=503)
    try:
        request = ProactiveReplanApiRequest.model_validate(await http_request.json())
        monitoring_request = _monitoring_request_from_proactive_request(request)
        result = await asyncio.to_thread(
            kickoff_proactive_replanning_flow,
            monitoring_request,
            audience=TravellerType.FOREIGN,
        )
        return JSONResponse(_proactive_replan_response(result))
    except (ValidationError, ValueError, RuntimeError) as exc:
        return JSONResponse({"detail": str(exc)}, status_code=422)
    except Exception as exc:  # pragma: no cover - exercised through provider SDKs
        status_code = _provider_error_status(exc)
        if status_code is not None:
            return JSONResponse(
                {"detail": _provider_error_detail(exc, status_code)},
                status_code=status_code,
            )
        logger.exception("Unexpected proactive replanning backend failure")
        return JSONResponse(
            {"detail": "AI proactive replanning backend failed unexpectedly; check backend logs"},
            status_code=500,
        )


async def create_feedback_learning(http_request: Request) -> JSONResponse:
    """Accept structured UI feedback and run the backend feedback-learning flow."""
    if not os.getenv("GEMINI_API_KEY") or not os.getenv("CREWAI_MODEL"):
        return JSONResponse({"detail": "Gemini configuration is missing"}, status_code=503)
    try:
        request = ProactiveReplanApiRequest.model_validate(await http_request.json())
        monitoring_request = _monitoring_request_from_proactive_request(
            request.model_copy(update={"trigger": "feedback"})
        )
        result = await asyncio.to_thread(
            kickoff_feedback_learning_flow,
            monitoring_request,
        )
        return JSONResponse(_feedback_learning_response(result))
    except (ValidationError, ValueError, RuntimeError) as exc:
        return JSONResponse({"detail": str(exc)}, status_code=422)
    except Exception as exc:  # pragma: no cover - exercised through provider SDKs
        status_code = _provider_error_status(exc)
        if status_code is not None:
            return JSONResponse(
                {"detail": _provider_error_detail(exc, status_code)},
                status_code=status_code,
            )
        logger.exception("Unexpected feedback-learning backend failure")
        return JSONResponse(
            {"detail": "AI feedback-learning backend failed unexpectedly; check backend logs"},
            status_code=500,
        )


def _monitoring_request_from_proactive_request(
    request: ProactiveReplanApiRequest,
) -> MonitoringReplanRequest:
    """Convert frontend active-trip evidence into the backend monitoring contract."""
    feedback = _feedback_signal_from_api(request.feedback) if request.feedback else None
    return MonitoringReplanRequest(
        trip_id=redact_text(request.tripId),
        raw_request=redact_text(request.reason),
        trigger=ReplanTrigger(request.trigger),
        location=redact_text(request.location),
        activity=redact_text(request.activity),
        target_date=request.targetDate.isoformat() if request.targetDate else None,
        feedback=feedback,
        activity_feedback=[
            _feedback_signal_from_api(signal) for signal in request.activityFeedback
        ],
        trip_progress=TripProgressSnapshot(
            trip_id=redact_text(request.tripId),
            current_day=request.currentDay,
            location=redact_text(request.location),
            completed_activities=[
                redact_text(item) for item in request.completedActivities
            ],
            upcoming_activities=[
                redact_text(item) for item in request.upcomingActivities
            ],
            remaining_days=request.remainingDays,
        ),
        budget_status=BudgetStatusSnapshot(
            trip_id=redact_text(request.tripId),
            total_budget=request.totalBudget.quantize(Decimal("0.01")),
            spent_to_date=request.spentToDate.quantize(Decimal("0.01")),
            planned_remaining_cost=request.plannedRemainingCost.quantize(
                Decimal("0.01")
            ),
            currency=request.currency,
            emergency_reserve=request.emergencyReserve.quantize(Decimal("0.01")),
        ),
    )


def _feedback_signal_from_api(signal: FeedbackSignalApiRequest) -> UserFeedbackSignal:
    """Map UI star feedback into the shared feedback-learning schema."""
    return UserFeedbackSignal(
        activity_or_location=redact_text(signal.activityOrLocation),
        rating=redact_text(signal.rating),
        star_rating=signal.starRating,
        reason=redact_text(signal.reason),
        sentiment=signal.sentiment,
    )


def _proactive_replan_response(result) -> dict:
    response = result.monitoring_response
    return _monitoring_response_payload(
        response=response,
        message=result.user_message.message,
        handoffs=result.handoffs,
    )


def _feedback_learning_response(result) -> dict:
    """Map feedback-learning output into the same UI proposal contract."""
    return _monitoring_response_payload(
        response=result.monitoring_response,
        message=result.feedback_prompt.message,
        handoffs=result.handoffs,
        feedback_questions=result.feedback_prompt.questions,
    )


def _monitoring_response_payload(
    *,
    response,
    message: str,
    handoffs: list,
    feedback_questions: list[str] | None = None,
) -> dict:
    """Map monitoring/replanning evidence into a stable frontend contract."""
    updated_day = response.itinerary_update.updated_days[0]
    recommended_difference = response.replan_proposal.alternative_options[
        response.replan_proposal.recommended_option
    ].cost_difference
    alternatives = [
        {
            "id": f"option-{index}",
            "description": option.description,
            "costDifference": {
                "amount": float(option.cost_difference),
                "currency": updated_day.currency,
            },
            "budgetStatus": calculate_budget(
                response.budget_decision.total_budget,
                response.budget_decision.already_spent,
                {
                    "replan_option": max(
                        Decimal("0.00"),
                        updated_day.estimated_cost
                        + option.cost_difference
                        - recommended_difference,
                    ).quantize(Decimal("0.01"))
                },
                response.budget_decision.emergency_reserve,
            ).status.value,
        }
        for index, option in enumerate(response.replan_proposal.alternative_options)
    ]
    return {
        "mode": "backend",
        "alertTitle": response.notification.title,
        "message": message,
        "reason": response.reason_for_replan,
        "shouldReplan": response.should_replan,
        "recommendedOption": response.replan_proposal.recommended_option,
        "alternatives": alternatives,
        "budgetStatus": response.budget_decision.status.value,
        "feedbackQuestions": feedback_questions or [],
        "updatedDay": {
            "dayNumber": updated_day.day_number,
            "title": updated_day.city,
            "activities": updated_day.activities,
            "transport": updated_day.transport,
            "hotelArea": updated_day.hotel_area,
            "mealSuggestions": updated_day.meal_suggestions,
            "estimatedCost": {
                "amount": float(updated_day.estimated_cost),
                "currency": updated_day.currency,
            },
            "riskNotes": updated_day.risk_notes,
        },
        "workflowEvents": [
            {
                "id": f"replan-handoff-{index}",
                "fromAgent": handoff.from_agent.value,
                "toAgent": handoff.to_agent.value,
                "label": handoff.purpose,
                "status": "completed",
            }
            for index, handoff in enumerate(handoffs, start=1)
        ],
    }


def _provider_error_status(exc: Exception) -> int | None:
    """Map external LLM/provider exceptions to HTTP statuses the UI can explain."""
    provider_status = getattr(exc, "status_code", None)
    message = str(exc).lower()
    if provider_status == 429 or "resource_exhausted" in message or "quota" in message:
        return 429
    if provider_status in {401, 403} or "api key" in message or "permission" in message:
        return 503
    if provider_status in {408, 500, 502, 503, 504}:
        return 503
    return None


def _provider_error_detail(exc: Exception, status_code: int) -> str:
    """Return a safe, user-facing explanation without leaking credentials."""
    if status_code == 429:
        return (
            "Gemini quota or rate limit was exceeded. Wait for the quota window "
            "to reset, use a key with available quota, or switch CREWAI_MODEL to "
            "a model with available quota."
        )
    return (
        "The configured AI provider rejected or could not complete the request. "
        f"Provider message: {_sanitize_provider_message(str(exc))}"
    )


def _sanitize_provider_message(message: str) -> str:
    """Keep provider diagnostics useful while avoiding accidental secret exposure."""
    compact = re.sub(r"\s+", " ", redact_text(message, max_chars=1_000)).strip()
    return compact[:500]


async def check_trip_risk(http_request: Request) -> JSONResponse:
    """Run the Live Context & Risk Agent for frontend risk-check requests."""
    try:
        request = RiskCheckApiRequest.model_validate(await http_request.json())
        responses = [
            evaluate_live_context_risk(risk_request)
            for risk_request in _risk_requests(request)
        ]
        return JSONResponse(_risk_response(responses))
    except (ValidationError, ValueError, RuntimeError) as exc:
        return JSONResponse({"detail": str(exc)}, status_code=422)


def run_api() -> None:
    """Run the frontend-facing HTTP API with Uvicorn."""
    import uvicorn

    uvicorn.run(
        "tourist_companion_ai.api:app",
        host=os.getenv("TOURIST_COMPANION_API_HOST", "127.0.0.1"),
        port=int(os.getenv("TOURIST_COMPANION_API_PORT", "8000")),
        reload=os.getenv("TOURIST_COMPANION_API_RELOAD", "").lower() == "true",
    )


app = Starlette(
    debug=False,
    routes=[
        Route("/health", health, methods=["GET"]),
        Route("/api/ai/trip-plan", create_trip_plan, methods=["POST"]),
        Route("/api/ai/planner-chat", create_planner_chat, methods=["POST"]),
        Route("/api/ai/risk-check", check_trip_risk, methods=["POST"]),
        Route("/api/ai/proactive-replan", create_proactive_replan, methods=["POST"]),
        Route("/api/ai/feedback-learning", create_feedback_learning, methods=["POST"]),
    ],
)


if __name__ == "__main__":
    run_api()
