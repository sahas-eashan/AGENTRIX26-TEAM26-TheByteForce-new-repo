"""Deterministic monitoring and proactive replanning helpers."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from tourist_companion_ai.schemas import (
    BudgetDecision,
    BudgetStatusSnapshot,
    ItineraryDraft,
    ItineraryUpdate,
    MonitoringReplanRequest,
    MonitoringReplanResponse,
    NotificationMessage,
    ReplanOption,
    ReplanProposal,
    ReplanTrigger,
    RiskReport,
    TripProgressSnapshot,
    UserFeedbackSignal,
)
from tourist_companion_ai.security import redact_text
from tourist_companion_ai.tools.budget_calculator import calculate_budget
from tourist_companion_ai.tools.live_context_engine import (
    evaluate_live_context_risk,
    parse_live_context_prompt,
)

DEFAULT_DATA_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "monitoring_replanning_mock_data.json"
)
MONEY = Decimal("0.01")


def _money(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(MONEY)


def _normalized(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


@lru_cache(maxsize=1)
def _load_default_data() -> dict[str, Any]:
    return json.loads(DEFAULT_DATA_PATH.read_text(encoding="utf-8-sig"))


def load_monitoring_data(path: Path | None = None) -> dict[str, Any]:
    if path is None:
        return _load_default_data()
    return json.loads(path.read_text(encoding="utf-8-sig"))


def parse_monitoring_prompt(
    prompt: str,
    today: date = date(2026, 6, 20),
) -> MonitoringReplanRequest:
    safe_prompt = redact_text(prompt, max_chars=2_000)
    text = _normalized(prompt)
    if "little adam" in text or "heavy rain" in text:
        return MonitoringReplanRequest(
            trip_id="demo-trip-001",
            raw_request=safe_prompt,
            trigger=ReplanTrigger.WEATHER,
            location="Ella",
            activity="Little Adam's Peak",
            target_date=(today + timedelta(days=1)).isoformat(),
        )
    if "rated" in text or "stars" in text or "/5" in text or "out of 5" in text or "crowded" in text:
        feedback_signals = _parse_star_feedback_signals(prompt)
        primary_feedback = feedback_signals[0] if feedback_signals else UserFeedbackSignal(
            activity_or_location="Sigiriya",
            rating="bad",
            star_rating=1,
            reason="too crowded",
            sentiment="negative",
        )
        return MonitoringReplanRequest(
            trip_id="demo-trip-sigiriya",
            raw_request=safe_prompt,
            trigger=ReplanTrigger.FEEDBACK,
            location="Sigiriya",
            activity=primary_feedback.activity_or_location,
            feedback=primary_feedback,
            activity_feedback=feedback_signals[1:],
        )
    if "spent" in text or "budget" in text:
        extra_spend_match = re.search(r"lkr\s*([\d,]+)", text)
        extra_spend = (
            Decimal(extra_spend_match.group(1).replace(",", ""))
            if extra_spend_match
            else Decimal("20000")
        )
        base = get_budget_status("demo-trip-budget")
        return MonitoringReplanRequest(
            trip_id="demo-trip-budget",
            raw_request=safe_prompt,
            trigger=ReplanTrigger.BUDGET,
            location="Mirissa",
            activity="remaining trip",
            budget_status=base.model_copy(
                update={"spent_to_date": base.spent_to_date + extra_spend}
            ),
        )
    return MonitoringReplanRequest(raw_request=safe_prompt, trigger=ReplanTrigger.MANUAL)


def get_trip_progress(
    trip_id: str,
    data: dict[str, Any] | None = None,
) -> TripProgressSnapshot:
    data = data or load_monitoring_data()
    for record in data["trip_progress"]:
        if record["trip_id"] == trip_id:
            return TripProgressSnapshot.model_validate(record)
    raise ValueError(f"unknown trip_id: {trip_id}")


def get_budget_status(
    trip_id: str,
    data: dict[str, Any] | None = None,
) -> BudgetStatusSnapshot:
    data = data or load_monitoring_data()
    for record in data["budget_statuses"]:
        if record["trip_id"] == trip_id:
            return BudgetStatusSnapshot.model_validate(record)
    raise ValueError(f"unknown trip_id: {trip_id}")


def record_feedback_signal(request: MonitoringReplanRequest) -> UserFeedbackSignal | None:
    return request.feedback or next(iter(request.activity_feedback), None)


def validate_replan_budget(
    budget_status: BudgetStatusSnapshot,
    proposed_cost: Decimal,
) -> BudgetDecision:
    return calculate_budget(
        budget_status.total_budget,
        budget_status.spent_to_date,
        {"updated_itinerary": proposed_cost},
        budget_status.emergency_reserve,
    )


def propose_replan(
    request: MonitoringReplanRequest,
    data: dict[str, Any] | None = None,
) -> tuple[ReplanProposal, dict[str, Any]]:
    data = data or load_monitoring_data()
    template = _find_template(request, data)
    options = [
        ReplanOption(
            description=option["description"],
            cost_difference=_money(option["cost_difference"]),
        )
        for option in template["options"]
    ]
    reason = _reason_for_replan(request)
    proposal = ReplanProposal(
        reason_for_replan=reason,
        original_plan_problem=_original_problem(request),
        alternative_options=options,
        recommended_option=_recommended_option_from_feedback(
            request,
            template,
            default_index=template["recommended_option"],
        ),
    )
    return proposal, template


def build_itinerary_update(
    request: MonitoringReplanRequest,
    progress: TripProgressSnapshot,
    template: dict[str, Any],
    recommended_option: int | None = None,
) -> ItineraryUpdate:
    selected_index = template["recommended_option"] if recommended_option is None else recommended_option
    selected = template["options"][selected_index]
    activities, feedback_notes = _adapt_next_activities_from_feedback(
        selected["activities"],
        request,
        progress,
    )
    updated_day = ItineraryDraft(
        day_number=template["affected_days"][0],
        city=template["updated_city"],
        activities=activities,
        transport=["Keep transport light and confirm timing before departure."],
        hotel_area=f"{template['updated_city']} central guesthouse area",
        meal_suggestions=["Local rice and curry", "Low-cost cafe stop"],
        estimated_cost=_money(selected["estimated_cost"]),
        currency="LKR",
        time_feasible=True,
        risk_notes=list(dict.fromkeys([*selected["risk_notes"], *feedback_notes])),
    )
    return ItineraryUpdate(
        trip_id=request.trip_id,
        affected_days=template["affected_days"],
        updated_days=[updated_day],
        update_summary=(
            f"Updated day {updated_day.day_number} in {updated_day.city}: "
            f"{', '.join(updated_day.activities)}."
        ),
    )


def create_replan_notification(
    response: MonitoringReplanResponse,
) -> NotificationMessage:
    return NotificationMessage(
        channel="in_app",
        title="Trip plan update recommended",
        message=(
            f"{response.reason_for_replan} Recommended option: "
            f"{response.replan_proposal.alternative_options[response.replan_proposal.recommended_option].description}"
        ),
        requires_user_confirmation=True,
    )


def evaluate_monitoring_replan(
    request: MonitoringReplanRequest,
    data_path: Path | None = None,
) -> MonitoringReplanResponse:
    data = load_monitoring_data(data_path)
    progress = request.trip_progress or get_trip_progress(request.trip_id, data)
    budget_status = request.budget_status or get_budget_status(request.trip_id, data)
    proposal, template = propose_replan(request, data)
    itinerary_update = build_itinerary_update(
        request,
        progress,
        template,
        recommended_option=proposal.recommended_option,
    )
    selected_day_cost = itinerary_update.updated_days[0].estimated_cost
    budget_decision = validate_replan_budget(budget_status, selected_day_cost)
    risk_report = _risk_report_for_request(request)
    response = MonitoringReplanResponse(
        trigger=request.trigger,
        trip_progress=progress,
        reason_for_replan=proposal.reason_for_replan,
        risk_report=risk_report,
        budget_decision=budget_decision,
        replan_proposal=proposal,
        itinerary_update=itinerary_update,
        notification=NotificationMessage(
            channel="in_app",
            title="Trip plan update recommended",
            message="pending",
        ),
        should_replan=True,
    )
    return response.model_copy(update={"notification": create_replan_notification(response)})


def _parse_star_feedback_signals(prompt: str) -> list[UserFeedbackSignal]:
    """Extract one or more per-activity 1-5 star feedback signals from free text."""
    signals: list[UserFeedbackSignal] = []
    patterns = [
        re.compile(
            r"rated\s+(?P<activity>[a-z][a-z0-9 '&-]{1,60}?)\s+"
            r"(?P<stars>[1-5])\s*(?:/5|stars?|out\s*of\s*5)",
            re.IGNORECASE,
        ),
        re.compile(
            r"(?P<activity>[a-z][a-z0-9 '&-]{1,60}?)\s+"
            r"(?P<stars>[1-5])\s*(?:/5|stars?|out\s*of\s*5)",
            re.IGNORECASE,
        ),
    ]
    for pattern in patterns:
        for match in pattern.finditer(prompt):
            activity = match.group("activity").strip(" .,:;")
            if _normalized(activity).startswith(("the user", "they", "and")):
                activity = re.sub(r"^(the user|they|and)\s+", "", activity, flags=re.IGNORECASE)
            stars = int(match.group("stars"))
            reason = _reason_near_feedback(prompt, match.end()) or _reason_from_stars(stars)
            signals.append(
                UserFeedbackSignal(
                    activity_or_location=activity.title(),
                    rating=str(stars),
                    star_rating=stars,
                    reason=reason,
                    sentiment=_sentiment_from_stars(stars),
                )
            )
        if signals:
            break
    if not signals and ("sigiriya" in _normalized(prompt) or "crowded" in _normalized(prompt)):
        signals.append(
            UserFeedbackSignal(
                activity_or_location="Sigiriya",
                rating="1",
                star_rating=1,
                reason="too crowded",
                sentiment="negative",
            )
        )
    return _dedupe_feedback(signals)


def _reason_near_feedback(prompt: str, start_index: int) -> str | None:
    tail = prompt[start_index : start_index + 120]
    match = re.search(r"because\s+([^.;]+)", tail, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None


def _reason_from_stars(stars: int) -> str:
    if stars <= 2:
        return "low star rating"
    if stars >= 4:
        return "high star rating"
    return "neutral star rating"


def _sentiment_from_stars(stars: int) -> str:
    if stars <= 2:
        return "negative"
    if stars >= 4:
        return "positive"
    return "neutral"


def _dedupe_feedback(signals: list[UserFeedbackSignal]) -> list[UserFeedbackSignal]:
    result: list[UserFeedbackSignal] = []
    seen: set[str] = set()
    for signal in signals:
        key = _normalized(signal.activity_or_location)
        if key not in seen:
            result.append(signal)
            seen.add(key)
    return result


def _feedback_signals(request: MonitoringReplanRequest) -> list[UserFeedbackSignal]:
    signals: list[UserFeedbackSignal] = []
    if request.feedback is not None:
        signals.append(request.feedback)
    signals.extend(request.activity_feedback)
    return _dedupe_feedback(signals)


def _feedback_stars(signal: UserFeedbackSignal) -> int | None:
    if signal.star_rating is not None:
        return signal.star_rating
    match = re.search(r"\b([1-5])\b", signal.rating)
    if match:
        return int(match.group(1))
    normalized = _normalized(signal.rating)
    if normalized in {"bad", "low", "poor", "negative"}:
        return 1
    if normalized in {"okay", "ok", "neutral", "average"}:
        return 3
    if normalized in {"good", "great", "excellent", "positive"}:
        return 5
    return None


def _recommended_option_from_feedback(
    request: MonitoringReplanRequest,
    template: dict[str, Any],
    *,
    default_index: int,
) -> int:
    """Select the replan option that best matches per-activity star feedback."""
    signals = _feedback_signals(request)
    if request.trigger != ReplanTrigger.FEEDBACK or not signals:
        return default_index
    liked = _feedback_categories(signals, positive=True)
    disliked = _feedback_categories(signals, positive=False)
    if not liked and not disliked:
        return default_index

    best_index = default_index
    best_score: int | None = None
    for index, option in enumerate(template["options"]):
        option_text = _normalized(
            " ".join([option["description"], *option["activities"], *option["risk_notes"]])
        )
        score = 0
        for category in liked:
            score += 3 if _category_matches_text(category, option_text) else 0
        for category in disliked:
            if _category_matches_text(category, option_text):
                score -= 4
            else:
                score += 1
        if "crowds" in disliked and any(term in option_text for term in ("quiet", "village", "garden", "lake", "cafe")):
            score += 4
        if "local food" in liked and any(
            term in option_text for term in ("village food", "food experience")
        ):
            score += 2
        if "nature" in liked and "botanical garden" in option_text:
            score += 2
        if best_score is None or score > best_score:
            best_score = score
            best_index = index
    return best_index


def _adapt_next_activities_from_feedback(
    activities: list[str],
    request: MonitoringReplanRequest,
    progress: TripProgressSnapshot,
) -> tuple[list[str], list[str]]:
    """Change the next activities according to explicit 1-5 star feedback."""
    signals = _feedback_signals(request)
    if request.trigger != ReplanTrigger.FEEDBACK or not signals:
        return activities, []

    liked = _feedback_categories(signals, positive=True)
    disliked = _feedback_categories(signals, positive=False)
    adjusted = list(activities)

    if "crowds" in disliked:
        adjusted = [
            activity
            for activity in adjusted
            if not any(
                term in _normalized(activity)
                for term in ("peak site", "busy", "crowded", "main heritage")
            )
        ]

    for category in disliked:
        adjusted = [
            activity
            for activity in adjusted
            if not _category_matches_text(category, _normalized(activity))
            or category == "crowds"
        ]

    for category in liked:
        candidate = _replacement_activity_for_category(category, progress)
        if candidate and all(_normalized(candidate) != _normalized(item) for item in adjusted):
            adjusted.append(candidate)

    if "crowds" in disliked and not any("quiet" in _normalized(item) for item in adjusted):
        adjusted.append("Quiet low-crowd local stop")

    adjusted = _limit_activity_count(adjusted, limit=3)
    if not adjusted:
        adjusted = ["Quiet cafe block", "Local food stop", "Flexible rest window"]

    notes: list[str] = []
    if liked or disliked:
        notes.append(
            "Adjusted next activities from 1-5 star feedback: "
            f"liked {', '.join(sorted(liked)) or 'none'}; "
            f"avoided {', '.join(sorted(disliked)) or 'none'}."
        )
    return adjusted, notes


def _feedback_categories(
    signals: list[UserFeedbackSignal],
    *,
    positive: bool,
) -> set[str]:
    categories: set[str] = set()
    for signal in signals:
        stars = _feedback_stars(signal)
        sentiment = _normalized(signal.sentiment)
        if positive:
            selected = stars is not None and stars >= 4 or sentiment == "positive"
        else:
            selected = stars is not None and stars <= 2 or sentiment == "negative"
        if not selected:
            continue
        categories.update(_categories_for_feedback(signal))
    return categories


def _categories_for_feedback(signal: UserFeedbackSignal) -> set[str]:
    text = _normalized(
        " ".join([signal.activity_or_location, signal.reason, signal.rating, signal.sentiment])
    )
    categories: set[str] = set()
    if any(term in text for term in ("crowd", "busy", "queue", "packed")):
        categories.add("crowds")
    if any(term in text for term in ("food", "rice", "curry", "cafe", "restaurant", "seafood")):
        categories.add("local food")
    if any(term in text for term in ("temple", "sigiriya", "dambulla", "museum", "heritage", "culture", "cultural")):
        categories.add("culture")
    if any(term in text for term in ("garden", "lake", "nature", "botanical", "tea", "estate")):
        categories.add("nature")
    if any(term in text for term in ("beach", "coast", "surf", "sea")):
        categories.add("beaches")
    if any(term in text for term in ("wildlife", "safari", "animal", "elephant")):
        categories.add("wildlife")
    if any(term in text for term in ("hike", "peak", "trail", "viewpoint")):
        categories.add("hiking")
    if any(term in text for term in ("rest", "relax", "quiet", "slow")):
        categories.add("rest")
    return categories or {"general"}


def _category_matches_text(category: str, text: str) -> bool:
    normalized = _normalized(text)
    terms = {
        "beaches": ("beach", "coast", "surf", "sea"),
        "crowds": ("crowd", "busy", "queue", "packed", "peak site", "main heritage"),
        "culture": ("temple", "museum", "heritage", "cultural", "sigiriya", "dambulla"),
        "general": (),
        "hiking": ("hike", "peak", "trail", "viewpoint"),
        "local food": ("food", "rice", "curry", "cafe", "restaurant", "village"),
        "nature": ("garden", "lake", "botanical", "nature", "tea", "estate"),
        "rest": ("rest", "relax", "cafe", "slow"),
        "wildlife": ("wildlife", "safari", "animal", "elephant"),
    }.get(category, ())
    return any(term in normalized for term in terms)


def _replacement_activity_for_category(
    category: str,
    progress: TripProgressSnapshot,
) -> str | None:
    city = progress.location
    replacements = {
        "beaches": "Quiet beach sunset block",
        "culture": f"Low-crowd {city} craft or local history stop",
        "general": "Flexible preference-matched activity block",
        "hiking": "Short low-crowd viewpoint walk",
        "local food": "Village food experience",
        "nature": "Peradeniya Botanical Garden",
        "rest": "Quiet cafe block",
        "wildlife": "Small-group nature walk",
    }
    return replacements.get(category)


def _limit_activity_count(activities: list[str], *, limit: int) -> list[str]:
    result: list[str] = []
    for activity in activities:
        if all(_normalized(activity) != _normalized(item) for item in result):
            result.append(activity)
        if len(result) == limit:
            break
    return result


def _find_template(
    request: MonitoringReplanRequest,
    data: dict[str, Any],
) -> dict[str, Any]:
    feedback_text = " ".join(
        " ".join([signal.activity_or_location, signal.reason, signal.rating, signal.sentiment])
        for signal in _feedback_signals(request)
    )
    request_text = _normalized(
        " ".join(
            value
            for value in [
                request.raw_request or "",
                request.location or "",
                request.activity or "",
                feedback_text,
            ]
            if value
        )
    )
    for template in data["replan_templates"]:
        if template["trigger"] != request.trigger.value:
            continue
        if _normalized(template["location"]) not in request_text:
            continue
        if _normalized(template["problem_match"]) in request_text:
            return template
    for template in data["replan_templates"]:
        if template["trigger"] == request.trigger.value:
            return template
    if request.trigger == ReplanTrigger.WEATHER:
        return _generic_weather_template(request)
    if request.trigger == ReplanTrigger.MANUAL:
        return _generic_manual_template(request)
    raise ValueError(f"no replan template for trigger: {request.trigger}")


def _generic_weather_template(request: MonitoringReplanRequest) -> dict[str, Any]:
    """Create safe weather alternatives when the active trip is not demo data."""
    location = request.location or "Sri Lanka"
    return {
        "trigger": ReplanTrigger.WEATHER.value,
        "location": location,
        "problem_match": request.activity or "planned outdoor activity",
        "affected_days": [request.trip_progress.current_day if request.trip_progress else 1],
        "updated_city": location,
        "options": [
            {
                "description": (
                    "Replace the risky outdoor block with a tea factory or craft "
                    "workshop visit plus a sheltered cafe stop."
                ),
                "cost_difference": "4500.00",
                "activities": ["Tea factory visit", "Sheltered cafe stop", "Local market walk if rain eases"],
                "estimated_cost": "12000.00",
                "risk_notes": ["Avoid exposed trails and viewpoints during heavy rain."],
            },
            {
                "description": (
                    "Use the day for a cooking class or indoor food experience, "
                    "then keep the original activity for a clearer morning."
                ),
                "cost_difference": "12000.00",
                "activities": ["Cooking class", "Indoor food experience", "Move outdoor activity to a clearer morning"],
                "estimated_cost": "19500.00",
                "risk_notes": ["Confirm road conditions before any evening transfer."],
            },
            {
                "description": (
                    "Choose the lowest-risk museum, temple, or cafe route near the "
                    "same destination."
                ),
                "cost_difference": "3000.00",
                "activities": ["Museum or temple visit", "Covered cafe route", "Short sheltered town walk"],
                "estimated_cost": "9500.00",
                "risk_notes": ["Keep walking segments short if rain becomes heavy."],
            },
        ],
        "recommended_option": 0,
    }


def _generic_manual_template(request: MonitoringReplanRequest) -> dict[str, Any]:
    """Create conservative manual replanning choices for the active trip."""
    location = request.location or "Sri Lanka"
    return {
        "trigger": ReplanTrigger.MANUAL.value,
        "location": location,
        "problem_match": request.activity or "planned activity",
        "affected_days": [request.trip_progress.current_day if request.trip_progress else 1],
        "updated_city": location,
        "options": [
            {
                "description": "Replace the selected activity with a lighter local culture and food block.",
                "cost_difference": "3500.00",
                "activities": ["Local culture stop", "Cafe rest block", "Short town walk"],
                "estimated_cost": "9000.00",
                "risk_notes": ["Lower physical load than the original activity."],
            },
            {
                "description": "Keep the destination but switch to a slower, lower-cost day.",
                "cost_difference": "1500.00",
                "activities": ["Slow breakfast", "Nearby viewpoint if suitable", "Local dinner"],
                "estimated_cost": "7000.00",
                "risk_notes": ["Confirm conditions before optional outdoor stops."],
            },
        ],
        "recommended_option": 1,
    }


def _reason_for_replan(request: MonitoringReplanRequest) -> str:
    if request.trigger == ReplanTrigger.WEATHER:
        return "Weather risk affects the planned activity."
    if request.trigger == ReplanTrigger.FEEDBACK:
        signals = _feedback_signals(request)
        low_rated = [
            f"{signal.activity_or_location} {_feedback_stars(signal)}/5 ({signal.reason})"
            for signal in signals
            if (_feedback_stars(signal) or 3) <= 2
        ]
        high_rated = [
            f"{signal.activity_or_location} {_feedback_stars(signal)}/5 ({signal.reason})"
            for signal in signals
            if (_feedback_stars(signal) or 3) >= 4
        ]
        if low_rated or high_rated:
            return (
                "User activity ratings require personalization update: "
                f"low rated {', '.join(low_rated) or 'none'}; "
                f"high rated {', '.join(high_rated) or 'none'}."
            )
        reason = signals[0].reason if signals else "negative feedback"
        return f"User feedback requires personalization update: {reason}."
    if request.trigger == ReplanTrigger.BUDGET:
        return "Budget monitoring shows spending is above the safe remaining plan."
    if request.trigger == ReplanTrigger.TRANSPORT:
        return "Transport monitoring indicates the planned movement may fail."
    return "Manual replanning was requested."


def _original_problem(request: MonitoringReplanRequest) -> str:
    if request.trigger == ReplanTrigger.WEATHER:
        return f"{request.activity or 'Planned activity'} is not suitable for expected weather."
    if request.trigger == ReplanTrigger.FEEDBACK:
        feedback = request.feedback or next(iter(request.activity_feedback), None)
        target = feedback.activity_or_location if feedback else request.location
        return f"{target} did not match the user's preference."
    if request.trigger == ReplanTrigger.BUDGET:
        return "The remaining planned itinerary is too expensive after extra spending."
    return "The existing plan needs adjustment."


def _risk_report_for_request(request: MonitoringReplanRequest) -> RiskReport | None:
    if request.trigger != ReplanTrigger.WEATHER:
        return None
    prompt = " ".join(
        value
        for value in [
            request.raw_request or "",
            "hike" if _normalized(request.activity or "") == "little adam's peak" else "",
            request.location or "",
            request.activity or "",
        ]
        if value
    ) or f"Check {request.activity or 'activity'} in {request.location or 'Sri Lanka'} tomorrow."
    risk_response = evaluate_live_context_risk(parse_live_context_prompt(prompt))
    return risk_response.risk_report
