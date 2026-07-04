"""Deterministic live-context and risk evaluation over mock data."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from tourist_companion_ai.schemas import (
    ContextFinding,
    LiveContextRiskRequest,
    LiveContextRiskResponse,
    RiskDecision,
    RiskLevel,
    RiskReport,
)
from tourist_companion_ai.security import redact_text
from tourist_companion_ai.tools.travel_rag_engine import retrieve_culture_rag

DEFAULT_DATA_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "live_context_mock_data.json"
)

_RISK_ORDER = {
    RiskLevel.LOW: 0,
    RiskLevel.MEDIUM: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.CRITICAL: 3,
}


def _normalized(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _unique(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        cleaned = value.strip()
        key = _normalized(cleaned)
        if cleaned and key not in seen:
            result.append(cleaned)
            seen.add(key)
    return result


@lru_cache(maxsize=1)
def _load_default_data() -> dict[str, Any]:
    return json.loads(DEFAULT_DATA_PATH.read_text(encoding="utf-8-sig"))


def load_live_context_data(path: Path | None = None) -> dict[str, Any]:
    if path is None:
        return _load_default_data()
    return json.loads(path.read_text(encoding="utf-8-sig"))


def parse_live_context_prompt(
    prompt: str,
    today: date = date(2026, 6, 20),
) -> LiveContextRiskRequest:
    safe_prompt = redact_text(prompt, max_chars=2_000)
    text = _normalized(prompt)
    target_date = today
    if "tomorrow" in text:
        target_date = today + timedelta(days=1)
    elif "today" in text:
        target_date = today

    location = "Sri Lanka"
    for candidate in ["Ella", "Kandy", "Mirissa", "Galle Fort", "Yala", "Colombo"]:
        if _normalized(candidate) in text:
            location = candidate
            break

    activity = None
    attraction = None
    if "hike" in text or "hiking" in text:
        activity = "hike"
        if location == "Ella":
            attraction = "Little Adam's Peak"
    elif "temple" in text:
        activity = "temple visit"
        if location == "Kandy":
            attraction = "Temple of the Tooth"
    elif "whale watching" in text or "whale-watching" in text:
        activity = "whale watching"
        attraction = "Mirissa Whale Watching"
        if location == "Sri Lanka":
            location = "Mirissa"
    elif "beach" in text:
        activity = "beach visit"

    return LiveContextRiskRequest(
        location=location,
        activity=activity,
        attraction=attraction,
        target_date=target_date.isoformat(),
        raw_request=safe_prompt,
    )


def get_weather_context(
    request: LiveContextRiskRequest,
    data: dict[str, Any] | None = None,
) -> ContextFinding:
    data = data or load_live_context_data()
    for record in data["weather_forecasts"]:
        if _matches_location_date(record, request):
            return ContextFinding(
                source="weather",
                status=record["condition"],
                risk_level=RiskLevel(record["risk_level"]),
                notes=[
                    f"Rain {record['rain_mm']} mm; wind {record['wind_kmph']} km/h.",
                    *record.get("notes", []),
                ],
            )
    return ContextFinding(
        source="weather",
        status="no mock forecast available",
        risk_level=RiskLevel.MEDIUM,
        notes=["Live weather API lookup is required for this location/date."],
    )


def get_safety_advisory(
    request: LiveContextRiskRequest,
    data: dict[str, Any] | None = None,
) -> ContextFinding:
    data = data or load_live_context_data()
    activity = _normalized(request.activity or "")
    best = None
    for record in data["safety_advisories"]:
        if _normalized(record["location"]) != _normalized(request.location):
            continue
        if activity and activity in _normalized(record["activity"]):
            best = record
            break
        if not activity:
            best = best or record
    if best:
        return ContextFinding(
            source="safety",
            status=best["status"],
            risk_level=RiskLevel(best["risk_level"]),
            notes=best.get("notes", []),
        )
    return ContextFinding(
        source="safety",
        status="no specific advisory",
        risk_level=RiskLevel.LOW,
        notes=["No mock safety warning matched the activity."],
    )


def get_attraction_status(
    request: LiveContextRiskRequest,
    data: dict[str, Any] | None = None,
) -> ContextFinding:
    data = data or load_live_context_data()
    attraction = _normalized(request.attraction or "")
    for record in data["attraction_statuses"]:
        if not _matches_location_date(record, request):
            continue
        if attraction and attraction not in _normalized(record["name"]):
            continue
        return ContextFinding(
            source="attraction",
            status=f"{record['name']}: {record['status']} ({record['opening_hours']})",
            risk_level=RiskLevel(record["risk_level"]),
            notes=record.get("notes", []),
        )
    return ContextFinding(
        source="attraction",
        status="no attraction status found",
        risk_level=RiskLevel.MEDIUM,
        notes=["Check opening hours with the attraction or operator."],
    )


def get_transport_disruption(
    request: LiveContextRiskRequest,
    data: dict[str, Any] | None = None,
) -> ContextFinding:
    data = data or load_live_context_data()
    route = _normalized(request.transport_route or "")
    for record in data["transport_disruptions"]:
        if not _matches_location_date(record, request):
            continue
        if route and route not in _normalized(record["route"]):
            continue
        return ContextFinding(
            source="transport",
            status=f"{record['route']}: {record['status']}",
            risk_level=RiskLevel(record["risk_level"]),
            notes=record.get("notes", []),
        )
    return ContextFinding(
        source="transport",
        status="no mock transport disruption",
        risk_level=RiskLevel.LOW,
        notes=["No route disruption matched the request."],
    )


def get_event_festival_context(
    request: LiveContextRiskRequest,
    data: dict[str, Any] | None = None,
) -> ContextFinding:
    data = data or load_live_context_data()
    records = [
        record
        for record in data["events_festivals"]
        if _matches_location_date(record, request)
    ]
    if records:
        notes: list[str] = []
        risk = RiskLevel.LOW
        statuses = []
        for record in records:
            statuses.append(f"{record['name']}: {record['impact']}")
            notes.extend(record.get("notes", []))
            risk = _max_risk(risk, RiskLevel(record["risk_level"]))
        return ContextFinding(
            source="events",
            status="; ".join(statuses),
            risk_level=risk,
            notes=_unique(notes),
        )
    return ContextFinding(
        source="events",
        status="no relevant event found",
        risk_level=RiskLevel.LOW,
        notes=["No mock event or festival impact matched the request."],
    )


def get_culture_etiquette(
    request: LiveContextRiskRequest,
    data: dict[str, Any] | None = None,
) -> ContextFinding:
    data = data or load_live_context_data()
    context = _culture_context(request)
    query = _normalized(
        " ".join(
            value
            for value in [
                context,
                request.location,
                request.activity or "",
                request.attraction or "",
                request.raw_request or "",
                "culture etiquette rules",
            ]
            if value
        )
    )
    results = retrieve_culture_rag(query, data, top_k=1)
    if not results:
        raise RuntimeError("culture RAG found no etiquette record for the request")
    metadata = results[0].metadata
    rules = metadata.get("rules")
    risk_level = metadata.get("risk_level")
    context_value = str(metadata.get("context", context))
    if not isinstance(rules, list) or not risk_level:
        raise RuntimeError("culture RAG result is missing required etiquette metadata")
    return ContextFinding(
        source="culture",
        status=f"{context_value} etiquette guidance",
        risk_level=RiskLevel(str(risk_level)),
        notes=[str(rule) for rule in rules],
    )


def evaluate_live_context_risk(
    request: LiveContextRiskRequest,
    data_path: Path | None = None,
) -> LiveContextRiskResponse:
    data = load_live_context_data(data_path)
    findings = [
        get_weather_context(request, data),
        get_safety_advisory(request, data),
        get_attraction_status(request, data),
        get_transport_disruption(request, data),
        get_event_festival_context(request, data),
        get_culture_etiquette(request, data),
    ]
    max_risk = RiskLevel.LOW
    for finding in findings:
        max_risk = _max_risk(max_risk, finding.risk_level)

    decision = _decision_for_risk(max_risk, request)
    actions = _recommended_actions(decision, findings, request)
    risk_report = RiskReport(
        weather_status=_status_for(findings, "weather"),
        safety_status=_status_for(findings, "safety"),
        attraction_status=_status_for(findings, "attraction"),
        cultural_notes=_notes_for(findings, "culture"),
        risk_level=max_risk,
        recommended_action=actions[0],
    )
    return LiveContextRiskResponse(
        request_summary=(
            f"{request.activity or 'activity'} in {request.location} on "
            f"{request.target_date}; attraction {request.attraction or 'not specified'}."
        ),
        findings=findings,
        risk_report=risk_report,
        decision=decision,
        should_replan=decision in {RiskDecision.MODIFY, RiskDecision.REPLACE},
        recommended_actions=actions,
        data_source="mock_live_context_database",
    )


def _matches_location_date(record: dict[str, Any], request: LiveContextRiskRequest) -> bool:
    return (
        _normalized(record.get("location", "")) == _normalized(request.location)
        and record.get("date") == request.target_date
    )


def _culture_context(request: LiveContextRiskRequest) -> str:
    text = " ".join(
        value
        for value in [request.activity or "", request.attraction or "", request.raw_request or ""]
        if value
    ).lower()
    if "temple" in text or "tooth" in text:
        return "temple"
    if "whale" in text or "wildlife" in text or "safari" in text:
        return "wildlife"
    if "beach" in text:
        return "beach"
    return "temple" if request.location == "Kandy" else "wildlife"


def _max_risk(left: RiskLevel, right: RiskLevel) -> RiskLevel:
    return left if _RISK_ORDER[left] >= _RISK_ORDER[right] else right


def _decision_for_risk(
    risk: RiskLevel,
    request: LiveContextRiskRequest,
) -> RiskDecision:
    if risk == RiskLevel.CRITICAL:
        return RiskDecision.REPLACE
    if risk == RiskLevel.HIGH:
        activity = _normalized(request.activity or "")
        if activity in {"hike", "whale watching"}:
            return RiskDecision.REPLACE
        return RiskDecision.MODIFY
    if risk == RiskLevel.MEDIUM:
        if "temple" in _normalized(request.activity or ""):
            return RiskDecision.CONTINUE
        return RiskDecision.MODIFY
    return RiskDecision.CONTINUE


def _recommended_actions(
    decision: RiskDecision,
    findings: list[ContextFinding],
    request: LiveContextRiskRequest,
) -> list[str]:
    actions: list[str] = []
    if decision == RiskDecision.REPLACE:
        if _normalized(request.activity or "") == "hike":
            actions.append("Replace the hike with an indoor tea factory visit or relaxed cafe block.")
        elif _normalized(request.activity or "") == "whale watching":
            actions.append("Replace whale watching with a coastal food walk or move the boat trip to a safer morning.")
        else:
            actions.append("Replace the risky activity with a lower-risk alternative.")
    elif decision == RiskDecision.MODIFY:
        actions.append("Modify timing or transport and keep a backup activity ready.")
    else:
        actions.append("Continue as planned while following the listed precautions.")

    for finding in findings:
        if finding.risk_level in {RiskLevel.HIGH, RiskLevel.CRITICAL}:
            actions.extend(finding.notes[:2])
    if not any(action.lower().startswith("check") for action in actions):
        actions.append("Check live provider status before departure.")
    return _unique(actions)


def _status_for(findings: list[ContextFinding], source: str) -> str:
    for finding in findings:
        if finding.source == source:
            return finding.status
    return "not checked"


def _notes_for(findings: list[ContextFinding], source: str) -> list[str]:
    for finding in findings:
        if finding.source == source:
            return finding.notes
    return []
