"""Deterministic communication helpers for user-facing travel messages."""

from __future__ import annotations

from typing import Any

from tourist_companion_ai.schemas import (
    CommunicationIntent,
    CommunicationRequest,
    CommunicationResponse,
    RiskLevel,
    TravellerType,
)


def compose_communication_response(
    request: CommunicationRequest,
) -> CommunicationResponse:
    """Convert internal agent payloads into user-facing text only.

    This layer deliberately avoids route, budget, or risk decisions. It only
    summarizes decisions already present in ``source_payload`` and asks for
    confirmation when the payload indicates a user-visible change.
    """
    if request.intent == CommunicationIntent.PRESENT_PLAN:
        response = _present_plan(request)
    elif request.intent == CommunicationIntent.PRESENT_REPLAN:
        response = _present_replan(request)
    elif request.intent == CommunicationIntent.ASK_FEEDBACK:
        response = _ask_feedback(request)
    elif request.intent == CommunicationIntent.EXPLAIN_BUDGET:
        response = _explain_budget(request)
    elif request.intent == CommunicationIntent.ALERT:
        response = _format_alert(request)
    else:
        response = _general_message(request)

    return _apply_language(response, request.language)


def compose_chat_message(request: CommunicationRequest) -> CommunicationResponse:
    return compose_communication_response(request)


def prepare_voice_script(request: CommunicationRequest) -> str:
    response = compose_communication_response(request)
    return (
        response.message.replace("LKR", "Sri Lankan rupees")
        .replace("->", "to")
        .replace("  ", " ")
    )


def translate_message(message: str, language: str = "en") -> str:
    if language.lower() == "en":
        return message
    return f"[Mock {language} translation] {message}"


def ask_quick_questions(request: CommunicationRequest) -> list[str]:
    return _feedback_questions(request)[: request.max_questions]


def format_alert_message(request: CommunicationRequest) -> CommunicationResponse:
    return _apply_language(_format_alert(request), request.language)


def build_feedback_form(request: CommunicationRequest) -> CommunicationResponse:
    return _apply_language(_ask_feedback(request), request.language)


def parse_communication_prompt(
    prompt: str,
    source_payload: dict[str, Any] | None = None,
) -> CommunicationRequest:
    text = prompt.lower()
    payload = source_payload or {}
    if "feedback" in text or "2 short questions" in text:
        return CommunicationRequest(
            intent=CommunicationIntent.ASK_FEEDBACK,
            source_payload=payload,
            max_questions=2,
        )
    if "budget" in text or "trade-off" in text or "tradeoff" in text:
        return CommunicationRequest(
            intent=CommunicationIntent.EXPLAIN_BUDGET,
            source_payload=payload,
        )
    if "alert" in text or "warning" in text:
        return CommunicationRequest(
            intent=CommunicationIntent.ALERT,
            source_payload=payload,
        )
    if "replan" in text or "updated plan" in text:
        return CommunicationRequest(
            intent=CommunicationIntent.PRESENT_REPLAN,
            source_payload=payload,
        )
    if "plan" in text or "itinerary" in text:
        return CommunicationRequest(
            intent=CommunicationIntent.PRESENT_PLAN,
            source_payload=payload,
        )
    return CommunicationRequest(
        intent=CommunicationIntent.GENERAL,
        source_payload={"message": prompt, **payload},
    )


