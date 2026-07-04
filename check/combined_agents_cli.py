"""Strict local CLI for checking combined Tourist Companion agent flows.

Run from the repository root, for example:

    python check/combined_agents_cli.py planning --runtime deterministic --prompt "..."

The CLI always uses the real CrewAI Supervisor Flow. The ``deterministic``
runtime swaps specialist LLM/API calls for deterministic engines so the combined
handoffs can be checked locally without credentials. The ``crewai`` runtime
uses the real specialist agent functions and requires their environment config.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from pydantic import ValidationError

from tourist_companion_ai.agents.budget_guardian import compose_budget_response
from tourist_companion_ai.agents.supervisor_agent import (
    AgentRunners,
    BudgetContext,
    SupervisorFlowMode,
    create_supervisor_orchestrator_flow,
)
from tourist_companion_ai.commerce_schemas import (
    CommerceEvidence,
    CommerceNarrative,
    CommerceResponse,
    HotelOffer,
    HotelSearchRequest,
    SourceEvidence,
    utc_now,
)
from tourist_companion_ai.schemas import (
    BudgetGuardianNarrative,
    BudgetScenario,
    CommunicationResponse,
    DistanceCostRequest,
    DistanceDataSource,
    PlanningRequest,
    TransportMode,
    TravellerType,
)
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="combined-agents-check",
        description="Check strict CrewAI Supervisor Flow handoffs between agents.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the full structured Flow result as JSON",
    )
    parser.add_argument(
        "--runtime",
        choices=["deterministic", "crewai"],
        required=True,
        help="deterministic checks local engines; crewai calls configured specialist agents",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    planning = commands.add_parser("planning", help="run the initial planning flow")
    planning.add_argument("--prompt", required=True)
    planning.add_argument("--start-date", required=True, type=_parse_date)

    replanning = commands.add_parser(
        "replanning",
        help="run the proactive replanning flow",
    )
    replanning.add_argument("--prompt", required=True)
    replanning.add_argument(
        "--audience",
        choices=[item.value for item in TravellerType],
        required=True,
    )

    feedback = commands.add_parser("feedback", help="run the feedback learning flow")
    feedback.add_argument("--prompt", required=True)

    distance_live = commands.add_parser(
        "distance-live",
        help="run live Nominatim/OSRM distance and fare evaluation",
    )
    distance_live.add_argument("--origin", required=True)
    distance_live.add_argument("--destination", required=True)
    distance_live.add_argument(
        "--mode",
        choices=[TransportMode.TAXI.value, TransportMode.PRIVATE_CAR.value, TransportMode.TUK_TUK.value],
        default=TransportMode.TAXI.value,
    )
    distance_live.add_argument("--currency", default="LKR")
    distance_live.add_argument("--max-budget", type=_decimal)
    distance_live.add_argument("--max-hours", type=_decimal)
    distance_live.add_argument("--travellers", type=int, default=1)
    distance_live.add_argument("--luggage", action="store_true")
    distance_live.add_argument(
        "--user-agent",
        help="explicit Nominatim User-Agent; otherwise OSM_USER_AGENT env is required",
    )

    hotel = commands.add_parser("hotel", help="run booking proposal + budget flow")
    hotel.add_argument("--destination", required=True)
    hotel.add_argument("--check-in", required=True, type=_parse_date)
    hotel.add_argument("--check-out", required=True, type=_parse_date)
    hotel.add_argument("--budget", required=True, type=_decimal)
    hotel.add_argument("--spent", required=True, type=_decimal)
    hotel.add_argument("--reserve", required=True, type=_decimal)
    hotel.add_argument("--currency", default="LKR")
    hotel.add_argument("--audience", choices=[item.value for item in TravellerType], required=True)
    hotel.add_argument("--adults", type=int, default=2)
    hotel.add_argument("--rooms", type=int, default=1)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
    if argv is None:
        load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        runners = _select_runners(args.runtime, args.command)
        result = _run_command(args, runners)
        print(_render_json(result) if args.json else _render_readable(result))
        return 0
    except (ValueError, RuntimeError, ValidationError, OSError, ImportError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _run_command(args: argparse.Namespace, runners: AgentRunners):
    if args.command == "planning":
        request = parse_planning_prompt(args.prompt)
        return create_supervisor_orchestrator_flow(
            mode=SupervisorFlowMode.INITIAL_PLANNING,
            planning_request=request,
            start_date=args.start_date,
            runners=runners,
        ).kickoff()
    if args.command == "replanning":
        request = parse_monitoring_prompt(args.prompt)
        return create_supervisor_orchestrator_flow(
            mode=SupervisorFlowMode.PROACTIVE_REPLANNING,
            monitoring_request=request,
            audience=TravellerType(args.audience),
            runners=runners,
        ).kickoff()
    if args.command == "feedback":
        request = parse_monitoring_prompt(args.prompt)
        return create_supervisor_orchestrator_flow(
            mode=SupervisorFlowMode.FEEDBACK_LEARNING,
            monitoring_request=request,
            runners=runners,
        ).kickoff()
    if args.command == "distance-live":
        if args.user_agent:
            os.environ["OSM_USER_AGENT"] = args.user_agent
        _require_live_distance_configuration()
        request = DistanceCostRequest(
            origin=args.origin,
            destination=args.destination,
            transport_preference=TransportMode(args.mode),
            data_source=DistanceDataSource.LIVE_PROVIDER,
            currency=args.currency,
            max_budget=args.max_budget,
            max_travel_hours=args.max_hours,
            travellers=args.travellers,
            luggage=args.luggage,
        )
        return runners.distance_cost(request)
    if args.command == "hotel":
        request = HotelSearchRequest(
            request_id="check-hotel-001",
            destination=args.destination,
            check_in_date=args.check_in,
            check_out_date=args.check_out,
            adults=args.adults,
            rooms=args.rooms,
            currency=args.currency,
        )
        budget_context = BudgetContext(
            total_budget=args.budget,
            already_spent=args.spent,
            emergency_reserve=args.reserve,
            currency=args.currency,
        )
        return create_supervisor_orchestrator_flow(
            mode=SupervisorFlowMode.BOOKING_BUDGET,
            commerce_request=request,
            budget_context=budget_context,
            audience=TravellerType(args.audience),
            runners=runners,
        ).kickoff()
    raise ValueError(f"unsupported command: {args.command}")


def _select_runners(runtime: str, command: str) -> AgentRunners:
    if runtime == "deterministic":
        return AgentRunners(
            planning=_deterministic_planning,
            distance_cost=evaluate_distance_cost,
            budget=_deterministic_budget,
            risk=evaluate_live_context_risk,
            booking=_deterministic_booking,
            monitoring=evaluate_monitoring_replan,
            communication=compose_communication_response,
        )
    if runtime == "crewai":
        _require_crewai_configuration(command)
        return AgentRunners()
    raise ValueError(f"unsupported runtime: {runtime}")


def _require_crewai_configuration(command: str) -> None:
    required = ["GEMINI_API_KEY", "CREWAI_MODEL"]
    if command == "hotel":
        required.append("GEOAPIFY_API_KEY")
    missing = [name for name in required if not os.getenv(name, "").strip()]
    if missing:
        raise RuntimeError(f"Missing required CrewAI configuration: {', '.join(missing)}")


def _require_live_distance_configuration() -> None:
    if not os.getenv("OSM_USER_AGENT", "").strip():
        raise RuntimeError("Missing required live distance configuration: OSM_USER_AGENT")


def _deterministic_budget(scenario: BudgetScenario):
    return compose_budget_response(
        scenario,
        BudgetGuardianNarrative(
            explanation="Deterministic check-mode budget validation.",
            recommended_actions=["Use the authoritative budget status before confirming."],
        ),
    )


def _deterministic_planning(request: PlanningRequest):
    return build_planning_response(request, budget_runner=_deterministic_budget)


def _deterministic_booking(request):
    if not isinstance(request, HotelSearchRequest):
        raise ValueError("check CLI deterministic booking supports hotel requests only")
    nights = (request.check_out_date - request.check_in_date).days
    if nights <= 0:
        raise ValueError("check-out date must be after check-in date")
    total_price = Decimal("10000.00") * Decimal(nights) * Decimal(request.rooms)
    offer = HotelOffer(
        offer_id="check-offer-001",
        hotel_id="check-hotel-001",
        hotel_name=f"{request.destination} Check Guesthouse",
        available=True,
        check_in_date=request.check_in_date,
        check_out_date=request.check_out_date,
        nightly_rate=Decimal("10000.00"),
        total_price=total_price,
        currency=request.currency,
        evidence=SourceEvidence(
            provider="check_mock_provider",
            provider_id="check-offer-001",
            source_url="https://provider.example/check-hotel",
            retrieved_at=utc_now(),
        ),
    )
    evidence = CommerceEvidence(
        request_id=request.request_id,
        hotel_offers=[offer],
    )
    narrative = CommerceNarrative(
        selected_provider_ids=[offer.offer_id],
        explanation="Deterministic check-mode hotel proposal.",
        recommendations=["Validate budget and ask the user before booking."],
    )
    return CommerceResponse(
        evidence=evidence,
        proposal=compose_booking_proposal(request, evidence, narrative),
        explanation=narrative.explanation,
        recommendations=narrative.recommendations,
    )


def _render_json(result: Any) -> str:
    if hasattr(result, "model_dump_json"):
        return result.model_dump_json(indent=2)
    return json.dumps(result, indent=2, default=str)


def _render_readable(result: Any) -> str:
    if hasattr(result, "transport_options") and hasattr(result, "request_summary"):
        return _render_distance_response(result)

    lines = [f"Flow result: {type(result).__name__}"]
    message = _extract_message(result)
    if message is not None:
        lines.extend(
            [
                "",
                "User message:",
                message.message,
            ]
        )
        if message.questions:
            lines.extend(["", "Questions:"])
            lines.extend(f"- {question}" for question in message.questions)
    handoffs = getattr(result, "handoffs", [])
    if handoffs:
        lines.extend(["", "Agent handoffs:"])
        lines.extend(
            f"- {handoff.from_agent.value} -> {handoff.to_agent.value}: "
            f"{handoff.payload_type} ({handoff.purpose})"
            for handoff in handoffs
        )
    budget = getattr(result, "budget_validation", None)
    if budget is not None:
        lines.extend(
            [
                "",
                f"Budget status: {budget.decision.status.value}",
                f"Proposed cost: {budget.decision.proposed_cost}",
                f"Remaining budget: {budget.decision.remaining_budget}",
            ]
        )
    return "\n".join(lines)


def _render_distance_response(response: Any) -> str:
    lines = [
        "Distance & Cost result",
        f"Source: {response.data_source}",
        f"Summary: {response.request_summary}",
        "",
        response.explanation,
    ]
    if response.transport_options:
        option = response.transport_options[response.recommended_option or 0]
        lines.extend(
            [
                "",
                f"Recommended: {option.label}",
                f"Route: {option.route_summary}",
                f"Distance: {option.total_distance_km} km",
                f"Time: {option.total_travel_hours} h",
                f"Cost: {option.currency} {option.total_estimated_cost}",
                f"Feasible: {str(option.feasible).lower()}",
            ]
        )
        if option.constraints_or_warnings:
            lines.extend(["", "Warnings:"])
            lines.extend(f"- {warning}" for warning in option.constraints_or_warnings)
    return "\n".join(lines)


def _extract_message(result: Any) -> CommunicationResponse | None:
    value = getattr(result, "user_message", None)
    if isinstance(value, CommunicationResponse):
        return value
    value = getattr(result, "feedback_prompt", None)
    if isinstance(value, CommunicationResponse):
        return value
    return None


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from exc


def _decimal(value: str) -> Decimal:
    try:
        parsed = Decimal(value.replace(",", ""))
    except Exception as exc:
        raise argparse.ArgumentTypeError("expected decimal number") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("value cannot be negative")
    return parsed.quantize(Decimal("0.01"))


if __name__ == "__main__":
    raise SystemExit(main())