def _present_plan(request: CommunicationRequest) -> CommunicationResponse:
    payload = request.source_payload
    planning = _required(payload, "planning_response")
    summary = _required(planning, "request_summary")
    days = _required(planning, "draft_itinerary")
    budget_status = _get(
        payload,
        "budget_validation",
        "decision",
        "status",
    )
    if budget_status is None:
        raise ValueError("present_plan payload requires budget_validation.decision.status")
    risk_checks = _required(payload, "risk_checks")
    route_checks = _required(payload, "route_validations")
    if not isinstance(days, list):
        raise ValueError("present_plan payload requires planning_response.draft_itinerary list")
    if not isinstance(route_checks, list):
        raise ValueError("present_plan payload requires route_validations list")
    if not isinstance(risk_checks, list):
        raise ValueError("present_plan payload requires risk_checks list")

    day_count = len(days)
    route_count = len(route_checks)
    risk_count = len(risk_checks)
    parts = [
        f"{summary}",
        f"This is a draft plan with {day_count} day(s).",
        f"Route validation checked {route_count} travel leg(s).",
    ]
    if budget_status:
        parts.append(f"Budget status: {str(budget_status).replace('_', ' ')}.")
    parts.append(f"Live context checked {risk_count} day/activity item(s).")
    parts.append(
        "Please confirm whether you accept this draft for the current session. "
        "It is not persisted or active yet."
    )

    return CommunicationResponse(
        intent=request.intent,
        message=" ".join(parts),
        questions=["Do you want to use this draft itinerary?"],
        confirmation_required=True,
        alert_level=_max_payload_risk_level(risk_checks),
        language=request.language,
    )


def _present_replan(request: CommunicationRequest) -> CommunicationResponse:
    payload = request.source_payload
    reason = _get(payload, "reason_for_replan", default="the plan needs an update")
    update_summary = _get(payload, "itinerary_update", "update_summary")
    recommendation = _recommended_replan_option(payload)
    budget_status = _get(payload, "budget_decision", "status")
    audience_note = (
        "I will keep the wording simple and include practical timing details."
        if request.audience == TravellerType.FOREIGN
        else "I will keep it practical for local travel."
    )

    parts = [
        f"Your plan should be updated because {str(reason).rstrip('.')}.",
        f"Recommended change: {recommendation}.",
    ]
    if update_summary:
        parts.append(f"Itinerary update: {update_summary}")
    if budget_status:
        parts.append(f"Budget check: {str(budget_status).replace('_', ' ')}.")
    parts.append(audience_note)
    parts.append("Please confirm before I apply this change.")

    return CommunicationResponse(
        intent=request.intent,
        message=" ".join(parts),
        questions=["Do you want me to apply this updated plan?"],
        confirmation_required=True,
        alert_level=_payload_risk_level(payload),
        language=request.language,
    )


def _ask_feedback(request: CommunicationRequest) -> CommunicationResponse:
    questions = _feedback_questions(request)[: request.max_questions]
    activity = _get(
        request.source_payload,
        "activity",
        default=_get(request.source_payload, "activity_or_location", default="this activity"),
    )
    return CommunicationResponse(
        intent=request.intent,
        message=f"Please answer these quick questions about {activity}.",
        questions=questions,
        confirmation_required=False,
        alert_level=RiskLevel.LOW,
        language=request.language,
    )


def _explain_budget(request: CommunicationRequest) -> CommunicationResponse:
    payload = request.source_payload
    budget = _get(payload, "budget_decision", default=payload)
    status = str(_get(budget, "status", default="unknown")).replace("_", " ")
    remaining = _get(budget, "remaining_budget")
    proposed = _get(budget, "proposed_cost")
    suggestions = _get(budget, "trade_off_suggestions", default=[])

    if status == "over budget":
        opening = "This option does not fit the safe budget."
    elif status == "tight":
        opening = "This option can work, but the remaining budget is tight."
    elif status == "within budget":
        opening = "This option fits the current budget."
    else:
        opening = "Here is the budget trade-off."

    parts = [opening]
    if proposed is not None:
        parts.append(f"The proposed change costs about LKR {proposed}.")
    if remaining is not None:
        parts.append(f"That leaves about LKR {remaining}.")
    if suggestions:
        parts.append(f"Best trade-off: {suggestions[0]}")
    else:
        parts.append("To reduce cost, choose public transport or remove optional paid activities.")
    parts.append("Please choose the trade-off you prefer; I will not change the plan without confirmation.")

    return CommunicationResponse(
        intent=request.intent,
        message=" ".join(str(part) for part in parts),
        questions=["Which budget trade-off do you prefer?"],
        confirmation_required=True,
        alert_level=RiskLevel.MEDIUM if status in {"tight", "over budget"} else RiskLevel.LOW,
        language=request.language,
    )


def _format_alert(request: CommunicationRequest) -> CommunicationResponse:
    payload = request.source_payload
    title = _get(payload, "title", default="Trip alert")
    message = _get(payload, "message", default=_get(payload, "reason_for_replan", default="Your plan needs attention."))
    action = _first(
        _get(payload, "recommended_actions", default=[]),
        default=_get(payload, "itinerary_update", "update_summary", default="Please review the plan before continuing."),
    )
    alert_level = _payload_risk_level(payload)
    return CommunicationResponse(
        intent=request.intent,
        message=f"{title}: {message} Recommended action: {action}",
        questions=["Should I show safer alternatives?"],
        confirmation_required=True,
        alert_level=alert_level,
        language=request.language,
    )


def _general_message(request: CommunicationRequest) -> CommunicationResponse:
    message = _get(
        request.source_payload,
        "message",
        default="I can explain the plan, ask feedback questions, translate, or format alerts.",
    )
    return CommunicationResponse(
        intent=request.intent,
        message=str(message),
        questions=[],
        confirmation_required=False,
        alert_level=RiskLevel.LOW,
        language=request.language,
    )


def _feedback_questions(request: CommunicationRequest) -> list[str]:
    activity = _get(
        request.source_payload,
        "activity",
        default=_get(request.source_payload, "activity_or_location", default="this activity"),
    )
    return [
        f"How many stars out of 5 would you give {activity}?",
        "Which activity should I give more or less space to next?",
        "Was it too crowded, too expensive, or too tiring?",
        "Should the next plan be slower or more active?",
        "Do you want food, culture, nature, or rest next?",
    ]


def _recommended_replan_option(payload: dict[str, Any]) -> str:
    proposal = _get(payload, "replan_proposal", default={})
    options = _get(proposal, "alternative_options", default=[])
    index = int(_get(proposal, "recommended_option", default=0) or 0)
    if isinstance(options, list) and options:
        selected = options[min(index, len(options) - 1)]
        description = _get(selected, "description")
        if description:
            return str(description).rstrip(".")
    return "use the recommended alternative from the replanning agent"


def _payload_risk_level(payload: dict[str, Any]) -> RiskLevel:
    value = _get(payload, "risk_report", "risk_level")
    if value is None:
        value = _get(payload, "alert_level", default=RiskLevel.LOW)
    try:
        return RiskLevel(str(value))
    except ValueError:
        return RiskLevel.LOW


def _max_payload_risk_level(items: Any) -> RiskLevel:
    levels = {
        RiskLevel.LOW: 0,
        RiskLevel.MEDIUM: 1,
        RiskLevel.HIGH: 2,
        RiskLevel.CRITICAL: 3,
    }
    max_level = RiskLevel.LOW
    if not isinstance(items, list):
        return max_level
    for item in items:
        value = _get(item, "risk_report", "risk_level", default=RiskLevel.LOW)
        try:
            level = RiskLevel(str(value))
        except ValueError:
            level = RiskLevel.LOW
        if levels[level] > levels[max_level]:
            max_level = level
    return max_level


def _apply_language(
    response: CommunicationResponse,
    language: str,
) -> CommunicationResponse:
    if language.lower() == "en":
        return response.model_copy(update={"language": language})
    return response.model_copy(
        update={
            "message": translate_message(response.message, language),
            "questions": [translate_message(question, language) for question in response.questions],
            "language": language,
        }
    )


def _get(payload: Any, *keys: str, default: Any = None) -> Any:
    current = payload
    for key in keys:
        if isinstance(current, dict):
            current = current.get(key, default)
        else:
            current = getattr(current, key, default)
        if current is default:
            return default
    return current


def _required(payload: Any, *keys: str) -> Any:
    missing = object()
    value = _get(payload, *keys, default=missing)
    if value is missing or value is None:
        path = ".".join(keys)
        raise ValueError(f"communication payload requires {path}")
    return value


def _first(values: Any, default: Any = None) -> Any:
    if isinstance(values, list) and values:
        return values[0]
    return default
